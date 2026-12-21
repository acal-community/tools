"""Policy references (Sections 7.10, 7.11, 8.13, 7.48), parameters (7.6, 7.49), variables (7.13,
8.8) and shared variables (7.14, 7.26)."""
from __future__ import annotations

from acal_pdp.expressions import Bundle
from acal_pdp.pdp import evaluate
from acal_pdp.config import Config
from helpers import (
    EMPTY_REQUEST, PROCESSING, apply, decide, decision, designator, ev, false, nested, policy,
    reference, result_of, rule, status, true, val, var,
)

import pytest

from acal_pdp.errors import Indeterminate

R = EMPTY_REQUEST


def permit_if(expr: dict) -> dict:
    return rule("r", "Permit", expr)


# --- Section 8.13 and 7.10 -----------------------------------------------------------------

def test_reference_resolves_to_the_most_recent_matching_version():
    v1 = policy("urn:example:t", "deny-overrides", rule("r", "Deny"), version="1.0")
    v2 = policy("urn:example:t", "deny-overrides", rule("r", "Permit"), version="1.2")
    v3 = policy("urn:example:t", "deny-overrides", rule("r", "Deny"), version="2.0")
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", "1.*"))
    assert decision(R, top, policies=(v1, v2, v3)) == "Permit"
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t"))
    assert decision(R, top, policies=(v1, v2, v3)) == "Deny"  # 2.0, any version acceptable
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", "1.0"))
    assert decision(R, top, policies=(v1, v2, v3)) == "Deny"


def test_reference_plus_matches_a_component_and_every_later_one():
    # 7.1.2.3.5: "a +, which can only be the last component, is satisfied by its own component
    # and by every component after it".
    v1 = policy("urn:example:t", "deny-overrides", rule("r", "Deny"), version="1.1")
    v2 = policy("urn:example:t", "deny-overrides", rule("r", "Permit"), version="1.3")
    v3 = policy("urn:example:t", "deny-overrides", rule("r", "Deny"), version="1.2.7")
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", "1.2.+"))
    assert status(decide(R, top, policies=(v1, v2))) == PROCESSING  # nothing matches
    assert decision(R, top, policies=(v1, v2, v3)) == "Deny"
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", "1.+"))
    assert decision(R, top, policies=(v1, v2, v3)) == "Permit"  # 1.3 is the most recent


def test_a_missing_version_component_is_zero():
    v = policy("urn:example:t", "deny-overrides", rule("r", "Permit"), version="1")
    for match in ("1", "1.0", "1.0.0"):
        top = policy("urn:example:top", "first-applicable", reference("urn:example:t", match))
        assert decision(R, top, policies=(v,)) == "Permit"
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", "1.1"))
    assert status(decide(R, top, policies=(v,))) == PROCESSING


def test_unresolved_reference_is_indeterminate_processing_error():
    top = policy("urn:example:top", "first-applicable", reference("urn:example:absent"))
    out = decide(R, top)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", "9.*"))
    t = policy("urn:example:t", "deny-overrides", rule("r", "Permit"))
    assert status(decide(R, top, policies=(t,))) == PROCESSING


def test_unresolved_reference_is_indeterminate_dp_to_its_parent():
    top = policy("urn:example:top", "permit-overrides",
                 reference("urn:example:absent"), rule("d", "Deny"))
    assert decision(R, top) == "Indeterminate"  # Indeterminate{DP} beside Deny


def test_a_reference_selects_only_policies_not_nested_in_another():
    holder = policy("urn:example:holder", "deny-overrides",
                    nested(policy("urn:example:inner", "deny-overrides", rule("r", "Permit"))))
    top = policy("urn:example:top", "first-applicable", reference("urn:example:inner"))
    assert status(decide(R, top, policies=(holder,))) == PROCESSING


def test_circular_reference_is_processing_error():
    a = policy("urn:example:a", "first-applicable", reference("urn:example:b"))
    b = policy("urn:example:b", "first-applicable", reference("urn:example:a"))
    out = decide(R, a, policies=(b,))
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING


