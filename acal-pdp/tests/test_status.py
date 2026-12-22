"""Section 8.17 exception handling and Annex D.8 status codes: unsupported optional object types
and functions, mandatory features not implemented yet (gaps), errors in the request itself, and
the supported integer interval (Annex C.2.6)."""
from __future__ import annotations

from acal_pdp.config import INT64, Config
from acal_pdp.functions import IMPLEMENTATIONS
from helpers import (
    EMPTY_REQUEST, OK, PROCESSING, SUBJECT, SYNTAX, apply, attr, decide, designator, dt, entity, fn,
    nested, policy, request, result_of, rule, status, true, val,
)

R = EMPTY_REQUEST


def outcome_of(p: dict, req: dict = R, **kwargs):
    return decide(req, p, **kwargs)


# --- Section 8.17.1 --------------------------------------------------------------------------

def test_unsupported_optional_object_type_is_syntax_error_even_when_not_reached():
    selector = {"JSONPathAttributeSelector": {"Category": SUBJECT, "Path": "$.a"}}
    # The rule holding the selector is never reached (the first rule decides), but the policy
    # contains it.
    p = policy("urn:example:p", "first-applicable", rule("a", "Permit"),
               rule("b", "Permit", apply("string-is-in", val("x"), selector)))
    out = outcome_of(p)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == SYNTAX
    assert out.findings.unsupported == ["JSONPathAttributeSelector"]
    assert out.findings.gaps == []


def test_quantified_expression_is_unsupported():
    forany = {"ForAny": {"VariableId": "x", "Domain": apply("string-bag"), "Iterant": true()}}
    out = outcome_of(policy("urn:example:p", "deny-overrides", rule("r", "Permit", forany)))
    assert status(out) == SYNTAX


def test_policy_issuer_is_unsupported():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit"))
    p["PolicyIssuer"] = {"Attribute": [{"AttributeId": "urn:example:who", "Value": ["admin"]}]}
    assert status(outcome_of(p)) == SYNTAX


def test_unsupported_optional_function_is_processing_error_not_a_gap():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "access-permitted", val("urn:example:category", "anyURI"),
        val({"Attribute": [{"AttributeId": "urn:example:a", "Value": ["x"]}]}))))
    out = outcome_of(p)
    assert status(out) == PROCESSING
    assert out.findings.gaps == []
    assert out.findings.unsupported == [fn("access-permitted")]


def test_an_implemented_optional_function_can_be_declared_unsupported():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "is-empty", apply("string-bag"))))
    assert result_of(outcome_of(p))["Decision"] == "Permit"
    out = outcome_of(p, config=Config(unsupported_functions=frozenset({"is-empty"})))
    assert status(out) == PROCESSING


def test_a_mandatory_function_not_implemented_is_a_gap(monkeypatch):
    # Every mandatory function is implemented; remove one to see how a gap is treated.
    monkeypatch.delitem(IMPLEMENTATIONS, "string-starts-with")
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-starts-with", val("abc"), val("a"))))
    out = outcome_of(p)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING
    assert out.findings.gaps == [fn("string-starts-with")]


def test_a_gap_reached_inside_a_function_is_reported():
    # A Unicode block escape in a regular expression is not implemented yet (regex.py).
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-regexp-match", val("abc"), val("^\\p{IsBasicLatin}+$"))))
    out = outcome_of(p)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING
    assert out.findings.gaps == ["the Unicode block escape \\p{IsBasicLatin} in a regular expression"]


def test_a_gap_in_a_literal_regular_expression_makes_the_policy_indeterminate():
    # The pattern is checked before the policy is evaluated (R15), so an or() that another
    # argument settles cannot pass the gap off as a result.
    p = policy("urn:example:p", "first-applicable", rule("r", "Permit", apply(
        "or", apply("string-regexp-match", val("a"), val("^\\p{IsBasicLatin}$")), true())))
    out = outcome_of(p)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING
    assert out.findings.gaps == ["the Unicode block escape \\p{IsBasicLatin} in a regular expression"]


def test_a_gap_in_a_literal_pattern_applied_by_a_higher_order_function_is_found_too():
    p = policy("urn:example:p", "first-applicable", rule("r", "Permit", apply(
        "or", apply("any-of", {"Function": {"Id": fn("string-regexp-match")}}, val("a"),
                    apply("string-bag", val("b"), val("\\p{IsBasicLatin}"))), true())))
    out = outcome_of(p)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert out.findings.gaps == ["the Unicode block escape \\p{IsBasicLatin} in a regular expression"]


