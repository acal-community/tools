"""The evaluator's configuration: every condition the specification leaves to the implementation
or names as configurable, and every open reading this implementation lets its user choose.

``as_json`` is reported with every result, so a response is never separated from the settings
that produced it.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from fractions import Fraction

from ._unicode_blocks import UNICODE_VERSION

# Optional functions (Section 11.2.8, marked O) this implementation evaluates. Any other
# optional function is unsupported (Section 8.17.1).
IMPLEMENTED_OPTIONAL_FUNCTIONS = frozenset({
    "is-empty", "is-not-empty",
    # C.3.14
    "string-minimum", "string-maximum", "integer-minimum", "integer-maximum", "integer-sum",
    "integer-average", "double-minimum", "double-maximum", "double-sum", "double-average",
    "dateTime-minimum", "dateTime-maximum", "date-minimum", "date-maximum",
})

INT64 = (-(2 ** 63), 2 ** 63 - 1)


@dataclass
class Config:
    # Annex C.2.6: None is the unbounded interval (the SHOULD); otherwise (low, high), which
    # SHALL include -2^63 to 2^63-1.
    integer_interval: tuple[int, int] | None = None
    # Annex C.2.6: refuse, before evaluation, a request that holds an integer outside the
    # interval (MAY). Off: such a request is evaluated, and only an evaluation that needs the
    # value is Indeterminate.
    refuse_out_of_interval_requests: bool = False
    # Annex C.2: the implicit timezone, in minutes east of UTC. The text leaves it to the PDP.
    implicit_timezone: int = 0
    # Section 8.4.6: the date and time that apply to the request, as an xs:dateTime lexical
    # form; None takes the clock once per request.
    now: str | None = None
    # Section 8.17.3 and 7.44: whether a missing-attribute status lists the attributes (MAY).
    missing_attribute_detail: bool = True
    # Open reading R3: which child's status an Indeterminate result of the deny-overrides and
    # permit-overrides algorithms carries. "determining": the first child, in document order,
    # whose extended Indeterminate value produces the result; "first": the first Indeterminate
    # child in document order.
    indeterminate_status: str = "determining"
    # Optional functions this implementation evaluates but the user declares unsupported.
    unsupported_functions: frozenset[str] = field(default_factory=frozenset)
    # Open reading R1: what a document that fails validation gives. "refuse": no response,
    # exit 1. "indeterminate": the Indeterminate response of Section 8.17.2.
    invalid_input: str = "refuse"

    def in_interval(self, n: int) -> bool:
        if self.integer_interval is None:
            return True
        low, high = self.integer_interval
        return low <= n <= high

    def as_json(self) -> dict:
        if self.integer_interval is None:
            interval = "unbounded"
        else:
            interval = [str(self.integer_interval[0]), str(self.integer_interval[1])]
        return {
            "integer-interval": interval,
            "refuse-out-of-interval-requests": self.refuse_out_of_interval_requests,
            "implicit-timezone": _tz_text(self.implicit_timezone),
            "now": self.now,
            "missing-attribute-detail": self.missing_attribute_detail,
            "indeterminate-status": self.indeterminate_status,
            "unsupported-functions": sorted(self.unsupported_functions),
            "invalid-input": self.invalid_input,
            "child-order": "document",
            # Reading R26: every Unicode property the evaluator uses comes from this version.
            "unicode-version": unicodedata.unidata_version,
        }


def unicode_version_problem() -> str | None:
    """Why this Python cannot evaluate, or None. Reading R26: normalization, case mapping and
    character categories come from Python's ``unicodedata``, and block names from a table
    generated for one Unicode version; all of them must be the same version (Core 8.1.2)."""
    if unicodedata.unidata_version != UNICODE_VERSION:
        return (f"This Python's Unicode database is version {unicodedata.unidata_version}, but "
                f"acal-pdp's Unicode block table is version {UNICODE_VERSION}; ACAL uses one "
                "Unicode version (Core 8.1.2). Run acal-pdp on a Python whose unicodedata is "
                f"{UNICODE_VERSION}, or regenerate the table (acal-pdp/scripts/"
                "generate_unicode_blocks.py).")
    return None


def _tz_text(minutes: int) -> str:
    if minutes == 0:
        return "Z"
    sign = "+" if minutes > 0 else "-"
    minutes = abs(minutes)
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def parse_timezone(text: str) -> int:
    """``Z``, ``+05:30`` or ``-08:00`` → minutes east of UTC (the xs timezone form)."""
    if text == "Z":
        return 0
    if len(text) == 6 and text[0] in "+-" and text[3] == ":":
        hours, minutes = int(text[1:3]), int(text[4:6])
        if hours <= 14 and minutes < 60 and (hours < 14 or minutes == 0):
            total = hours * 60 + minutes
            return total if text[0] == "+" else -total
    raise ValueError(f"{text!r} is not a time zone (Z, or +hh:mm / -hh:mm up to 14:00)")


SECONDS_PER_DAY = Fraction(86400)