def test_bundle_without_entry_point_is_not_applicable():
    # Section 7.48: no PolicyReference, NotApplicable for every request.
    out = evaluate(R, Bundle(policies=[policy("urn:example:p", "deny-overrides",
                                              rule("r", "Permit"))]), Config())
    assert result_of(out)["Decision"] == "NotApplicable"


def test_referenced_policy_does_not_see_the_referencing_policys_variables():
    t = policy("urn:example:t", "deny-overrides", permit_if(apply("boolean-equal", var("v"), val(True))))
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t"),
                 variables=[{"VariableId": "v", "Expression": true()}])
    assert status(decide(R, top, policies=(t,))) == PROCESSING


# --- Parameters (Sections 7.6, 7.11, 7.49) ---------------------------------------------------

LIMIT = {"Name": "limit", "DataType": "urn:oasis:names:tc:acal:1.0:data-type:integer"}


def parameterized(default: dict | None = None) -> dict:
    param = dict(LIMIT)
    if default is not None:
        param["Expression"] = default
    return policy("urn:example:t", "deny-overrides",
                  permit_if(apply("integer-greater-than", var("limit"), val(10))),
                  params=[param])


@pytest.mark.parametrize("args,expected", [
    ([val(11)], "Permit"),
    ([val(9)], "NotApplicable"),
    ([{"NamedArgument": {"Name": "limit", "Expression": val(11)}}], "Permit"),
])
def test_arguments(args, expected):
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", args=args))
    assert decision(R, top, policies=(parameterized(),)) == expected


def test_untyped_argument_takes_the_parameters_data_type():
    # Section 7.11: the expected data type of an argument is its parameter's.
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", args=[val("12")]))
    assert decision(R, top, policies=(parameterized(),)) == "Permit"


def test_default_value_is_used_when_no_argument_is_given():
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t"))
    assert decision(R, top, policies=(parameterized(val(20)),)) == "Permit"
    assert decision(R, top, policies=(parameterized(val(1)),)) == "NotApplicable"


def test_missing_argument_without_default_is_processing_error():
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t"))
    assert status(decide(R, top, policies=(parameterized(),))) == PROCESSING


def test_argument_of_the_wrong_kind_or_type_is_processing_error():
    bag = apply("integer-bag", val(1))
    top = policy("urn:example:top", "first-applicable", reference("urn:example:t", args=[bag]))
    assert status(decide(R, top, policies=(parameterized(),))) == PROCESSING
    top = policy("urn:example:top", "first-applicable",
                 reference("urn:example:t", args=[val(True)]))
    assert status(decide(R, top, policies=(parameterized(),))) == PROCESSING


def test_arguments_are_evaluated_where_the_reference_is():
    # The argument refers to the referencing policy's variable.
    top = policy("urn:example:top", "first-applicable",
                 reference("urn:example:t", args=[var("mine")]),
                 variables=[{"VariableId": "mine", "Expression": val(50)}])
    assert decision(R, top, policies=(parameterized(),)) == "Permit"


def test_lone_policy_with_a_required_parameter_cannot_be_the_entry_point():
    assert status(decide(R, parameterized())) == PROCESSING


# --- Variables (Sections 7.13, 8.8) ------------------------------------------------------------

def test_variable_definitions_in_policy_and_rule_scopes():
    r = rule("r", "Permit", apply("integer-equal", var("x"), var("y")),
             variables=[{"VariableId": "y", "Expression": apply("integer-add", var("x"), val(0))}])
    p = policy("urn:example:p", "deny-overrides", r,
               variables=[{"VariableId": "x", "Expression": val(3)}])
    assert decision(R, p) == "Permit"


def test_nested_policy_sees_the_enclosing_policys_variables():
    inner = nested(policy("urn:example:i", "deny-overrides",
                          permit_if(apply("boolean-equal", var("flag"), val(True)))))
    p = policy("urn:example:p", "deny-overrides", inner,
               variables=[{"VariableId": "flag", "Expression": true()}])
    assert decision(R, p) == "Permit"


