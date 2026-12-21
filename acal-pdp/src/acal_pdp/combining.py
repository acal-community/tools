"""The combining algorithms of Annex E, with the extended Indeterminate values of Section 8.10.

Each algorithm takes the children of a policy as thunks, evaluated in document order (every
algorithm allows that order, and the ordered ones require it), and stops where its pseudo-code
returns. Notices are passed up from the children whose result is the combined result
(Section 8.16).

Which child's status an Indeterminate result carries is not stated for deny-overrides and
permit-overrides; ``Config.indeterminate_status`` names the rule used (open reading R3).
first-applicable carries the status of the child that stopped it (Annex E.8).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .errors import Status
from .ids import (
    DENY_OVERRIDES, DENY_UNLESS_PERMIT, FIRST_APPLICABLE, ORDERED_DENY_OVERRIDES,
    ORDERED_PERMIT_OVERRIDES, PERMIT_OVERRIDES, PERMIT_UNLESS_DENY,
)

PERMIT, DENY, NOT_APPLICABLE, INDETERMINATE = "Permit", "Deny", "NotApplicable", "Indeterminate"
D, P, DP = "D", "P", "DP"


@dataclass
class Result:
    """The value of a rule, policy or combining algorithm. ``ext`` is the extended Indeterminate
    set (Section 8.10) of an Indeterminate: D, P, DP, or None for a plain Indeterminate (the
    output of an algorithm that does not track the extended set, E.1)."""

    decision: str
    ext: str | None = None
    status: Status | None = None
    notices: list[dict] = field(default_factory=list)

    def label(self) -> str:
        if self.decision == INDETERMINATE and self.ext:
            return f"Indeterminate{{{self.ext}}}"
        return self.decision


def indeterminate(ext: str | None, status: Status) -> Result:
    return Result(INDETERMINATE, ext, status)


Child = Callable[[], Result]


def _extended(result: Result) -> str | None:
    """E.1: a plain Indeterminate counts as Indeterminate{DP} to an algorithm that tracks the
    extended set."""
    if result.decision != INDETERMINATE:
        return None
    return result.ext or DP


def _status(results: list[Result], wanted: tuple[str, ...], rule: str) -> Status | None:
    """The status an Indeterminate combined result carries (reading R3)."""
    indeterminates = [r for r in results if r.decision == INDETERMINATE]
    if rule == "first":
        chosen = indeterminates
    else:  # "determining": the first child whose extended value produces the result
        chosen = [r for r in indeterminates if _extended(r) in wanted]
    return (chosen or indeterminates)[0].status if (chosen or indeterminates) else None


def _notices(results: list[Result], decision: str) -> list[dict]:
    return [n for r in results if r.decision == decision for n in r.notices]


def _overrides(children: list[Child], winner: str, loser: str, rule: str) -> Result:
    """E.2 (winner Deny) and E.4 (winner Permit), as their pseudo-code."""
    w, lose = (D, P) if winner == DENY else (P, D)
    results: list[Result] = []
    for child in children:
        result = child()
        results.append(result)
        if result.decision == winner:
            return Result(winner, notices=list(result.notices))
    exts = [_extended(r) for r in results]
    any_loser = any(r.decision == loser for r in results)
    if DP in exts:
        return indeterminate(DP, _status(results, (DP,), rule))
    if w in exts and (lose in exts or any_loser):
        return indeterminate(DP, _status(results, (w, lose), rule))
    if w in exts:
        return indeterminate(w, _status(results, (w,), rule))
    if any_loser:
        return Result(loser, notices=_notices(results, loser))
    if lose in exts:
        return indeterminate(lose, _status(results, (lose,), rule))
    return Result(NOT_APPLICABLE)


def _unless(children: list[Child], winner: str, otherwise: str) -> Result:
    """E.6 (deny-unless-permit, winner Permit) and E.7 (permit-unless-deny, winner Deny)."""
    results: list[Result] = []
    for child in children:
        result = child()
        results.append(result)
        if result.decision == winner:
            return Result(winner, notices=list(result.notices))
    return Result(otherwise, notices=_notices(results, otherwise))


def _first_applicable(children: list[Child]) -> Result:
    """E.8: the first child that is not NotApplicable decides; an extended Indeterminate counts as
    Indeterminate, with the status of that child."""
    for child in children:
        result = child()
        if result.decision in (PERMIT, DENY):
            return Result(result.decision, notices=list(result.notices))
        if result.decision == INDETERMINATE:
            return indeterminate(None, result.status)
    return Result(NOT_APPLICABLE)


ALGORITHMS = {
    DENY_OVERRIDES, ORDERED_DENY_OVERRIDES, PERMIT_OVERRIDES, ORDERED_PERMIT_OVERRIDES,
    DENY_UNLESS_PERMIT, PERMIT_UNLESS_DENY, FIRST_APPLICABLE,
}


def combine(algorithm: str, children: list[Child], rule: str) -> Result:
    if algorithm in (DENY_OVERRIDES, ORDERED_DENY_OVERRIDES):
        return _overrides(children, DENY, PERMIT, rule)
    if algorithm in (PERMIT_OVERRIDES, ORDERED_PERMIT_OVERRIDES):
        return _overrides(children, PERMIT, DENY, rule)
    if algorithm == DENY_UNLESS_PERMIT:
        return _unless(children, PERMIT, DENY)
    if algorithm == PERMIT_UNLESS_DENY:
        return _unless(children, DENY, PERMIT)
    if algorithm == FIRST_APPLICABLE:
        return _first_applicable(children)
    raise KeyError(algorithm)
