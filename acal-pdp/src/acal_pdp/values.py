"""ACAL values and bags (Annex C.2, Section 8.4.2), and how a literal gets its data type
(Section 7.15).

A ``Value`` holds the data type (by its ACAL name, ``integer``), the value in the data type's
value space, and the lexical form it was read from where there was one. A ``Bag`` holds values
of one data type, unordered, duplicates allowed (Section 8.4.2).

The twelve data types defined by reference to XML Schema (Annex C.2.6) are read with the XML
Schema 1.1 lexical mappings. Date and time values are kept as their components and compared
on the time line, with the PDP's implicit timezone for a value that has none (Annex C.2).
"""
from __future__ import annotations

import base64
import binascii
import math
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Any

from .errors import Indeterminate, processing_error, syntax_error
from .ids import DATA_TYPE, DATA_TYPES, type_name, type_uri


class JsonNumber(str):
    """The text of a JSON number, kept so that its exact value is known (JACAL 5.2.2.1)."""


@dataclass(frozen=True)
class Value:
    dt: str
    v: Any
    lex: str | None = None

    def __repr__(self) -> str:
        return f"{self.dt}:{self.lex if self.lex is not None else self.v!r}"


@dataclass(frozen=True)
class Bag:
    dt: str | None  # None: a bag whose data type no context fixes (only ever empty)
    items: tuple[Value, ...] = ()

    def __repr__(self) -> str:
        return f"bag<{self.dt}>{list(self.items)!r}"


# --- Date and time (XML Schema 1.1 Part 2, 3.3.7 to 3.3.9) ------------------------------------

_YEAR = r"(?P<y>-?(?:[1-9][0-9]{3,}|0[0-9]{3}))"
_MD = r"(?P<m>0[1-9]|1[0-2])-(?P<d>0[1-9]|[12][0-9]|3[01])"
_HMS = r"(?P<h>[01][0-9]|2[0-3]):(?P<mi>[0-5][0-9]):(?P<s>[0-5][0-9](?:\.[0-9]+)?)|(?P<end>24:00:00(?:\.0+)?)"
_TZ = r"(?P<tz>Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))?"
_DATETIME = re.compile(rf"{_YEAR}-{_MD}T(?:{_HMS}){_TZ}")
_DATE = re.compile(rf"{_YEAR}-{_MD}{_TZ}")
_TIME = re.compile(rf"(?:{_HMS}){_TZ}")


