"""xacml-validate CLI entrypoint."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from . import __version__
from .base import Severity, ValidationIssue
from ._sniff import refusal, sniff
from .config import PINNED_TAG, is_pinned, load as load_config, resolve_ref
from .output import as_json, human
from .schemas import SCHEMA_FILES, SchemaStore, resolve_predefined_sets
from .validator import SchemaLoadError, validate


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("policy_file", metavar="FILE", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--json", "output_json",
    is_flag=True, default=False,
    help="Emit results as JSON instead of human-readable text.",
)
@click.option(
    "--refresh-schemas",
    is_flag=True, default=False,
    help="Re-fetch schema files from the configured source before validating.",
)
@click.option(
    "--include", "include_paths",
    multiple=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    metavar="FILE",
    help=(
        "Another XACML 4.0 document to load definitions from (repeatable): shared variables, "
        "policies or short identifier sets the document references in other files."
    ),
)
@click.version_option(__version__, prog_name="xacml-validate")
def main(policy_file: Path, output_json: bool, refresh_schemas: bool,
         include_paths: tuple[Path, ...]) -> None:
    """Validate an XACML 4.0 (XML) policy document.

    \b
    XACML 4.0 is the XML serialization of ACAL 1.0. The document is checked
    against the published XSD 1.1 schemas (core, XPath and JSONPath profiles),
    including their xs:assert rules. Earlier XACML versions are reported as
    such; they are separate languages, and checking one as XACML 4.0 XML
    needs an XACML 4.0 writer, which does not exist yet.

    \b
    A document that passes the schemas is then checked against the ACAL
    constraint catalog and the supplementary model checks (acal-rules), with
    identifiers compared after short-identifier expansion.

    \b
    Exit codes:
      0  valid and fully evaluated
      1  validation failed (one or more errors)
      2  incomplete (constraints not evaluated) or tool error
         (bad input, network failure, missing schemas)

    \b
    Configuration (optional):
      xacml-validator.toml  in the current directory, or
      ~/.config/xacml-validator/config.toml

      [schemas]
      source = "https://github.com/oasis-tcs/xacml-spec"
      branch = "v1.0-csd02"   # the default; a branch such as "main" draws a warning
    """
    # By content, not extension: a document is refused only when it holds another
    # serialization (an empty file is left to the validator, which reports it).
    found = sniff(policy_file)
    if found is not None and found != "xacml":
        click.echo(refusal(policy_file, found, "xacml"), err=True)
        sys.exit(2)

    sys.exit(run(
        policy_file, output_json=output_json, refresh_schemas=refresh_schemas,
        include_paths=include_paths,
    ))


def run(
    policy_file: Path,
    *,
    output_json: bool = False,
    refresh_schemas: bool = False,
    source: str | None = None,
    branch: str | None = None,
    include_paths: tuple[Path, ...] = (),
) -> int:
    """Validate *policy_file* and print the result; return the exit code.

    The command's body, without its file-extension check, so that a caller which has
    already identified the document by its content (acal-validate) can use it directly.
    *source* and *branch*, when given, replace this tool's configuration file, so a caller
    with its own configuration (acal-validate) is not overridden by ours.
    """
    cfg = load_config()
    if source is not None:
        cfg.schemas.source = source
    if branch is not None:
        cfg.schemas.branch = branch
    store = SchemaStore(
        source=cfg.schemas.source,
        branch=resolve_ref(cfg.schemas.branch),
        refresh=refresh_schemas,
    )

    try:
        # Every file is required. The profile schemas import the core one by relative
        # location, so all of them are resolved into the same directory before any is loaded.
        core = store.resolve(SCHEMA_FILES["core_structure"])
        xpath = store.resolve(SCHEMA_FILES["xpath_structure"])
        jsonpath = store.resolve(SCHEMA_FILES["jsonpath_structure"])
        catalog = store.resolve(SCHEMA_FILES["core_constraints"])
        resolve_predefined_sets(store)
        result = validate(
            policy_file,
            core_structure_path=core,
            xpath_structure_path=xpath,
            jsonpath_structure_path=jsonpath,
            core_constraints_path=catalog,
            include_paths=list(include_paths),
        )
    except FileNotFoundError as exc:
        click.echo(
            f"error: {exc}\n"
            "Schemas not cached. Run with --refresh-schemas to fetch them.",
            err=True,
        )
        return 2
    except SchemaLoadError as exc:
        click.echo(f"error: {exc}", err=True)
        return 2
    except Exception as exc:
        click.echo(f"error: {exc}", err=True)
        return 2

    result.schema_source = store.description
    if store.is_url and not is_pinned(cfg.schemas.branch):
        result.add_issue(ValidationIssue(
            severity=Severity.WARNING,
            message=(
                f"Schemas come from '{cfg.schemas.branch}', not the {PINNED_TAG} release this "
                "tool is tested against. A branch moves: the cached copy may be out of date, "
                "and --refresh-schemas may change the rules being applied."
            ),
            rule_id="schemas:unpinned-reference",
        ))

    if output_json:
        as_json(result, policy_file.name)
    else:
        human(result, policy_file.name)

    if not result.valid:
        return 1
    elif result.incomplete:
        return 2
    else:
        return 0
