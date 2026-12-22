"""Canonical representations (XML Schema 1.1 Part 2), used by the ``string-from-`` functions of
Annex C.3.9 ("converted to a string in the canonical form specified in [XS]") and for any value
this evaluator computes, wherever one is written out (a notice's attribute assignment).

Each mapping follows the canonical mapping XS 1.1 Part 2 gives the data type: booleanCanonicalMap
and noDecimalPtCanonicalMap (Appendix E.4, E.1), dateTimeCanonicalMap, timeCanonicalMap and
dateCanonicalMap (E.3), yearMonthDurationCanonicalMap and dayTimeDurationCanonicalMap (E.2), and
doubleCanonicalMap (3.3.5.2, E.1).
"""
from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction

from .temporal import Temporal, normalize


def decimal_text(x: Fraction) -> str:
    """The exact decimal numeral of a non-negative rational whose denominator has no prime
    factor but 2 and 5 (every value read from a decimal numeral, and their sums): the integer
    part, and a fraction with no trailing zero (unsignedDecimalPtCanonicalMap), or the integer
    alone when there is no fraction."""
    if x.denominator == 1:
        return str(x.numerator)
    whole, rest = divmod(x.numerator, x.denominator)
    digits = []
    while rest:
        rest *= 10
        digit, rest = divmod(rest, x.denominator)
        digits.append(str(digit))
        if len(digits) > 10000:  # a denominator with another prime factor: never reached
            raise ValueError("not a terminating decimal")
    return f"{whole}.{''.join(digits)}"


def boolean(v: bool) -> str:
    return "true" if v else "false"


def integer(v: int) -> str:
    return str(v)  # noDecimalPtCanonicalMap: an optional "-", no leading zero


def double(v: float) -> str:
    """doubleCanonicalMap: INF, -INF, NaN; 0.0E0 and -0.0E0; otherwise the scientific form
    m.fffE±e with one non-zero digit before the point and at least one after it.

    Reading R25: XS 1.1 3.3.5.2 gives its algorithm "as an example of a mapping that does not
    produce unnecessarily long canonical representations", and permits others that IEEE 754-2008
    permits. The digits used here are the shortest that convert back to the same double, as
    that algorithm's are."""
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "INF" if v > 0 else "-INF"
    if v == 0:
        return "-0.0E0" if math.copysign(1, v) < 0 else "0.0E0"
    sign = "-" if v < 0 else ""
    d = Decimal(repr(abs(v))).normalize()  # repr: the shortest digits that round-trip
    digits = "".join(str(x) for x in d.as_tuple().digits)
    exponent = d.as_tuple().exponent + len(digits) - 1
    return f"{sign}{digits[0]}.{digits[1:] or '0'}E{exponent}"


def _year(y: int) -> str:
    # yearCanonicalFragmentMap: four digits (with "-" for a negative year) up to 9999, otherwise
    # noDecimalPtCanonicalMap.
    if abs(y) > 9999:
        return str(y)
    return f"-{abs(y):04d}" if y < 0 else f"{y:04d}"


def _second(s: Fraction) -> str:
    whole = s.numerator // s.denominator
    if s.denominator == 1:
        return f"{whole:02d}"
    return f"{whole:02d}{decimal_text(s - whole)[1:]}"  # "0.5" without its leading 0


def timezone(tz: int | None) -> str:
    """timezoneCanonicalFragmentMap: Z for a zero offset, otherwise ±hh:mm."""
    if tz is None:
        return ""
    if tz == 0:
        return "Z"
    sign = "-" if tz < 0 else "+"
    return f"{sign}{abs(tz) // 60:02d}:{abs(tz) % 60:02d}"


def temporal(t: Temporal) -> str:
    """dateTimeCanonicalMap, dateCanonicalMap or timeCanonicalMap. A dateTime written with
    24:00:00 is the first instant of the next day (XS 1.1 3.3.7), so its canonical form says so."""
    t = normalize(t)
    time = f"{t.hour:02d}:{t.minute:02d}:{_second(t.second)}"
    if t.kind == "time":
        return time + timezone(t.tz)
    date = f"{_year(t.year)}-{t.month:02d}-{t.day:02d}"
    if t.kind == "date":
        return date + timezone(t.tz)
    return f"{date}T{time}{timezone(t.tz)}"


def day_time_duration(seconds: Fraction) -> str:
    """dayTimeDurationCanonicalMap: an optional "-", then P, days, and a T part with hours,
    minutes and seconds, each only when not zero; PT0S for zero.

    Reading R39: the map as printed in the XS 1.1 Recommendation reads the month property and
    calls the year-month fragment map, which a dayTimeDuration does not have; this follows the
    evident intent: the sign of the seconds, and duDayTimeCanonicalFragmentMap of their
    magnitude."""
    sign = "-" if seconds < 0 else ""
    ss = abs(seconds)
    if ss == 0:
        return "PT0S"
    whole = ss.numerator // ss.denominator
    d, rest = divmod(whole, 86400)
    h, rest = divmod(rest, 3600)
    m, _ = divmod(rest, 60)
    s = ss - (d * 86400 + h * 3600 + m * 60)
    day = f"{d}D" if d else ""
    time = (f"{h}H" if h else "") + (f"{m}M" if m else "") + (f"{decimal_text(s)}S" if s else "")
    return f"{sign}P{day}{'T' + time if time else ''}"


def year_month_duration(months: int) -> str:
    """yearMonthDurationCanonicalMap: an optional "-", then P, years and months, each only when
    not zero; P0M for zero."""
    sign = "-" if months < 0 else ""
    y, m = divmod(abs(months), 12)
    if y and m:
        return f"{sign}P{y}Y{m}M"
    if y:
        return f"{sign}P{y}Y"
    return f"{sign}P{m}M"
