"""acal-evaluate: evaluate one request against one policy or bundle, and print the Response."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import click

from . import OUTPUT_FORMAT_VERSION, __version__
from .config import INT64, Config, parse_timezone, unicode_version_problem
from .errors import processing_error, syntax_error
from .loader import Document, InputRefused, Spec, ToolError, load
from .pdp import assemble, evaluate, invalid_response, request_of
from .values import parse_lexical

EXIT_DECIDED = 0
EXIT_REFUSED = 1
EXIT_TOOL_ERROR = 2
EXIT_GAP = 3


def _print(obj: dict, compact: bool) -> None:
    text = json.dumps(obj, ensure_ascii=False, allow_nan=False,
                      indent=None if compact else 2, separators=(",", ":") if compact else None)
    click.echo(text)


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("request_file", metavar="REQUEST",
                type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("policy_file", metavar="POLICY",
                type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--include", "include_paths", multiple=True, metavar="FILE",
              type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Another policy, bundle, shared variable or short identifier set the PDP "
                   "holds (repeatable).")
@click.option("--entry", metavar="POLICY-ID",
              help="The PolicyId the entry point references, in place of a Bundle's own "
                   "PolicyReference (the most recent version).")
@click.option("--spec-source", metavar="PATH|URL",
              help="Where the specification files come from: a local checkout or the published "
                   "repository. Default: acal-validator's configuration (the pinned release).")
@click.option("--no-validate", is_flag=True, help="Evaluate without validating the inputs first.")
@click.option("--invalid", "invalid_input", type=click.Choice(["refuse", "indeterminate"]),
              default="refuse", show_default=True,
              help="An input that fails validation: refuse it (exit 1), or answer Indeterminate "
                   "as Section 8.17.2 specifies.")
@click.option("--indeterminate-status", type=click.Choice(["determining", "first"]),
              default="determining", show_default=True,
              help="Which child's status an Indeterminate deny-overrides or permit-overrides "
                   "result carries.")
@click.option("--integer-interval", type=click.Choice(["unbounded", "int64"]),
              default="unbounded", show_default=True,
              help="The supported integer interval (Annex C.2.6).")
@click.option("--refuse-out-of-interval-requests", is_flag=True,
              help="Refuse, before evaluation, a request holding an integer outside the "
                   "interval (Annex C.2.6).")
@click.option("--implicit-timezone", default="Z", show_default=True, metavar="TZ",
              help="The implicit timezone (Annex C.2): Z, or +hh:mm / -hh:mm.")
@click.option("--now", metavar="DATETIME",
              help="The date and time of the request (Section 8.4.6), as an xs:dateTime. "
                   "Default: the clock.")
@click.option("--no-missing-detail", is_flag=True,
              help="Leave MissingAttributeDetail out of a missing-attribute status.")
@click.option("--unsupported-function", "unsupported", multiple=True, metavar="ID",
              help="Treat an optional function as unsupported (repeatable).")
@click.option("--trace", is_flag=True, help="Print each rule and policy result to stderr.")
@click.option("--compact", is_flag=True, help="Print the JSON on one line.")
@click.version_option(__version__, prog_name="acal-evaluate")
def main(request_file: Path, policy_file: Path, include_paths: tuple[Path, ...],
         entry: str | None, spec_source: str | None, no_validate: bool, invalid_input: str,
         indeterminate_status: str, integer_interval: str,
         refuse_out_of_interval_requests: bool, implicit_timezone: str, now: str | None,
         no_missing_detail: bool, unsupported: tuple[str, ...], trace: bool,
         compact: bool) -> None:
    """Evaluate REQUEST against POLICY and print the Response as JSON.

    REQUEST is an ACAL Request; POLICY is a Policy or a Bundle. Each is XACML 4.0, JACAL or
    YACAL, recognised by its content. Nothing is written beside them.

    \b
    Exit codes:
      0  a Response was rendered (any Decision, Indeterminate included)
      3  a Response was rendered, but evaluation reached a mandatory feature this
         evaluator does not implement yet; "gaps" names it
      1  an input was refused: not ACAL, unreadable, or invalid
      2  tool error: a file or the specification files could not be read
    """
    # The integer value space is unbounded (Annex C.2.6): lift CPython's limit on converting
    # long decimal strings, which would otherwise refuse a valid literal.
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)

    envelope: dict[str, Any] = {
        "format": OUTPUT_FORMAT_VERSION, "tool": "acal-evaluate", "version": __version__,
    }
    try:
        if now is not None:
            parse_lexical("dateTime", now)
        config = Config(
            integer_interval=None if integer_interval == "unbounded" else INT64,
            refuse_out_of_interval_requests=refuse_out_of_interval_requests,
            implicit_timezone=parse_timezone(implicit_timezone),
            now=now,
            missing_attribute_detail=not no_missing_detail,
            indeterminate_status=indeterminate_status,
            unsupported_functions=frozenset(u.rsplit(":", 1)[-1] for u in unsupported),
            invalid_input=invalid_input,
        )
    except Exception as exc:  # noqa: BLE001 - a bad option value
        raise click.UsageError(str(exc)) from None
    envelope["configuration"] = config.as_json()

    try:
        problem = unicode_version_problem()
        if problem is not None:
            raise ToolError(problem)
        spec = Spec(spec_source)
        envelope["specification"] = spec.description()
        includes = list(include_paths)
        policy = load(policy_file, includes, spec, not no_validate)
        request = load(request_file, [], spec, not no_validate)
        # An included document is validated with everything else the PDP holds, so a reference
        # it makes into the policy or another include resolves.
        included = [load(p, [policy_file, *(q for q in includes if q != p)], spec, not no_validate)
                    for p in includes]
        envelope["inputs"] = {"request": request.describe(), "policy": policy.describe(),
                              "include": [d.describe() for d in included]}
        invalid = [d for d in (request, policy, *included) if d.validation.state == "invalid"]
        if invalid:
            if config.invalid_input == "refuse":
                raise InputRefused(invalid[0].path, "It failed validation.", invalid[0].validation)
            # Section 8.17.2: invalid syntax gives syntax-error; invalid static data types give
            # processing-error.
            status = (processing_error if all(d.validation.type_errors_only for d in invalid)
                      else syntax_error)("An input failed validation: see evaluator.inputs.").status
            envelope.update(gaps=[], unsupported=[], refused=None)
            _print({"Response": invalid_response(status), "evaluator": envelope}, compact)
            sys.exit(EXIT_DECIDED)
        sets = spec.short_id_sets()
        bundle = assemble(policy, included, sets, entry)
        request_model = request_of(request, sets)
    except InputRefused as exc:
        envelope["refused"] = {"file": str(exc.path), "reason": exc.reason}
        if exc.validation is not None:
            envelope["refused"]["validation"] = exc.validation.as_json()
        click.echo(f"refused: {exc.path}: {exc.reason}", err=True)
        _print({"Response": None, "evaluator": envelope}, compact)
        sys.exit(EXIT_REFUSED)
    except ToolError as exc:
        envelope["error"] = str(exc)
        click.echo(f"error: {exc}", err=True)
        _print({"Response": None, "evaluator": envelope}, compact)
        sys.exit(EXIT_TOOL_ERROR)

    tracer = (lambda line: click.echo(line, err=True)) if trace else None
    outcome = evaluate(request_model, bundle, config, tracer)
    envelope.update(
        gaps=outcome.findings.gaps,
        unsupported=outcome.findings.unsupported,
        refused=None,
        notes=outcome.notes,
    )
    _print({"Response": outcome.response, "evaluator": envelope}, compact)
    sys.exit(EXIT_GAP if outcome.findings.gaps else EXIT_DECIDED)


__all__ = ["main", "Document"]
