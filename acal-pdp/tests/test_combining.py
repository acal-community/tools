"""Annex E: the combining algorithms, with the extended Indeterminate of Section 8.10 and E.1.

The algorithms are driven directly with child results, so every row of each algorithm's
description is tested on its own; test_policy.py drives them through policies.
"""
from __future__ import annotations

import itertools

import pytest

from acal_pdp.combining import DENY, INDETERMINATE, NOT_APPLICABLE, PERMIT, Result, combine
from acal_pdp.errors import Status
from helpers import alg

PERMIT_R = Result(PERMIT)
DENY_R = Result(DENY)
NA_R = Result(NOT_APPLICABLE)


def ind(ext: str | None, code: str = "e") -> Result:
    return Result(INDETERMINATE, ext, Status(code))


def run(algorithm: str, *children: Result, rule: str = "determining") -> Result:
    return combine(alg(algorithm), [lambda c=c: c for c in children], rule)


def label(r: Result) -> str:
    return r.label()


# --- E.2 deny-overrides and E.3 ordered-deny-overrides --------------------------------------

DENY_OVERRIDES_CASES = [
    # E.2 rule 1: any Deny
    ((PERMIT_R, DENY_R, ind("DP")), "Deny"),
    # rule 2: any Indeterminate{DP}
    ((PERMIT_R, ind("DP"), ind("D")), "Indeterminate{DP}"),
    # E.1: a plain Indeterminate counts as Indeterminate{DP}
    ((PERMIT_R, ind(None)), "Indeterminate{DP}"),
    # rule 3: Indeterminate{D} with Indeterminate{P} or Permit
    ((ind("D"), ind("P")), "Indeterminate{DP}"),
    ((ind("D"), PERMIT_R), "Indeterminate{DP}"),
    # rule 4: Indeterminate{D} alone
    ((ind("D"), NA_R), "Indeterminate{D}"),
    # rule 5: Permit
    ((NA_R, PERMIT_R, NA_R), "Permit"),
    # rule 6: Indeterminate{P}
    ((ind("P"), NA_R), "Indeterminate{P}"),
    # rule 7: otherwise NotApplicable, and for no children at all
    ((NA_R, NA_R), "NotApplicable"),
    ((), "NotApplicable"),
]


@pytest.mark.parametrize("name", ["deny-overrides", "ordered-deny-overrides"])
@pytest.mark.parametrize("children,expected", DENY_OVERRIDES_CASES)
def test_deny_overrides(name, children, expected):
    assert label(run(name, *children)) == expected


PERMIT_OVERRIDES_CASES = [
    ((DENY_R, PERMIT_R, ind("DP")), "Permit"),
    ((DENY_R, ind("DP"), ind("P")), "Indeterminate{DP}"),
    ((DENY_R, ind(None)), "Indeterminate{DP}"),
    ((ind("P"), ind("D")), "Indeterminate{DP}"),
    ((ind("P"), DENY_R), "Indeterminate{DP}"),
    ((ind("P"), NA_R), "Indeterminate{P}"),
    ((NA_R, DENY_R), "Deny"),
    ((ind("D"), NA_R), "Indeterminate{D}"),
    ((NA_R,), "NotApplicable"),
    ((), "NotApplicable"),
]


@pytest.mark.parametrize("name", ["permit-overrides", "ordered-permit-overrides"])
@pytest.mark.parametrize("children,expected", PERMIT_OVERRIDES_CASES)
def test_permit_overrides(name, children, expected):
    assert label(run(name, *children)) == expected


def _pseudo_code(children: list[Result], winner: str) -> str:
    """The pseudo-code of E.2 (winner Deny) and E.4 (winner Permit), transcribed literally."""
    loser = PERMIT if winner == DENY else DENY
    w, lose = ("D", "P") if winner == DENY else ("P", "D")
    err = {"D": False, "P": False, "DP": False}
    any_loser = False
    for child in children:
        decision = child.decision
        if decision == INDETERMINATE:
            ext = child.ext or "DP"
            err[ext] = True
            continue
        if decision == winner:
            return winner
        if decision == loser:
            any_loser = True
    if err["DP"]:
        return "Indeterminate{DP}"
    if err[w] and (err[lose] or any_loser):
        return "Indeterminate{DP}"
    if err[w]:
        return f"Indeterminate{{{w}}}"
    if any_loser:
        return loser
    if err[lose]:
        return f"Indeterminate{{{lose}}}"
    return NOT_APPLICABLE


ALL = [PERMIT_R, DENY_R, NA_R, ind("D"), ind("P"), ind("DP"), ind(None)]