def test_undefined_and_circular_variables_are_processing_error():
    p = policy("urn:example:p", "deny-overrides", permit_if(apply("boolean-equal", var("nope"), val(True))))
    assert status(decide(R, p)) == PROCESSING
    p = policy("urn:example:p", "deny-overrides",
               permit_if(apply("boolean-equal", var("a"), val(True))),
               variables=[{"VariableId": "a", "Expression": apply("not", var("b"))},
                          {"VariableId": "b", "Expression": apply("not", var("a"))}])
    assert status(decide(R, p)) == PROCESSING


def test_unreferenced_variable_is_not_evaluated():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit"),
               variables=[{"VariableId": "broken", "Expression": apply("integer-divide", val(1), val(0))}])
    assert decision(R, p) == "Permit"


def test_variable_value_is_computed_once_and_kept():
    # Section 8.8: the value of the definition's expression is the same for the whole evaluation.
    from acal_pdp.scope import Scope
    calls = []
    scope = Scope()
    scope.bind("v", lambda: calls.append(1) or len(calls))
    assert [scope.lookup("v").get() for _ in range(3)] == [1, 1, 1]
    assert calls == [1]


# --- Shared variables (Sections 7.14, 7.26) ---------------------------------------------------

def shared(identifier: str, expression: dict, version: str = "1.0",
           params: list | None = None) -> dict:
    body = {"Id": identifier, "Version": version, "Expression": expression}
    if params:
        body["Parameter"] = params
    return body


def svref(identifier: str, version: str | None = None, args: list | None = None) -> dict:
    body: dict = {"Id": identifier}
    if version:
        body["Version"] = version
    if args:
        body["Argument"] = args
    return {"SharedVariableReference": body}


def test_shared_variable_reference_and_version_selection():
    defs = (shared("urn:example:sv", val(1), "1.0"), shared("urn:example:sv", val(2), "1.5"),
            shared("urn:example:sv", val(3), "2.0"))
    assert ev(svref("urn:example:sv", "1.*"), shared=defs).v == 2
    assert ev(svref("urn:example:sv"), shared=defs).v == 3


def test_parameterized_shared_variable():
    param = {"Name": "n", "DataType": "urn:oasis:names:tc:acal:1.0:data-type:integer"}
    defs = (shared("urn:example:double", apply("integer-multiply", var("n"), val(2)),
                   params=[param]),)
    assert ev(svref("urn:example:double", args=[val(21)]), shared=defs).v == 42


def test_a_shared_variable_may_take_itself_as_an_argument():
    # f(f(1)): the inner reference is the caller's argument, not the definition referring to
    # itself, which is what Section 7.14 forbids.
    param = {"Name": "n", "DataType": "urn:oasis:names:tc:acal:1.0:data-type:integer"}
    defs = (shared("urn:example:double", apply("integer-multiply", var("n"), val(2)),
                   params=[param]),)
    inner = svref("urn:example:double", args=[val(1)])
    assert ev(svref("urn:example:double", args=[inner]), shared=defs).v == 4
    # A default value that refers to its own definition is still circular.
    looping = dict(param, Expression=svref("urn:example:loop"))
    defs = (shared("urn:example:loop", var("n"), params=[looping]),)
    with pytest.raises(Indeterminate) as exc:
        ev(svref("urn:example:loop"), shared=defs)
    assert exc.value.status.code == PROCESSING


def test_shared_variable_failures_are_processing_error():
    with pytest.raises(Indeterminate) as exc:
        ev(svref("urn:example:absent"))
    assert exc.value.status.code == PROCESSING
    defs = (shared("urn:example:a", svref("urn:example:b")), shared("urn:example:b", svref("urn:example:a")))
    with pytest.raises(Indeterminate) as exc:
        ev(svref("urn:example:a"), shared=defs)
    assert exc.value.status.code == PROCESSING


def test_shared_variable_from_a_policy():
    p = policy("urn:example:p", "deny-overrides",
               permit_if(apply("integer-equal", svref("urn:example:sv"), val(7))))
    assert decision(R, p, shared=(shared("urn:example:sv", val(7)),)) == "Permit"
