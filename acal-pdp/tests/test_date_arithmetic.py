"""Annex C.3.7 date and time arithmetic, by the algorithm of XML Schema 1.1 Part 2 Appendix E.3.3
(dateTimePlusDuration): add the months and normalize; pin the day to the month's last day; add
the seconds and carry; keep the time zone. Each expected value below is worked from it."""
from __future__ import annotations

import pytest

from helpers import apply, ev, val


def text(expr: dict) -> str:
    """The result in its canonical form, through string-from-<type> (C.3.9)."""
    out = ev(expr)
    return ev(apply(f"string-from-{out.dt}", {"Value": {
        "DataType": f"urn:oasis:names:tc:acal:1.0:data-type:{out.dt}",
        "Value": _lex(out)}})).v


def _lex(value) -> str:
    from acal_pdp.values import canonical_text
    return value.lex if value.lex is not None else canonical_text(value)


@pytest.mark.parametrize("name,start,start_type,duration,duration_type,expected", [
    # Month ends: the day is pinned to the last day of the resulting month.
    ("dateTime-add-yearMonthDuration", "2024-01-31T10:00:00Z", "dateTime", "P1M", "yearMonthDuration", "2024-02-29T10:00:00Z"),
    ("dateTime-add-yearMonthDuration", "2023-01-31T10:00:00Z", "dateTime", "P1M", "yearMonthDuration", "2023-02-28T10:00:00Z"),
    ("date-add-yearMonthDuration", "2023-01-31", "date", "P1M", "yearMonthDuration", "2023-02-28"),
    ("date-add-yearMonthDuration", "2023-03-31", "date", "P1M", "yearMonthDuration", "2023-04-30"),
    # The leap day plus a year.
    ("date-add-yearMonthDuration", "2024-02-29", "date", "P1Y", "yearMonthDuration", "2025-02-28"),
    ("date-add-yearMonthDuration", "2024-02-29", "date", "P4Y", "yearMonthDuration", "2028-02-29"),
    ("date-add-yearMonthDuration", "2000-02-29", "date", "P100Y", "yearMonthDuration", "2100-02-28"),
    # A negative duration is added as such.
    ("date-add-yearMonthDuration", "2024-03-31", "date", "-P1M", "yearMonthDuration", "2024-02-29"),
    ("dateTime-add-dayTimeDuration", "2026-03-01T00:00:00Z", "dateTime", "-P1D", "dayTimeDuration", "2026-02-28T00:00:00Z"),
    # Carrying seconds into minutes, hours, days, months and the year.
    ("dateTime-add-dayTimeDuration", "2000-12-31T23:59:59.5", "dateTime", "PT0.5S", "dayTimeDuration", "2001-01-01T00:00:00"),
    ("dateTime-add-dayTimeDuration", "2026-01-31T12:00:00Z", "dateTime", "P1DT12H", "dayTimeDuration", "2026-02-02T00:00:00Z"),
    ("dateTime-add-dayTimeDuration", "2024-02-28T00:00:00Z", "dateTime", "P1D", "dayTimeDuration", "2024-02-29T00:00:00Z"),
    # The time zone is kept, and an absent one stays absent.
    ("dateTime-add-dayTimeDuration", "2026-01-01T23:30:00-05:00", "dateTime", "PT1H", "dayTimeDuration", "2026-01-02T00:30:00-05:00"),
    ("dateTime-add-dayTimeDuration", "2026-01-01T00:00:00", "dateTime", "PT1H", "dayTimeDuration", "2026-01-01T01:00:00"),
    # 24:00:00 is the first instant of the next day before anything is added.
    ("dateTime-add-yearMonthDuration", "2026-01-30T24:00:00Z", "dateTime", "P1M", "yearMonthDuration", "2026-02-28T00:00:00Z"),
    ("dateTime-add-yearMonthDuration", "2026-01-31T24:00:00Z", "dateTime", "P1M", "yearMonthDuration", "2026-03-01T00:00:00Z"),
    # Across year zero (XML Schema 1.1 has a year 0, which is 1 BCE).
    ("date-add-yearMonthDuration", "0001-01-01", "date", "-P1Y", "yearMonthDuration", "0000-01-01"),
    ("date-add-yearMonthDuration", "0000-03-01", "date", "-P1Y", "yearMonthDuration", "-0001-03-01"),
    ("dateTime-add-dayTimeDuration", "0001-01-01T00:00:00Z", "dateTime", "-PT1S", "dayTimeDuration", "0000-12-31T23:59:59Z"),
    # Subtraction adds the negated duration ...
    ("dateTime-subtract-yearMonthDuration", "2024-03-31T08:00:00Z", "dateTime", "P1M", "yearMonthDuration", "2024-02-29T08:00:00Z"),
    ("dateTime-subtract-dayTimeDuration", "2026-03-01T00:00:00.25Z", "dateTime", "PT0.5S", "dayTimeDuration", "2026-02-28T23:59:59.75Z"),
    ("date-subtract-yearMonthDuration", "2025-02-28", "date", "P1Y", "yearMonthDuration", "2024-02-28"),
    # ... and a negative one as the add function would its magnitude.
    ("dateTime-subtract-dayTimeDuration", "2026-02-28T00:00:00Z", "dateTime", "-P1D", "dayTimeDuration", "2026-03-01T00:00:00Z"),
    ("date-subtract-yearMonthDuration", "2023-01-31", "date", "-P1M", "yearMonthDuration", "2023-02-28"),
])
def test_arithmetic(name, start, start_type, duration, duration_type, expected):
    assert text(apply(name, val(start, start_type), val(duration, duration_type))) == expected


