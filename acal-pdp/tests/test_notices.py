"""Section 8.16 notices, and the NoticeType and AttributeAssignmentType they produce (Sections
7.28, 7.30 to 7.32)."""
from __future__ import annotations

from helpers import (
    EMPTY_REQUEST, PROCESSING, SUBJECT, apply, assign, attr, decide, designator, dt, entity,
    error, false, nested, notice, policy, request, result_of, rule, status, true, val,
)

R = EMPTY_REQUEST


def notices_of(out) -> list:
    return result_of(out).get("Notice", [])


def test_a_rules_notice_is_returned_with_its_effect():
    n = notice("urn:example:log", assign("urn:example:msg", val("hello")), obligation=True)
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[n])))
    assert notices_of(out) == [{"Id": "urn:example:log", "IsObligation": True, "AttributeAssignment": [
        {"AttributeId": "urn:example:msg", "DataType": dt("string"), "Value": ["hello"]}]}]


def test_applies_to_selects_the_effect():
    on_deny = notice("urn:example:on-deny", applies_to="Deny")
    on_permit = notice("urn:example:on-permit", applies_to="Permit")
    out = decide(R, policy("urn:example:p", "deny-overrides",
                           rule("r", "Permit", notices=[on_deny, on_permit])))
    assert [n["Id"] for n in notices_of(out)] == ["urn:example:on-permit"]


def test_a_notice_condition_false_drops_the_notice():
    n = notice("urn:example:n", condition=false())
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[n])))
    assert notices_of(out) == []
    assert result_of(out)["Decision"] == "Permit"


def test_an_indeterminate_notice_condition_makes_the_rule_indeterminate():
    n = notice("urn:example:n", condition=error())
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[n])))
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING


def test_an_indeterminate_assignment_makes_the_rule_indeterminate():
    n = notice("urn:example:n", assign("urn:example:a", apply("integer-divide", val(1), val(0))))
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[n])))
    assert result_of(out)["Decision"] == "Indeterminate"


def test_an_indeterminate_notice_that_does_not_apply_has_no_effect():
    n = notice("urn:example:n", assign("urn:example:a", apply("integer-divide", val(1), val(0))),
               applies_to="Deny", condition=error())
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[n])))
    assert result_of(out)["Decision"] == "Permit"


def test_a_policys_indeterminate_notice_makes_the_policy_indeterminate():
    n = notice("urn:example:n", condition=error())
    p = policy("urn:example:p", "deny-overrides", rule("r", "Deny"), notices=[n])
    assert result_of(decide(R, p))["Decision"] == "Indeterminate"


def test_a_bag_gives_one_assignment_per_value_and_an_empty_bag_none():
    req = request(entity(SUBJECT, attr("urn:example:role", "a", "b")))
    n = notice("urn:example:n", assign("urn:example:roles", designator("urn:example:role")),
               assign("urn:example:none", designator("urn:example:absent")),
               assign("urn:example:count", apply("string-bag-size", designator("urn:example:role")),
                      category=SUBJECT, issuer="urn:example:pdp"))
    out = decide(req, policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[n])))
    assert notices_of(out)[0]["AttributeAssignment"] == [
        {"AttributeId": "urn:example:roles", "DataType": dt("string"), "Value": ["a"]},
        {"AttributeId": "urn:example:roles", "DataType": dt("string"), "Value": ["b"]},
        {"AttributeId": "urn:example:count", "Category": SUBJECT, "Issuer": "urn:example:pdp",
         "DataType": dt("integer"), "Value": [2]},
    ]


def test_notices_follow_only_paths_whose_result_is_the_decision():
    permit_n = notice("urn:example:from-permit")
    deny_n = notice("urn:example:from-deny")
    p = policy("urn:example:p", "deny-overrides",
               rule("a", "Permit", notices=[permit_n]), rule("b", "Deny", notices=[deny_n]))
    assert [n["Id"] for n in notices_of(decide(R, p))] == ["urn:example:from-deny"]


def test_nested_policy_notices_pass_up_with_the_policys_own():
    inner = nested(policy("urn:example:i", "deny-overrides",
                          rule("r", "Permit", notices=[notice("urn:example:rule")]),
                          notices=[notice("urn:example:inner")]))
    p = policy("urn:example:p", "deny-overrides", inner, notices=[notice("urn:example:outer")])
    assert [n["Id"] for n in notices_of(decide(R, p))] == [
        "urn:example:rule", "urn:example:inner", "urn:example:outer"]


def test_no_notice_with_not_applicable_or_indeterminate():
    n = notice("urn:example:n")
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", false(), notices=[n]),
               notices=[n])
    assert "Notice" not in result_of(decide(R, p))
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", error(), notices=[n]),
               notices=[n])
    assert "Notice" not in result_of(decide(R, p))


def test_the_notice_id_may_repeat():
    n1 = notice("urn:example:mail", assign("urn:example:to", val("a@example.com")))
    n2 = notice("urn:example:mail", assign("urn:example:to", val("b@example.com")))
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[n1, n2])))
    assert [n["Id"] for n in notices_of(out)] == ["urn:example:mail", "urn:example:mail"]


def test_typed_assignment_values():
    n = notice("urn:example:n", assign("urn:example:big", val(str(2 ** 60), "integer")),
               assign("urn:example:inf", val("INF", "double")),
               assign("urn:example:day", val("2026-12-20Z", "date")))
    out = decide(R, policy("urn:example:p", "deny-overrides", rule("r", "Permit", true(), notices=[n])))
    values = [a["Value"] for a in notices_of(out)[0]["AttributeAssignment"]]
    assert values == [[{"DataType": dt("integer"), "Value": str(2 ** 60)}],
                      [{"DataType": dt("double"), "Value": "INF"}],
                      ["2026-12-20Z"]]