@pytest.mark.parametrize("winner,name", [(DENY, "deny-overrides"), (PERMIT, "permit-overrides")])
def test_overrides_agree_with_the_pseudo_code_for_every_pair_and_triple(winner, name):
    for n in (1, 2, 3):
        for children in itertools.product(ALL, repeat=n):
            assert label(run(name, *children)) == _pseudo_code(list(children), winner), children


def test_deny_overrides_stops_at_the_first_deny():
    evaluated: list[int] = []

    def child(i: int, r: Result):
        def thunk():
            evaluated.append(i)
            return r
        return thunk

    combine(alg("deny-overrides"), [child(0, NA_R), child(1, DENY_R), child(2, PERMIT_R)],
            "determining")
    assert evaluated == [0, 1]


# --- E.6 deny-unless-permit and E.7 permit-unless-deny ---------------------------------------

@pytest.mark.parametrize("children,expected", [
    ((DENY_R, PERMIT_R), "Permit"),
    ((DENY_R, ind("P")), "Deny"),
    ((ind("DP"), NA_R), "Deny"),
    ((), "Deny"),
])
def test_deny_unless_permit(children, expected):
    assert label(run("deny-unless-permit", *children)) == expected


@pytest.mark.parametrize("children,expected", [
    ((PERMIT_R, DENY_R), "Deny"),
    ((PERMIT_R, ind("D")), "Permit"),  # E.7 note: an Indeterminate does not prevent Permit
    ((ind("DP"), NA_R), "Permit"),
    ((), "Permit"),
])
def test_permit_unless_deny(children, expected):
    assert label(run("permit-unless-deny", *children)) == expected


# --- E.8 first-applicable ----------------------------------------------------------------------

@pytest.mark.parametrize("children,expected", [
    ((NA_R, PERMIT_R, DENY_R), "Permit"),
    ((NA_R, DENY_R, PERMIT_R), "Deny"),
    ((NA_R, NA_R), "NotApplicable"),
    ((), "NotApplicable"),
    # An extended Indeterminate counts as (plain) Indeterminate, and evaluation stops.
    ((NA_R, ind("D"), PERMIT_R), "Indeterminate"),
])
def test_first_applicable(children, expected):
    assert label(run("first-applicable", *children)) == expected


def test_first_applicable_carries_the_status_of_the_child_that_stopped_it():
    r = run("first-applicable", NA_R, ind("P", "first-error"), ind("D", "second"))
    assert r.status.code == "first-error"


# --- Which status an Indeterminate result carries (reading R3) ---------------------------------

def test_determining_status_is_the_first_child_that_produces_the_result():
    # Indeterminate{D} is the result: its child, not the earlier Indeterminate{P}, decides it.
    r = run("deny-overrides", ind("P", "from-P"), ind("D", "from-D"), NA_R)
    assert r.label() == "Indeterminate{DP}"  # D with P: DP, carried by the first D or P child
    assert r.status.code == "from-P"
    r = run("deny-overrides", ind("D", "from-D1"), NA_R, ind("D", "from-D2"))
    assert r.status.code == "from-D1"
    r = run("deny-overrides", ind("D", "from-D"), ind("DP", "from-DP"))
    assert r.status.code == "from-DP"


def test_first_status_rule_takes_the_first_indeterminate_child():
    r = run("deny-overrides", ind("D", "from-D"), ind("DP", "from-DP"), rule="first")
    assert r.status.code == "from-D"


# --- Notices through combining (Section 8.16) -------------------------------------------------

def test_notices_come_only_from_children_whose_result_is_the_combined_result():
    p1 = Result(PERMIT, notices=[{"Id": "n1"}])
    p2 = Result(PERMIT, notices=[{"Id": "n2"}])
    d = Result(DENY, notices=[{"Id": "nd"}])
    assert run("permit-overrides", p1, d).notices == [{"Id": "n1"}]
    assert run("deny-unless-permit", d, d).notices == [{"Id": "nd"}, {"Id": "nd"}]
    assert run("deny-overrides", p1, NA_R, p2).notices == [{"Id": "n1"}, {"Id": "n2"}]
    # E.2 rule 5: Permit and Indeterminate{P} combine to Permit, with the Permit children's notices
    assert run("deny-overrides", p1, ind("P"), p2).notices == [{"Id": "n1"}, {"Id": "n2"}]
    # rule 3: Indeterminate{D} with Permit is Indeterminate{DP}, which passes no notice up
    assert run("deny-overrides", p1, ind("D"), p2).notices == []
