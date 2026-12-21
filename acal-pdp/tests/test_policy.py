"""Sections 8.7, 8.9, 8.11 and 8.12: Target, Condition, the rule truth table (Table 2) and the
policy truth table (Table 3), driven through whole policies."""
from __future__ import annotations

import pytest

from acal_pdp.config import Config
from helpers import (
    EMPTY_REQUEST, MISSING, OK, PROCESSING, decide, decision, error, false, missing, nested,
    policy, result_of, rule, status, true,
)

R = EMPTY_REQUEST


def only(r: dict, algorithm: str = "deny-overrides", **kwargs) -> dict:
    return policy("urn:example:p", algorithm, r, **kwargs)


# --- Table 2: rule truth table ---------------------------------------------------------------

@pytest.mark.parametrize("effect", ["Permit", "Deny"])
def test_rule_without_condition_has_its_effect(effect):
    assert decision(R, only(rule("r", effect))) == effect


@pytest.mark.parametrize("effect", ["Permit", "Deny"])
def test_rule_condition_true_false(effect):
    assert decision(R, only(rule("r", effect, true()))) == effect
    assert decision(R, only(rule("r", effect, false()))) == "NotApplicable"


def test_rule_condition_indeterminate_gives_the_effects_extended_indeterminate():
    # Indeterminate{P} under deny-overrides alone: rule 6, Indeterminate{P}; Table 3 keeps it;
    # the PDP returns it as plain Indeterminate (Section 8.10).
    out = decide(R, only(rule("r", "Permit", error())))
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING
    # Shown by combining: Indeterminate{D} beside a Permit is Indeterminate{DP} under
    # deny-overrides, but Indeterminate{P} beside a Permit is Permit.
    assert decision(R, policy("urn:example:p", "deny-overrides",
                              rule("a", "Permit"), rule("b", "Deny", error()))) == "Indeterminate"
    assert decision(R, policy("urn:example:p", "deny-overrides",
                              rule("a", "Permit"), rule("b", "Permit", error()))) == "Permit"


# --- Section 8.7 Target and Table 3 ------------------------------------------------------------

def test_absent_target_matches():
    assert decision(R, only(rule("r", "Permit"))) == "Permit"


def test_target_no_match_is_not_applicable_without_evaluating_the_children():
    # The child would be Indeterminate if it were evaluated.
    assert decision(R, only(rule("r", "Permit", error()), target=false())) == "NotApplicable"


@pytest.mark.parametrize("children,expected", [
    ((rule("r", "Permit"),), "Indeterminate"),       # Indeterminate, Permit -> Indeterminate{P}
    ((rule("r", "Deny"),), "Indeterminate"),         # Indeterminate, Deny -> Indeterminate{D}
    ((rule("r", "Permit", false()),), "NotApplicable"),  # Indeterminate, NotApplicable -> NA
    ((), "NotApplicable"),
])
def test_target_indeterminate(children, expected):
    p = policy("urn:example:p", "deny-overrides", *children, target=error())
    assert decision(R, p) == expected


def test_target_indeterminate_extended_values_through_a_parent():
    # The inner policy's Target is Indeterminate and its rules give Permit: Indeterminate{P}.
    # Under deny-overrides, beside a Permit, Indeterminate{P} gives Permit (rule 5); an
    # Indeterminate{D} (a Deny rule) would give Indeterminate{DP} (rule 3).
    inner_p = nested(policy("urn:example:inner", "deny-overrides", rule("r", "Permit"),
                            target=error()))
    inner_d = nested(policy("urn:example:inner", "deny-overrides", rule("r", "Deny"),
                            target=error()))
    sibling = rule("s", "Permit")
    assert decision(R, policy("urn:example:p", "deny-overrides", inner_p, sibling)) == "Permit"
    assert decision(R, policy("urn:example:p", "deny-overrides", inner_d, sibling)) == "Indeterminate"


def test_target_indeterminate_status_is_the_targets():
    out = decide(R, only(rule("r", "Permit"), target=missing()))
    assert status(out) == MISSING


def test_match_with_combining_indeterminate_is_extended():
    # Table 3: Match with an Indeterminate combining value is Indeterminate{DP} (first-applicable
    # does not track the extended set), so a parent's deny-overrides treats it as DP.
    inner = nested(policy("urn:example:inner", "first-applicable", rule("r", "Permit", error())))
    p = policy("urn:example:p", "permit-overrides", inner, rule("d", "Deny"))
    assert decision(R, p) == "Indeterminate"  # Indeterminate{DP} beside Deny, under permit-overrides


def test_nested_policies_and_status_ok():
    p = policy("urn:example:p", "first-applicable",
               nested(policy("urn:example:a", "deny-overrides", rule("r", "Deny", false()))),
               nested(policy("urn:example:b", "deny-overrides", rule("r", "Deny"))))
    out = decide(R, p)
    assert result_of(out)["Decision"] == "Deny"
    assert status(out) == OK


@pytest.mark.parametrize("algorithm,expected", [
    ("deny-overrides", "Deny"), ("ordered-deny-overrides", "Deny"),
    ("permit-overrides", "Permit"), ("ordered-permit-overrides", "Permit"),
    ("deny-unless-permit", "Permit"), ("permit-unless-deny", "Deny"),
    ("first-applicable", "Permit"),
])
def test_every_algorithm_through_a_policy(algorithm, expected):
    p = policy("urn:example:p", algorithm, rule("a", "Permit"), rule("b", "Deny"))
    assert decision(R, p) == expected


def test_unknown_combining_algorithm_is_indeterminate():
    p = policy("urn:example:p", "deny-overrides", rule("a", "Permit"))
    p["CombiningAlgId"] = "urn:example:my-algorithm"
    out = decide(R, p)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert status(out) == PROCESSING


def test_extended_indeterminate_is_never_the_final_decision():
    for p in (only(rule("r", "Permit", error())), only(rule("r", "Deny", error())),
              policy("urn:example:p", "deny-overrides", rule("a", "Permit", error()),
                     rule("b", "Deny", error()))):
        assert decision(R, p) == "Indeterminate"


def test_document_order_is_used_for_status_under_deny_overrides():
    p = policy("urn:example:p", "deny-overrides",
               rule("a", "Deny", missing()), rule("b", "Deny", error()))
    assert status(decide(R, p)) == MISSING
    p = policy("urn:example:p", "deny-overrides",
               rule("b", "Deny", error()), rule("a", "Deny", missing()))
    assert status(decide(R, p)) == PROCESSING


def test_indeterminate_status_rule_is_configurable():
    p = policy("urn:example:p", "deny-overrides",
               rule("a", "Permit", missing()), rule("b", "Deny", error()))
    # Indeterminate{P} then Indeterminate{D}: DP, the first child (a P) decides under both rules
    assert status(decide(R, p)) == MISSING
    p = policy("urn:example:p", "permit-overrides",
               rule("a", "Deny", missing()), rule("b", "Permit", error()), rule("c", "Permit"))
    # Permit wins: no status rule involved
    assert decision(R, p) == "Permit"
    p = policy("urn:example:p", "deny-overrides",
               rule("a", "Permit", missing()), rule("b", "Deny", error()),
               nested(policy("urn:example:i", "first-applicable", rule("x", "Permit", error()))))
    assert status(decide(R, p, config=Config(indeterminate_status="determining"))) == PROCESSING
    assert status(decide(R, p, config=Config(indeterminate_status="first"))) == MISSING
