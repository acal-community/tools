"""The lexical spaces of the ACAL data types defined by reference to XML Schema (ACAL Annex C.2.6),
and of the four that Annex C.2.1 to C.2.4 define by their own syntax (x500Name, rfc822Name,
ipAddress, dnsName), whose parsers are in ``names``.

ACAL takes value space, lexical space and lexical mapping from XML Schema "only" (C.2.6): an XML
Schema whiteSpace facet, which a schema processor applies to text before the lexical space is
checked, is not part of the lexical mapping. So `" 42"` is outside the lexical space of
integer in every representation, and the checks below match the whole string, unmodified.

:func:`lexical_problem` answers only for the data types whose lexical space is defined here; any
other data type (an ACAL type with its own syntax, an extension type) is left alone.
"""

from __future__ import annotations

import base64
import binascii
import re

from . import names

ACAL_DT = "urn:oasis:names:tc:acal:1.0:data-type:"

_TZ = r"(Z|[+-]((0[0-9]|1[0-3]):[0-5][0-9]|14:00))"
_YEAR = r"-?([1-9][0-9]{3,}|0[0-9]{3})"
_DATE = re.compile(rf"(?P<y>{_YEAR})-(?P<m>0[1-9]|1[0-2])-(?P<d>0[1-9]|[12][0-9]|3[01]){_TZ}?")
_TIME = re.compile(rf"(([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](\.[0-9]+)?|24:00:00(\.0+)?){_TZ}?")
_DATETIME = re.compile(
    rf"(?P<y>{_YEAR})-(?P<m>0[1-9]|1[0-2])-(?P<d>0[1-9]|[12][0-9]|3[01])"
    rf"T(([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](\.[0-9]+)?|24:00:00(\.0+)?){_TZ}?"
)
_INTEGER = re.compile(r"[-+]?[0-9]+")
_DOUBLE = re.compile(r"(\+|-)?([0-9]+(\.[0-9]*)?|\.[0-9]+)([Ee](\+|-)?[0-9]+)?|(\+|-)?INF|NaN")
_BOOLEAN = re.compile(r"true|false|1|0")
_DAYTIME = re.compile(r"-?P(?=[0-9T])([0-9]+D)?(T(?=[0-9])([0-9]+H)?([0-9]+M)?([0-9]+(\.[0-9]+)?S)?)?")
_YEARMONTH = re.compile(r"-?P(?=[0-9])([0-9]+Y)?([0-9]+M)?")
_HEX = re.compile(r"([0-9a-fA-F]{2})*")
# XML Schema 1.1 Part 2, 3.3.17: Base64 groups, optionally separated by single spaces.
_B64CHAR = r"[A-Za-z0-9+/]"
_BASE64 = re.compile(
    rf"(({_B64CHAR} ?){{4}})*"
    rf"((({_B64CHAR} ?){{3}}{_B64CHAR})"
    rf"|(({_B64CHAR} ?){{2}}[AEIMQUYcgkosw048] ?=)"
    rf"|({_B64CHAR} ?[AQgw] ?= ?=))?"
)


def _valid_day(year: str, month: str, day: str) -> bool:
    y = int(year)
    # XML Schema years have no year 0 in 1.0 but do in 1.1; the leap-year rule is the
    # proleptic Gregorian one either way (1.1, D.3.1).
    leap = (y % 4 == 0 and y % 100 != 0) or y % 400 == 0
    days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][int(month) - 1]
    return int(day) <= days


def _date_like(pattern: re.Pattern, text: str) -> bool:
    match = pattern.fullmatch(text)
    return bool(match) and _valid_day(match["y"], match["m"], match["d"])


_CHECKS = {
    "integer": lambda t: bool(_INTEGER.fullmatch(t)),
    "double": lambda t: bool(_DOUBLE.fullmatch(t)),
    "boolean": lambda t: bool(_BOOLEAN.fullmatch(t)),
    "date": lambda t: _date_like(_DATE, t),
    "dateTime": lambda t: _date_like(_DATETIME, t),
    "time": lambda t: bool(_TIME.fullmatch(t)),
    "dayTimeDuration": lambda t: bool(_DAYTIME.fullmatch(t)) and t not in ("P", "-P"),
    "yearMonthDuration": lambda t: bool(_YEARMONTH.fullmatch(t)) and t not in ("P", "-P"),
    "hexBinary": lambda t: bool(_HEX.fullmatch(t)),
    "base64Binary": lambda t: bool(_BASE64.fullmatch(t)) and _decodes(t),
    # Annex C.2.1 to C.2.4: RFC 4514's string form, an RFC 5321 Mailbox, and the syntax C.2.3
    # and C.2.4 give. The empty string is the empty distinguished name.
    "x500Name": lambda t: names.parse_x500(t) is not None,
    "rfc822Name": lambda t: names.parse_rfc822(t) is not None,
    "ipAddress": lambda t: names.parse_ip_address(t) is not None,
    "dnsName": lambda t: names.parse_dns_name(t) is not None,
}


def _decodes(text: str) -> bool:
    try:
        base64.b64decode(text.replace(" ", ""), validate=True)
    except (binascii.Error, ValueError):
        return False
    return True


def lexical_problem(text: str, data_type: str) -> str | None:
    """Why *text* is not in the lexical space of *data_type* (a full URI), or None.

    None also when the data type's lexical space is not defined here.
    """
    if not data_type.startswith(ACAL_DT):
        return None
    local = data_type[len(ACAL_DT):]
    check = _CHECKS.get(local)
    if check is None or check(text):
        return None
    return f"{text!r} is not in the lexical space of {local}"


def known(data_type: str) -> bool:
    """True when :func:`lexical_problem` checks *data_type*."""
    return data_type.startswith(ACAL_DT) and data_type[len(ACAL_DT):] in _CHECKS


__all__ = ["lexical_problem", "known"]
