import subprocess
import sys
from pathlib import Path

import click

from acal_core import metadata as acal_metadata
from acal_core.languages import READ_FORMATS, WRITE_FORMATS, importer_options, takes_option
from acal_core.readers import DEFAULT_ATTRIBUTE_ID_BASE, DEFAULT_POLICY_ID_BASE, detect_format, load_with_report
from acal_core.readers._shared_ids import DEFAULT_CATEGORY_BASE, DEFAULT_NOTICE_ID_BASE
from acal_core.report import CONTENT
from acal_core.writers import write_to_string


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
    help="Input format. Auto-detected from file content if omitted.",
)
@click.option(
    "--to", "to_fmt",
    type=click.Choice(WRITE_FORMATS),
    required=True,
    help="Output format.",
)
@click.option(
    "-o", "--output",
    default="-",
    help="Output file path. Defaults to stdout.",
)
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help=("Refuse every construct that is not converted exactly: anything with a conversion "
          "note, and every content change. ACAL lists no XACML combining algorithm as "
          "equivalent, so this refuses every XACML 2.0/3.0 policy."),
)
@click.option(
    "--no-strict",
    is_flag=True,
    default=False,
    help="Convert with notes where the source cannot be carried across exactly (default).",
)
@_importer_option(
    "include",
    "--include",
    "include_files",
    multiple=True,
    type=click.Path(exists=True, dir_okay=False),
    help=(
        "Additional Axiomatics PDP 7.x ALFA dialect file to load for symbol resolution "
        "(attribute registries, standard namespaces). May be repeated. Only meaningful "
        "with --from alfa. These files are not converted — they are used only to resolve "
        "attribute shorthand names and obligation/advice URNs in the main policy file."
    ),
)
@_importer_option(
    "fail_closed",
    "--fail-closed",
    is_flag=True,
    default=False,
    help=(
        "Emit MustBePresent: true on attribute designators the reader synthesizes (rather than "
        "reads from the source), so a rule whose attribute the PDP does not supply is denied "
        "instead of skipped. A deliberate deviation from the source language's fail-open runtime "
        "semantics; the default reproduces the source faithfully."
    ),
)
@click.option(
    "--id-base",
    default=DEFAULT_ATTRIBUTE_ID_BASE,
    show_default=True,
    help=(
        "Base URI for attribute ids that are not absolute URIs: an XACML 1.x-3.0 "
        "AttributeId=\"role\", and the ids of the optional importers. Each becomes "
        "<base><name>. Requests for the converted policy must use the new ids."
    ),
)
@click.option(
    "--policy-id-base",
    default=DEFAULT_POLICY_ID_BASE,
    show_default=True,
    help=(
        "Base URI for policy ids that are not absolute URIs: an XACML 2.0/3.0 "
        "PolicyId=\"root\" gets <base>root, and every reference to it is rewritten the "
        "same; the rewrite is reported, and refused under --strict."
    ),
)
@click.option(
    "--category-base",
    default=DEFAULT_CATEGORY_BASE,
    show_default=True,
    help=(
        "Base URI for XACML 2.0/3.0 attribute categories that are not absolute URIs: "
        "Category=\"access-subject\" becomes <base>access-subject. Reported as a content "
        "change, refused under --strict; requests must use the new category."
    ),
)
@click.option(
    "--notice-id-base",
    default=DEFAULT_NOTICE_ID_BASE,
    show_default=True,
    help=(
        "Base URI for XACML 2.0/3.0 ObligationIds and AdviceIds that are not absolute URIs: "
        "AdviceId=\"webSiteURL\" becomes <base>webSiteURL. Reported as a content change, "
        "refused under --strict; the PEP must recognise the new id."
    ),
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
@click.option(
    "--full-uris",
    is_flag=True,
    default=False,
    help=(
        "Write those attribute ids out in full. By default the base is defined once, as the "
        "short identifier 'attr', and each id is written {attr}<name>."
    ),
)
@click.option(
    "--provenance",
    is_flag=True,
    default=False,
    help=(
        "Stamp source language, tool version and the conversion report into a Metadata "
        "property on the output document, so fidelity information survives the pipeline "
        "instead of living only in this process. Metadata is non-normative and a PDP must "
        "ignore it, but the spec change is proposed, not adopted "
        "(acal-community/tools#12) — the published schemas do not admit it, so --validate "
        "checks against the proposal in docs/proposals/metadata/ instead."
    ),
)
@click.option(
    "--validate",
    is_flag=True,
    default=False,
    help="Validate the output with the appropriate ACAL validator.",
)
@_importer_option(
    "debug",
    "--debug",
    is_flag=True,
    default=False,
    help=(
        "For ALFA input: dump the collected symbol table (attributes, obligations, advice) "
        "to stderr before converting. Useful for debugging shorthand resolution."
    ),
)
def main(input_file, from_fmt, to_fmt, output, validate, strict, no_strict, id_base,
         policy_id_base, category_base, notice_id_base, accept_semantic_changes, full_uris,
         provenance, include_files=(), debug=False, fail_closed=False):
    if no_strict:
        strict = False
    """Convert ACAL policy documents between formats.

    Reads a policy in any supported source language (see the --from choices, which are
    derived from the acal-core language registry) and outputs YACAL or JACAL.

    Use --strict (recommended for security use cases) to turn any warning into
    a hard error. Use --no-strict to allow warnings for deprecated-but-harmless
    constructs (like IncludeInResult).

    For ALFA input, use --include to supply attribute-registry files (e.g.
    standard-attributes.alfa, attributes.alfa) that define the attribute
    shorthand names referenced in the policy file.
    """
    fmt = from_fmt or detect_format(input_file)

    if include_files and fmt and not takes_option(fmt, "include"):
        click.echo(
            f"Warning: --include is only meaningful for an input that reads declarations from "
            f"other files, such as ALFA (got --from {fmt!r}). "
            "The included files will be ignored.",
            err=True,
        )

    if provenance and validate:
        # Say this up front rather than let a PASS be read as conformance. The document
        # is checked against the published schemas *plus* the metadata proposal; the
        # validator repeats the caveat on its own result line.
        click.echo(
            "Note: --provenance emits a Metadata property, which the published ACAL "
            "schemas do not admit — the spec change is proposed, not adopted "
            "(acal-community/tools#12). --validate will apply the proposal in "
            "docs/proposals/metadata/, so a PASS here is not a conformance result.",
            err=True,
        )

    if fmt is None:
        ext = Path(input_file).suffix or "(none)"
        choices = "|".join(READ_FORMATS)
        raise click.UsageError(
            f"Cannot determine input format from extension {ext!r}. "
            f"Use --from [{choices}] to specify."
        )

    try:
        data, report = load_with_report(
            input_file, fmt, strict=strict, include=include_files,
            debug=debug, fail_closed=fail_closed, id_base=id_base, full_uris=full_uris,
            policy_id_base=policy_id_base, category_base=category_base,
            notice_id_base=notice_id_base, accept_semantic_changes=accept_semantic_changes,
        )
        if provenance:
            acal_metadata.stamp_provenance(data, report, tool=_tool_identity())
    except RecursionError:
        raise click.ClickException(_TOO_DEEP) from None
    except Exception as exc:
        notes = getattr(exc, "conversion_notes", None)
        if notes:
            click.echo("Conversion notes before the refusal:", err=True)
            for note in notes:
                click.echo(f"  - {note}", err=True)
        raise click.ClickException(str(exc)) from exc
    _print_report(report)

    # The whole document is written in memory first: a writer that refuses part-way leaves an
    # existing output file as it was, and creates none. The target is opened only then, so a
    # symbolic link is still followed and /dev/stdout still works.
    try:
        # The source representation decides what an omitted MediaType meant (ACAL Core 7.36):
        # every XACML version reads as XML content, the importers have none.
        text = write_to_string(data, to_fmt,
                               source=fmt if fmt in ("jacal", "yacal", "xacml") else None)
    except RecursionError:
        raise click.ClickException(_TOO_DEEP) from None
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    # Encoded before the target is opened, too: a character the output cannot carry (a lone
    # surrogate, which JSON can escape but XML cannot hold) is refused, not left half-written.
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        char = exc.object[exc.start]
        carrier = "XML" if to_fmt == "xacml" else "UTF-8 text"
        raise click.ClickException(
            f"The converted document holds U+{ord(char):04X}, a lone surrogate, which {carrier} "
            "cannot carry; nothing was written.") from None
    try:
        if output == "-":
            sys.stdout.write(text)
        else:
            with open(output, "w", encoding="utf-8") as fh:
                fh.write(text)
    except OSError as exc:
        raise click.ClickException(str(exc)) from exc

    if validate:
        if output == "-":
            click.echo(
                "Warning: --validate requires an output file (-o). Skipping validation.",
                err=True,
            )
        else:
            sys.exit(_validate(output, to_fmt, provenance=provenance))


# Content-change kinds that only the converted document itself uses.
_LOCAL_KINDS = frozenset({"rule id", "variable id", "regular expression"})


# Python's own recursion limit, met by a document nested very deeply: an input acceptance limit of
# the converter, not a fault of the document.
_TOO_DEEP = ("The document nests deeper than this converter can follow (an input acceptance limit "
             "of the converter, not a fault of the document); nothing was written.")


def _print_report(report) -> None:
    """What the conversion changed, to stderr: content first, then everything else.

    Content changes are values, not syntax, rewritten so the output conforms, and listed on their
    own, old value and new. Most are values the policy shares with requests, PEPs or other
    documents (an attribute id, policy id, issuer, category or notice id), and whoever submits
    the converted policy must make the same change wherever the old value is used; the report
    names those kinds. Rule and variable ids, and the regular expressions the policy writes, are
    used only inside the policy.
    """
    changes = report.content_changes()
    if changes:
        click.echo("Content changed so the output conforms (old value -> new value):", err=True)
        width = max(len(kind) for kind, _, _ in changes)
        for kind, old, new in changes:
            click.echo(f"  {kind:<{width}}  {old!r}  ->  {new!r}", err=True)
        # Rule and variable ids and literal regular expressions are used only inside the policy.
        # Every other kind is matched
        # against something outside it: attribute ids, issuers and categories by requests and
        # PEPs, notice ids by PEPs, policy ids by references in other policies.
        kinds = list(dict.fromkeys(kind for kind, _, _ in changes))
        shared = [k for k in kinds if k not in _LOCAL_KINDS]
        if shared:
            click.echo(
                "  Make the same change in the requests, PEPs and other documents that use "
                f"them: {', '.join(shared)}.", err=True)
        if any(k in ("rule id", "variable id") for k in kinds):
            click.echo(
                "  Rule and variable ids are used only inside the policy; nothing outside it "
                "needs to change for them.", err=True)
        if "regular expression" in kinds:
            click.echo(
                "  The regular expressions are the ones the policy writes; nothing outside it needs "
                "to change for them, but a pattern a request supplies must use current block names.",
                err=True)
    others = [n for n in report.notes if n.kind != CONTENT]
    if others:
        click.echo("Conversion notes (how the source's meaning was carried across):", err=True)
        for note in others:
            click.echo(f"  - {note.message}", err=True)


def _tool_identity() -> str:
    """Name and version of this converter, for the provenance `tool` attribute."""
    try:
        from importlib.metadata import version
        return f"acal-convert/{version('acal-converter')}"
    except Exception:
        # An editable checkout without installed metadata should still convert.
        return "acal-convert"


def _validate(path: str, fmt: str, provenance: bool = False) -> int:
    cmd = {"yacal": "yacal-validate", "jacal": "jacal-validate", "xacml": "xacml-validate"}[fmt]
    argv = [cmd, path]
    if provenance:
        # We wrote the Metadata property, so we are the ones who have to say which
        # unadopted proposal admits it. Passing the name rather than a blanket
        # "be lenient" flag keeps the validator's result honest about what it applied.
        argv += ["--proposal", "metadata"]
    result = subprocess.run(argv, capture_output=False)
    return result.returncode