@pytest.mark.parametrize("name,duration_type,zero", [
    ("dateTime-subtract-dayTimeDuration", "dayTimeDuration", "-PT0S"),
    ("dateTime-subtract-yearMonthDuration", "yearMonthDuration", "P0Y"),
])
def test_subtracting_a_zero_duration_returns_the_first_argument(name, duration_type, zero):
    first = val("2026-12-21T24:00:00Z", "dateTime")
    out = ev(apply(name, first, val(zero, duration_type)))
    assert out.lex == "2026-12-21T24:00:00Z"  # the first argument itself


def test_a_month_then_a_day_differs_from_a_day_then_a_month():
    # The order the algorithm fixes: months are added (and the day pinned) before seconds.
    jan31 = val("2026-01-31T00:00:00Z", "dateTime")
    month_first = apply("dateTime-add-dayTimeDuration",
                        apply("dateTime-add-yearMonthDuration", jan31, val("P1M", "yearMonthDuration")),
                        val("P1D", "dayTimeDuration"))
    day_first = apply("dateTime-add-yearMonthDuration",
                      apply("dateTime-add-dayTimeDuration", jan31, val("P1D", "dayTimeDuration")),
                      val("P1M", "yearMonthDuration"))
    assert text(month_first) == "2026-03-01T00:00:00Z"
    assert text(day_first) == "2026-03-01T00:00:00Z"
    feb = val("2026-01-30T00:00:00Z", "dateTime")
    assert text(apply("dateTime-add-yearMonthDuration", feb, val("P1M", "yearMonthDuration"))) \
        == "2026-02-28T00:00:00Z"


def test_the_result_compares_on_the_time_line():
    later = apply("dateTime-add-dayTimeDuration", val("2026-12-21T10:00:00Z", "dateTime"),
                  val("PT2H", "dayTimeDuration"))
    assert ev(apply("dateTime-equal", later, val("2026-12-21T13:00:00+01:00", "dateTime"))).v is True


def test_a_computed_value_is_written_in_its_canonical_form_in_a_notice():
    from helpers import EMPTY_REQUEST, assign, decide, notice, policy, result_of, rule
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", notices=[notice(
        "urn:example:expiry", assign("urn:example:until", apply(
            "dateTime-add-dayTimeDuration", val("2026-12-21T10:00:00Z", "dateTime"),
            val("P30D", "dayTimeDuration"))))]))
    result = result_of(decide(EMPTY_REQUEST, p))
    assignment = result["Notice"][0]["AttributeAssignment"][0]
    assert assignment["Value"] == ["2027-01-20T10:00:00Z"]
