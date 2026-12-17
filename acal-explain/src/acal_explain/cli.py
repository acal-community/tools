"""CLI entrypoint for acal-explain."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from acal_core.languages import DIALECTS, READ_FORMATS, importer_options, takes_option
from acal_core.readers import DEFAULT_ATTRIBUTE_ID_BASE, DEFAULT_POLICY_ID_BASE, detect_format, load_with_report

from .analyzer import analyze
from .config import Config
from .llm import explain
from .output import render


def _importer_option(option: str, *param_decls, **attrs):
    """A click option for a loader option only optional importers take, offered only while a
    present importer takes it (acal_core.languages.importer_options)."""
    if option not in importer_options():
        return lambda f: f
    return click.option(*param_decls, **attrs)


@click.command()
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--from", "from_fmt",
    type=click.Choice(READ_FORMATS),
    default=None,
    help=(
        "Input format. Auto-detected from file content/extension if omitted. "
        "Non-native inputs are converted in memory — no policy file is written."
    ),
)
@click.option(
    "--format", "output_fmt",
    type=click.Choice(["text", "markdown", "json"]),
    default=None,
    help="Output format. Defaults to the value in config.toml or 'text'.",
)
@click.option(
    "--output", "-o",
    default="-",
    help="Output file path for the explanation. Defaults to stdout.",
)
@_importer_option(
    "include",
    "--include",
    "include_files",
    multiple=True,
    type=click.Path(exists=True, dir_okay=False),
    help=(
        "Additional ALFA file to load for symbol resolution (attribute registries, "
        "standard namespaces). May be repeated. Only meaningful with ALFA input."
    ),
)
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Fail on any construct the source language cannot express faithfully in ACAL.",
)
@click.option(
    "--accept-semantic-changes",
    is_flag=True,
    default=False,
    help=(
        "Convert XACML constructs whose results ACAL defines differently in normal evaluation "
        "(the x500Name equality functions, access-permitted, a bag passed to an XPath "
        "function, an attribute repeated with different IncludeInResult), reporting each. "
        "Without it they are refused. Constructs that differ only where evaluation errors "
        "(the combining algorithms, or/and/n-of) are converted with a note unless --strict."
    ),
)
@_importer_option(
    "fail_closed",
    "--fail-closed",
    is_flag=True,
    default=False,
    help=(
        "Harden attribute designators the reader synthesizes to MustBePresent: true, so a rule "
        "whose attribute is missing denies rather than being skipped. Deviates from the source's "
        "fail-open semantics; off by default."
    ),
)
@click.option(
    "--id-base",
    default=DEFAULT_ATTRIBUTE_ID_BASE,
    show_default=True,
    help=(
        "Base URI for attribute ids the source language cannot supply as URIs (Cedar "
        "attribute names, non-URI ALFA ids). Same meaning as acal-convert --id-base, so the "
        "policy explained is the policy acal-convert writes."
    ),
)
@click.option(
    "--policy-id-base",
    default=DEFAULT_POLICY_ID_BASE,
    show_default=True,
    help=(
        "Base URI for policy ids that are not absolute URIs: an ALFA policy 'root' in "
        "namespace 'demo' gets the PolicyId <base>demo.root, and an XACML 2.0/3.0 "
        "PolicyId=\"root\" gets <base>root; every reference to it is rewritten the same. "
        "The XACML rewrite is reported, and refused under --strict."
    ),
)
@click.option(
    "--full-uris",
    is_flag=True,
    default=False,
    help="Write those attribute ids out in full rather than as {attr}<name>, as acal-convert does.",
)
@click.option(
    "--check-export",
    "export_targets",
    multiple=True,
    type=click.Choice([d.id for d in DIALECTS if not d.native]),
    help=(
        "Also report which ACAL features in this policy the named dialect could NOT express. "
        "May be repeated. Defaults to the policy's own source dialect, which answers whether "
        "it could round-trip back to where it came from."
    ),
)
@click.option(
    "--model",
    default=None,
    help=(
        "LLM model string in litellm format (e.g. 'anthropic/claude-sonnet-4-6', "
        "'ollama/llama3'). Overrides config.toml and ACAL_EXPLAIN_MODEL env var."
    ),
)
def main(
    input_file: str,
    from_fmt: str | None,
    output_fmt: str | None,
    output: str,
    strict: bool,
    accept_semantic_changes: bool,
    id_base: str,
    policy_id_base: str,
    full_uris: bool,
    export_targets: tuple[str, ...],
    model: str | None,
    include_files: tuple[str, ...] = (),
    fail_closed: bool = False,
) -> None:
    """Explain what an ACAL policy does in plain English.

    Reads a policy in any supported source language, analyses its structure, then
    uses an LLM to produce a plain-English explanation and a set of observations
    about completeness and potential issues.

    Non-native inputs (XACML, ALFA) are converted in memory. No policy document is
    ever written — the only output is the explanation itself. Anything the source
    language could not express faithfully in ACAL is reported as an import-fidelity
    note alongside the explanation.

    Configure the LLM provider via ~/.config/acal-explain/config.toml or the
    ACAL_EXPLAIN_MODEL / ACAL_EXPLAIN_API_KEY environment variables.
    """
    cfg = Config()
    if model:
        cfg.model = model

    fmt = from_fmt or detect_format(input_file)
    if fmt is None:
        ext = Path(input_file).suffix or "(none)"
        choices = "|".join(READ_FORMATS)
        raise click.UsageError(
            f"Cannot determine input format from extension {ext!r}. "
            f"Use --from [{choices}] to specify."
        )

    if include_files and not takes_option(fmt, "include"):
        click.echo(
            f"Warning: --include is only meaningful for an input that reads declarations from "
            f"other files, such as ALFA (got {fmt!r}). "
            "The included files will be ignored.",
            err=True,
        )

    try:
        doc, report = load_with_report(
            input_file, fmt, strict=strict, include=include_files, fail_closed=fail_closed,
            id_base=id_base, full_uris=full_uris, policy_id_base=policy_id_base,
            accept_semantic_changes=accept_semantic_changes,
        )
    except Exception as exc:
        notes = getattr(exc, "conversion_notes", None)
        if notes:
            click.echo("Conversion notes before the refusal:", err=True)
            for note in notes:
                click.echo(f"  - {note}", err=True)
        raise click.ClickException(f"Failed to load policy: {exc}") from exc

    # With no explicit target, ask the round-trip question: can this policy go back to the
    # language it came from? Native input has no gaps by construction, so we skip it.
    targets = export_targets
    if not targets and report.source_dialect:
        from acal_core.languages import get_dialect
        if not get_dialect(report.source_dialect).native:
            targets = (report.source_dialect,)

    analysis = analyze(doc, fmt, report=report, export_targets=targets)
    resolved_fmt = output_fmt or cfg.default_format

    try:
        summary, observations = explain(doc, analysis, cfg)
    except Exception as exc:
        raise click.ClickException(f"LLM call failed: {exc}") from exc

    if output == "-":
        render(summary, observations, analysis, resolved_fmt, sys.stdout)
    else:
        with open(output, "w", encoding="utf-8") as fh:
            render(summary, observations, analysis, resolved_fmt, fh)