def test_a_pattern_from_the_request_is_checked_when_it_is_evaluated():
    # Reading R38: the gap is that expression's Indeterminate; or() settles without it.
    req = request(entity(SUBJECT, attr("urn:example:pattern", "^\\p{IsBasicLatin}$")))
    p = policy("urn:example:p", "first-applicable", rule("r", "Permit", apply(
        "or", apply("string-regexp-match", val("a"), apply(
            "string-one-and-only", designator("urn:example:pattern"))), true())))
    out = outcome_of(p, req)
    assert result_of(out)["Decision"] == "Permit"
    assert out.findings.gaps == ["the Unicode block escape \\p{IsBasicLatin} in a regular expression"]


def test_an_unknown_function_is_processing_error():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit",
                                                       {"Apply": {"FunctionId": "urn:example:f"}}))
    out = outcome_of(p)
    assert status(out) == PROCESSING
    assert out.findings.gaps == []


def test_scan_is_per_policy_so_a_sibling_policy_still_decides(monkeypatch):
    monkeypatch.delitem(IMPLEMENTATIONS, "string-starts-with")
    bad = nested(policy("urn:example:bad", "deny-overrides", rule("r", "Deny", apply(
        "string-starts-with", val("abc"), val("a")))))
    good = nested(policy("urn:example:good", "deny-overrides", rule("r", "Permit")))
    p = policy("urn:example:p", "permit-overrides", bad, good)
    out = outcome_of(p)
    assert result_of(out)["Decision"] == "Permit"
    assert out.findings.gaps == [fn("string-starts-with")]  # reached, so reported


# --- Annex C.2.6 / Section 8.17.1: integer literals -------------------------------------------

def test_out_of_interval_literal_makes_the_policy_indeterminate_even_if_not_reached():
    big = val(str(2 ** 63), "integer")
    p = policy("urn:example:p", "first-applicable", rule("a", "Permit"),
               rule("b", "Permit", apply("integer-equal", big, val(1))))
    assert result_of(outcome_of(p))["Decision"] == "Permit"  # unbounded: no problem
    out = outcome_of(p, config=Config(integer_interval=INT64))
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING


def test_int64_interval_bounds_arithmetic_results():
    two62 = 2 ** 62
    within = apply("integer-equal", apply("integer-add", val(two62), val(two62), val(-two62)), val(two62))
    outside = apply("integer-equal", apply("integer-add", apply("integer-add", val(two62), val(two62)),
                                           val(-two62)), val(two62))
    config = Config(integer_interval=INT64)
    # Annex C.2.6's own example.
    assert result_of(outcome_of(policy("urn:example:p", "deny-overrides", rule("r", "Permit", within)),
                                config=config))["Decision"] == "Permit"
    out = outcome_of(policy("urn:example:p", "deny-overrides", rule("r", "Permit", outside)), config=config)
    assert status(out) == PROCESSING


def test_a_request_with_an_out_of_interval_integer_may_be_refused():
    big = {"DataType": dt("integer"), "Value": str(2 ** 64)}
    req = request(entity(SUBJECT, attr("urn:example:n", big, data_type="integer")))
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit"))
    assert result_of(decide(req, p, config=Config(integer_interval=INT64)))["Decision"] == "Permit"
    out = decide(req, p, config=Config(integer_interval=INT64, refuse_out_of_interval_requests=True))
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING
    assert out.notes


# --- Errors in the request (Sections 7.33, 7.40) --------------------------------------------

def test_repeated_category_is_syntax_error():
    req = request(entity(SUBJECT, attr("urn:example:a", "1")), entity(SUBJECT, attr("urn:example:b", "2")))
    out = decide(req, policy("urn:example:p", "deny-overrides", rule("r", "Permit")))
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == SYNTAX


def test_multi_requests_and_combined_decision_are_unsupported():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit"))
    multi = request(entity(SUBJECT, attr("urn:example:a", "1"), entity_id="s"),
                    MultiRequests={"RequestReference": [{"RequestEntityReference": ["s"]}]})
    assert status(decide(multi, p)) == PROCESSING
    combined = request(entity(SUBJECT, attr("urn:example:a", "1")), CombinedDecision=True)
    assert status(decide(combined, p)) == PROCESSING
    assert status(decide(request(entity(SUBJECT), CombinedDecision=False), p)) == OK


# --- Section 7.39: ResultEntity ---------------------------------------------------------------

def test_include_in_result_attributes_are_returned():
    req = request(entity(SUBJECT, attr("urn:example:a", "1", include=True),
                         attr("urn:example:b", "2"), entity_id="me"))
    out = decide(req, policy("urn:example:p", "deny-overrides", rule("r", "Permit")))
    assert result_of(out)["ResultEntity"] == [{
        "Category": SUBJECT, "Id": "me",
        "Attribute": [{"AttributeId": "urn:example:a", "Value": ["1"]}]}]


def test_status_ok_and_no_detail_for_a_definite_decision():
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit")))
    assert result_of(out)["Status"] == {"StatusCode": {"Value": OK}}
