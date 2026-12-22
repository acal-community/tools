"""A native JSON or YAML literal keeps its fixed data type (Core 7.15 rule 2(b), 7.16; JACAL
5.2.2.1 items 1 to 3; YACAL 5.4.4.1 to 5.4.4.3, 5.4.4.5). At a position that takes another type
it is a static data type error (Core 8.5), so a policy holding one is Indeterminate with
processing-error (Section 8.17.2, reading R1), in JACAL and YACAL alike, as the typed form is.
A plain string where the type has a native form stays a fault of the representation."""
from __future__ import annotations

import pytest

from helpers import PROCESSING, SYNTAX, apply, policy, rule, val
from test_cli import age_request, decision_of, run, write

CASES = {
    "integer as a string argument": apply("string-equal", val("a"), val(5)),
    "boolean as n-of's count": apply("n-of", val(True), val(True)),
    "float as an integer argument": apply("integer-greater-than", val(1.5), val(1)),
    "integers as ternary-if's branches": apply("ternary-if", val(True), val(1), val(0)),
    "integer in a string-bag, nested": apply("string-is-in", val("a"), apply(
        "string-bag", val("a"), val(7))),
}


def _status(out: dict) -> str:
    return out["Response"]["Result"][0]["Status"]["StatusCode"]["Value"]


def _rules(out: dict) -> set[str]:
    issues = out["evaluator"]["inputs"]["policy"]["validation"]["issues"]
    return {i["rule_id"].split(":", 1)[-1] for i in issues if i["severity"] == "error"}


@pytest.mark.parametrize("fmt", ["jacal", "yacal"])
@pytest.mark.parametrize("case", sorted(CASES))
def test_a_native_literal_of_another_type_is_a_static_type_error(spec_dir, tmp_path, fmt, case):
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", CASES[case]))
    pol = write(tmp_path, f"pol.{'json' if fmt == 'jacal' else 'yaml'}", {"Policy": p}, fmt)
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 1  # refused by default, like any invalid input
    assert _rules(out) == {"function-argument-datatype"}, out["evaluator"]["inputs"]["policy"]
    code, out = run(spec_dir, str(req), str(pol), "--invalid", "indeterminate")
    assert code == 0
    assert decision_of(out) == "Indeterminate"
    assert _status(out) == PROCESSING


@pytest.mark.parametrize("fmt", ["jacal", "yacal"])
def test_a_string_where_the_type_has_a_native_form_is_still_a_syntax_error(spec_dir, tmp_path, fmt):
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "integer-equal", val("5"), val(5))))
    pol = write(tmp_path, f"pol.{'json' if fmt == 'jacal' else 'yaml'}", {"Policy": p}, fmt)
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol), "--invalid", "indeterminate")
    assert _rules(out) == {"value-representation-matches-datatype"}
    assert decision_of(out) == "Indeterminate"
    assert _status(out) == SYNTAX