def _leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _days_in_month(year: int, month: int) -> int:
    if month == 2:
        return 29 if _leap(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31


def days_from_civil(year: int, month: int, day: int) -> int:
    """Days from 1970-01-01 in the proleptic Gregorian calendar, astronomical year numbering
    (year 0 is 1 BCE, as in XML Schema 1.1). Exact for every integer year."""
    year -= month <= 2
    era = year // 400
    yoe = year - era * 400
    doy = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


@dataclass(frozen=True)
class Temporal:
    kind: str  # "dateTime", "date" or "time"
    year: int
    month: int
    day: int
    hour: int
    minute: int
    second: Fraction
    tz: int | None  # minutes east of UTC, None when the value has no time zone

    def instant(self, implicit_tz: int) -> Fraction:
        """The value's position on the time line, in seconds (the starting instant of a date;
        a time on the reference date 1972-12-31, as XPath and XQuery Functions compare times)."""
        tz = implicit_tz if self.tz is None else self.tz
        if self.kind == "time":
            days = days_from_civil(1972, 12, 31)
        else:
            days = days_from_civil(self.year, self.month, self.day)
        return (Fraction(days * 86400 + self.hour * 3600 + self.minute * 60)
                + self.second - tz * 60)


def _tz_minutes(text: str | None) -> int | None:
    if not text:
        return None
    if text == "Z":
        return 0
    minutes = int(text[1:3]) * 60 + int(text[4:6])
    return minutes if text[0] == "+" else -minutes


def _temporal(kind: str, text: str) -> Temporal | None:
    pattern = {"dateTime": _DATETIME, "date": _DATE, "time": _TIME}[kind]
    m = pattern.fullmatch(text)
    if m is None:
        return None
    year = month = day = 0
    if kind != "time":
        year, month, day = int(m["y"]), int(m["m"]), int(m["d"])
        if day > _days_in_month(year, month):
            return None
    if kind == "date":
        hour = minute = 0
        second = Fraction(0)
    elif m["end"]:
        # 24:00:00 is the first instant of the next day (XML Schema 1.1 3.3.7); for a time,
        # it is the same value as 00:00:00 (3.3.8).
        hour, minute, second = (24 if kind == "dateTime" else 0), 0, Fraction(0)
    else:
        hour, minute, second = int(m["h"]), int(m["mi"]), Fraction(Decimal(m["s"]))
    return Temporal(kind, year, month, day, hour, minute, second, _tz_minutes(m["tz"]))


# --- Durations (XML Schema 1.1 Part 2, 3.4.26 and 3.4.27) --------------------------------------

_DAYTIME = re.compile(
    r"(?P<neg>-)?P(?=[0-9T])(?:(?P<d>[0-9]+)D)?"
    r"(?:T(?=[0-9])(?:(?P<h>[0-9]+)H)?(?:(?P<mi>[0-9]+)M)?(?:(?P<s>[0-9]+(?:\.[0-9]+)?)S)?)?"
)
_YEARMONTH = re.compile(r"(?P<neg>-)?P(?=[0-9])(?:(?P<y>[0-9]+)Y)?(?:(?P<m>[0-9]+)M)?")


def _day_time_seconds(text: str) -> Fraction | None:
    m = _DAYTIME.fullmatch(text)
    if m is None or text.endswith("T"):
        return None
    total = (Fraction(int(m["d"] or 0) * 86400 + int(m["h"] or 0) * 3600
                      + int(m["mi"] or 0) * 60) + Fraction(Decimal(m["s"] or "0")))
    return -total if m["neg"] else total


def _year_month_months(text: str) -> int | None:
    m = _YEARMONTH.fullmatch(text)
    if m is None:
        return None
    total = int(m["y"] or 0) * 12 + int(m["m"] or 0)
    return -total if m["neg"] else total


# --- Other lexical mappings ---------------------------------------------------------------------

_INTEGER = re.compile(r"[-+]?[0-9]+")
_DOUBLE = re.compile(r"(\+|-)?([0-9]+(\.[0-9]*)?|\.[0-9]+)([Ee](\+|-)?[0-9]+)?|(\+|-)?INF|NaN")
_HEX = re.compile(r"([0-9a-fA-F]{2})*")
# XML Schema 1.1 3.3.16: Base64 groups, with a single space allowed between characters.
_B64_CHAR = r"[A-Za-z0-9+/]"
_BASE64 = re.compile(
    rf"(({_B64_CHAR} ?){{4}})*"
    rf"((({_B64_CHAR} ?){{3}}{_B64_CHAR})"
    rf"|(({_B64_CHAR} ?){{2}}[AEIMQUYcgkosw048] ?=)"
    rf"|({_B64_CHAR} ?[AQgw] ?= ?=))?"
)


def _double(text: str) -> float | None:
    if not _DOUBLE.fullmatch(text):
        return None
    if text.endswith("INF"):
        return -math.inf if text.startswith("-") else math.inf
    if text == "NaN":
        return math.nan
    # Python's conversion is the correctly rounded (ties-to-even) binary64 value of the
    # decimal text: the lexical mapping of xs:double (Annex C.2.6, Section 8.6).
    return float(text)


def _rfc822(text: str) -> tuple[str, str] | None:
    local, at, domain = text.rpartition("@")
    if not at or not local or not domain:
        return None
    return local, domain


def parse_lexical(dt: str, text: str) -> Value:
    """A value of data type *dt* from its lexical form, or Indeterminate syntax-error
    (Annex D.8: "a syntax error ... in an attribute value, such as a letter in a numeric
    field")."""
    v: Any = None
    if dt in ("string", "anyURI", "x500Name", "ipAddress", "dnsName"):
        v = text
    elif dt == "boolean":
        v = {"true": True, "1": True, "false": False, "0": False}.get(text)
    elif dt == "integer":
        v = int(text) if _INTEGER.fullmatch(text) else None
    elif dt == "double":
        v = _double(text)
    elif dt in ("dateTime", "date", "time"):
        v = _temporal(dt, text)
    elif dt == "dayTimeDuration":
        v = _day_time_seconds(text)
    elif dt == "yearMonthDuration":
        v = _year_month_months(text)
    elif dt == "hexBinary":
        v = bytes.fromhex(text) if _HEX.fullmatch(text) else None
    elif dt == "base64Binary":
        if _BASE64.fullmatch(text):
            try:
                v = base64.b64decode(text.replace(" ", ""), validate=True)
            except (binascii.Error, ValueError):
                v = None
    elif dt == "rfc822Name":
        v = _rfc822(text)
    if v is None:
        raise syntax_error(f"{text!r} is not in the lexical space of {type_uri(dt)}.")
    return Value(dt, v, text)


# --- A literal's data type (Section 7.15) -------------------------------------------------------

Expected = None | str | frozenset  # no expected type, one type, or a set of allowed types


def _single(expected: Expected) -> str | None:
    return expected if isinstance(expected, str) else None


def is_entity_object(raw: Any) -> bool:
    return isinstance(raw, dict) and ("Attribute" in raw or "Content" in raw) and "Value" not in raw


def literal(raw: Any, expected: Expected) -> Value:
    """The value a document's ``Value`` denotes, its data type found by the rules of Section 7.15:
    an explicit ``DataType``; a native literal's fixed data type; the expected data type when
    it is a single one; otherwise ``string``."""
    if isinstance(raw, dict):
        declared = raw.get("DataType")
        if is_entity_object(raw):
            if declared is not None and type_name(declared) != "entity":
                raise processing_error(f"A structured value of data type {declared} is not supported.")
            return Value("entity", {k: v for k, v in raw.items() if k != "DataType"})
        if not isinstance(declared, str):
            raise syntax_error("A typed value has no DataType.")
        dt = type_name(declared)
        if dt is None or dt == "entity":
            raise processing_error(f"The data type {declared} is not supported by this evaluator.")
        inner = raw.get("Value")
        return _from_native(inner, dt)
    if isinstance(raw, bool):
        return Value("boolean", raw, "true" if raw else "false")
    if isinstance(raw, int):
        # JACAL 5.2.2.1 items 2 and 3: an integer literal unless its inherited type is double.
        if _single(expected) == "double":
            return _to_double_value(Fraction(raw), str(int(raw)))
        return Value("integer", int(raw), str(int(raw)))
    if isinstance(raw, JsonNumber):
        exact = Decimal(raw)
        if _single(expected) == "double" or exact != exact.to_integral_value():
            return Value("double", float(raw), str(raw))
        return Value("integer", int(exact), str(raw))
    if isinstance(raw, float):
        return Value("double", raw, None)
    if isinstance(raw, str):
        dt = _single(expected) or "string"
        return parse_lexical(dt, str(raw))
    raise syntax_error(f"{raw!r} is not an ACAL value.")


def _from_native(inner: Any, dt: str) -> Value:
    """The ``Value`` of a typed object ``{"DataType": ..., "Value": ...}``."""
    if isinstance(inner, bool):
        if dt == "boolean":
            return Value("boolean", inner, "true" if inner else "false")
    elif isinstance(inner, JsonNumber):  # before str: it is one
        if dt == "double":
            return Value("double", float(inner), str(inner))
        if dt == "integer":
            exact = Decimal(inner)
            if exact == exact.to_integral_value():
                return Value("integer", int(exact), str(inner))
    elif isinstance(inner, str):
        return parse_lexical(dt, str(inner))
    elif isinstance(inner, float):
        if dt == "double":
            return Value("double", inner, None)
    elif isinstance(inner, int):
        if dt == "double":
            return _to_double_value(Fraction(int(inner)), str(int(inner)))
        if dt == "integer":
            return Value("integer", int(inner), str(int(inner)))
    raise syntax_error(f"{inner!r} is not a lexical form of {type_uri(dt)}.")


def _to_double_value(exact: Fraction, lex: str) -> Value:
    try:
        return Value("double", float(exact), lex)
    except OverflowError:
        return Value("double", math.inf if exact > 0 else -math.inf, lex)


# --- Equality and order (Annex C.3.1, C.3.6, C.3.8, Section 8.6) --------------------------------

def nfc(text: str) -> str:
    """Section 8.1.1: a normalization-sensitive operation behaves as if its strings were NFC."""
    return unicodedata.normalize("NFC", text)


def equal(a: Value, b: Value, implicit_tz: int) -> bool:
    """``type-equal`` of Annex C.3.1 for two values of one data type."""
    dt = a.dt
    if dt in ("string", "anyURI"):
        return nfc(a.v) == nfc(b.v)
    if dt in ("boolean", "integer", "dayTimeDuration", "yearMonthDuration", "hexBinary",
              "base64Binary"):
        return a.v == b.v
    if dt == "double":
        return a.v == b.v  # binary64 comparison: NaN unequal to everything, -0 equal to 0
    if dt in ("dateTime", "date", "time"):
        return a.v.instant(implicit_tz) == b.v.instant(implicit_tz)
    if dt == "rfc822Name":
        return a.v[0] == b.v[0] and a.v[1].lower() == b.v[1].lower()
    raise processing_error(f"{type_uri(dt)} has no equality function.")


def compare(a: Value, b: Value, implicit_tz: int) -> int:
    """-1, 0 or 1 for the order of two values of an ordered data type. Not for double, whose
    NaN is unordered: the double comparisons use binary64 operators directly."""
    dt = a.dt
    if dt == "string":
        x, y = nfc(a.v), nfc(b.v)
    elif dt in ("integer",):
        x, y = a.v, b.v
    elif dt in ("dateTime", "date", "time"):
        x, y = a.v.instant(implicit_tz), b.v.instant(implicit_tz)
    else:
        raise processing_error(f"{type_uri(dt)} has no order.")
    return (x > y) - (x < y)


# --- Writing a value into a response (JACAL 5.2.2) ----------------------------------------------

_SAFE_INTEGER = 2 ** 53 - 1


def to_json(value: Value) -> Any:
    """The JACAL form of a value whose data type the containing attribute states."""
    if value.dt == "boolean":
        return value.v
    if value.dt == "integer":
        if abs(value.v) <= _SAFE_INTEGER:
            return value.v
        # JACAL 5.2.2.1 item 2: the typed string form for an integer beyond 2^53-1.
        return {"DataType": type_uri("integer"), "Value": str(value.v)}
    if value.dt == "double":
        if math.isfinite(value.v):
            return value.v
        text = "NaN" if math.isnan(value.v) else ("INF" if value.v > 0 else "-INF")
        return {"DataType": type_uri("double"), "Value": text}
    if value.dt == "entity":
        return dict(value.v)
    if value.lex is not None:
        return value.lex
    return str(value.v)


__all__ = [
    "Bag", "DATA_TYPE", "DATA_TYPES", "Expected", "Indeterminate", "JsonNumber", "Temporal",
    "Value", "compare", "equal", "is_entity_object", "literal", "nfc", "parse_lexical",
    "to_json", "type_uri",
]
