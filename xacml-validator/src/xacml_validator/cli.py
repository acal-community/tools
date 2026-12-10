"""xacml-validate CLI entrypoint."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from . import __version__
from .base import Severity, ValidationIssue
from .config import PINNED_TAG, is_pinned, load as load_config, resolve_ref
from .output import as_json, human
from .schemas import SCHEMA_FILES, SchemaStore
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
@click.version_option(__version__, prog_name="xacml-validate")
def main(policy_file: Path, output_json: bool, refresh_schemas: bool) -> None:
    """Validate an XACML 4.0 (XML) policy document.

    \b
    XACML 4.0 is the XML serialization of ACAL 1.0. The document is checked
    against the published XSD 1.1 schemas (core, XPath and JSONPath profiles),
    including their xs:assert rules. Earlier XACML versions are reported as
    such; they are separate languages, and checking one as XACML 4.0 XML
    needs an XACML 4.0 writer, which does not exist yet.

    \b
    The constraint catalog is not evaluated for XML yet, so a document that
    passes the schemas is reported INCOMPLETE (exit 2), not PASS.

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
    if policy_file.suffix.lower() in (".yaml", ".yml", ".json"):
        other = "yacal-validate" if policy_file.suffix.lower() != ".json" else "jacal-validate"
        click.echo(
            f"error: '{policy_file.name}' is not an XML file. "
            f"This tool validates XACML 4.0 (XML) policies. Use {other} instead.",
            err=True,
        )
        sys.exit(2)

    cfg = load_config()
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
        result = validate(
            policy_file,
            core_structure_path=core,
            xpath_structure_path=xpath,
            jsonpath_structure_path=jsonpath,
            core_constraints_path=catalog,
        )
    except FileNotFoundError as exc:
        click.echo(
            f"error: {exc}\n"
            "Schemas not cached. Run with --refresh-schemas to fetch them.",
            err=True,
        )
        sys.exit(2)
    except SchemaLoadError as exc:
        click.echo(f"error: {exc}", err=True)
        sys.exit(2)
    except Exception as exc:
        click.echo(f"error: {exc}", err=True)
        sys.exit(2)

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
        sys.exit(1)
    elif result.incomplete:
        sys.exit(2)
    else:
        sys.exit(0)
