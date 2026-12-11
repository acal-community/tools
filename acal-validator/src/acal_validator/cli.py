"""acal-validate: validate a policy in any ACAL serialization, and do nothing else to it."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from . import __version__
from .config import load as load_config
from .detect import SERIALIZATIONS, DetectionError, detect

_LABELS = {"yacal": "YACAL (YAML)", "jacal": "JACAL (JSON)", "xacml": "XACML 4.0 (XML)"}


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("policy_file", metavar="FILE", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--format", "fmt",
    type=click.Choice(SERIALIZATIONS),
    help="Skip detection and validate as this serialization.",
)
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
    help="YACAL/JACAL only: another document to load definitions from (repeatable).",
)
@click.option(
    "--proposal", "proposal_names",
    multiple=True,
    metavar="NAME",
    help="YACAL/JACAL only: also admit an unadopted schema proposal (repeatable).",
)
@click.version_option(__version__, prog_name="acal-validate")
def main(
    policy_file: Path,
    fmt: str | None,
    output_json: bool,
    refresh_schemas: bool,
    include_paths: tuple[Path, ...],
    proposal_names: tuple[str, ...],
) -> None:
    """Validate an ACAL policy in YACAL (YAML), JACAL (JSON) or XACML 4.0 (XML).

    \b
    The serialization is detected from the file's content, not its extension,
    and the matching validator runs exactly as yacal-validate, jacal-validate
    or xacml-validate would: same checks, same output, same exit code. The
    policy is only validated, never converted or changed.

    \b
    Exit codes:
      0  valid and fully evaluated
      1  validation failed (one or more errors)
      2  incomplete (a constraint was not evaluated), or a tool error

    \b
    Configuration (optional), one file for every serialization:
      acal-validator.toml  in the current directory, or
      ~/.config/acal-validator/config.toml

      [schemas]
      source = "https://github.com/oasis-tcs/xacml-spec"   # or a local spec checkout
      branch = "v1.0-csd02"   # the default; a branch such as "main" draws a warning

    The validators' own configuration files are not read by acal-validate.
    """
    if fmt is None:
        try:
            fmt = detect(policy_file)
        except DetectionError as exc:
            click.echo(f"error: {exc}", err=True)
            sys.exit(2)

    if fmt == "xacml" and (include_paths or proposal_names):
        used = " and ".join(
            name for name, given in (("--include", include_paths), ("--proposal", proposal_names))
            if given
        )
        click.echo(
            f"error: '{policy_file.name}' is {_LABELS['xacml']}, and {used} applies only to "
            "YACAL and JACAL documents.",
            err=True,
        )
        sys.exit(2)

    schemas = load_config().schemas
    common = {
        "output_json": output_json,
        "refresh_schemas": refresh_schemas,
        "source": schemas.source,
        "branch": schemas.branch,
    }
    if fmt == "xacml":
        from xacml_validator.cli import run as run_xacml

        sys.exit(run_xacml(policy_file, **common))

    if fmt == "jacal":
        from jacal_validator.cli import run
    else:
        from yacal_validator.cli import run
    sys.exit(run(
        policy_file, **common, include_paths=include_paths, proposal_names=proposal_names,
    ))
