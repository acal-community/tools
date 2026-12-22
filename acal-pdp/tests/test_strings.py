"""Annex C.3.9 string functions: concatenation, the conversions to and from string (XML Schema 1.1
canonical forms and lexical mappings), starts-with, ends-with, contains and substring."""
from __future__ import annotations

import pytest

from acal_pdp.config import INT64, Config
from acal_pdp.errors import Indeterminate
from helpers import PROCESSING, SYNTAX, apply, ev, val


def result(expr: dict, **kwargs):
    return ev(expr, **kwargs).v


def status_of(expr: dict, **kwargs) -> str:
    with pytest.raises(Indeterminate) as exc:
        ev(expr, **kwargs)
    return exc.value.status.code


def test_concatenate_joins_in_order():
    assert result(apply("string-concatenate", val("ab"), val("c"), val(""), val("d"))) == "abcd"


# --- string-from-*: the canonical form of XS 1.1 Part 2 -----------------------------------------

@pytest.mark.parametrize("data_type,lexical,canonical", [
    ("boolean", "1", "true"),
    ("boolean", "false", "false"),
    ("integer", "+007", "7"),
    ("integer", "-0", "0"),
    ("double", "150", "1.5E2"),
    ("double", "0.1", "1.0E-1"),
    ("double", "-0", "-0.0E0"),
    ("double", "0", "0.0E0"),
    ("double", "1e300", "1.0E300"),
    ("double", "123456.789", "1.23456789E5"),
    ("double", "INF", "INF"),
    ("double", "-INF", "-INF"),
    ("double", "NaN", "NaN"),
    ("time", "24:00:00", "00:00:00"),
    ("time", "13:20:00.500-05:00", "13:20:00.5-05:00"),
    ("time", "13:20:00+00:00", "13:20:00Z"),
    ("date", "2026-12-21+00:00", "2026-12-21Z"),
    ("date", "-0044-03-15", "-0044-03-15"),
    ("date", "12026-01-01", "12026-01-01"),
    ("dateTime", "2026-12-21T24:00:00Z", "2026-12-22T00:00:00Z"),  # the next day's first instant
    ("dateTime", "2026-12-21T09:05:07.250+05:30", "2026-12-21T09:05:07.25+05:30"),
    ("dayTimeDuration", "PT36H", "P1DT12H"),
    ("dayTimeDuration", "PT90M", "PT1H30M"),
    ("dayTimeDuration", "P0D", "PT0S"),
    ("dayTimeDuration", "-PT1.50S", "-PT1.5S"),
    ("dayTimeDuration", "P1DT0H0M0.0S", "P1D"),
    ("yearMonthDuration", "P14M", "P1Y2M"),
    ("yearMonthDuration", "P0Y", "P0M"),
    ("yearMonthDuration", "-P12M", "-P1Y"),
    ("anyURI", "http://example.com/a%20b", "http://example.com/a%20b"),
    # The four name types keep the string they were written as (C.2.1 to C.2.4, C.3.9).
    ("x500Name", "cn=John Smith,O=Medico Corp", "cn=John Smith,O=Medico Corp"),
    ("rfc822Name", "Anne@EXAMPLE.com", "Anne@EXAMPLE.com"),
    ("ipAddress", "[::1]:8080", "[::1]:8080"),
    ("dnsName", "*.Example.COM:80-", "*.Example.COM:80-"),
])
def test_string_from(data_type, lexical, canonical):
    assert result(apply(f"string-from-{data_type}", val(lexical, data_type))) == canonical


# --- *-from-string: the lexical mapping, as for a literal ---------------------------------------

@pytest.mark.parametrize("data_type,text,expected", [
    ("boolean", "1", True),
    ("integer", "-42", -42),
    ("double", "1e3", 1000.0),
    ("anyURI", "urn:example:x", "urn:example:x"),
    ("yearMonthDuration", "P1Y", 12),
    ("rfc822Name", "Anne@example.com", ("Anne", "example.com")),
    ("ipAddress", "10.0.0.1/255.0.0.0", "10.0.0.1/255.0.0.0"),
    ("dnsName", "www.example.com", "www.example.com"),
])
def test_from_string(data_type, text, expected):
    assert result(apply(f"{data_type}-from-string", val(text))) == expected


@pytest.mark.parametrize("data_type,text", [
    ("boolean", "TRUE"),
    ("integer", " 42"),        # no whitespace is trimmed (Annex C.2.6)
    ("integer", "4.0"),
    ("double", "inf"),
    ("time", "24:00:01"),
    ("date", "2025-02-29"),
    ("dateTime", "2026-12-21"),
    ("dayTimeDuration", "P1Y"),
    ("yearMonthDuration", "P1D"),
    ("x500Name", "cn=a, o=b"),  # reading R30: no space after a separator
    ("x500Name", "cn"),
    ("rfc822Name", "no-at-sign"),
    ("rfc822Name", "a@b..c"),
    ("ipAddress", "256.0.0.1"),
    ("ipAddress", "10.0.0.1:70000"),
    ("dnsName", "*"),
    ("dnsName", "a_b.example.com"),
])
def test_text_outside_the_lexical_space_is_a_syntax_error(data_type, text):
    assert status_of(apply(f"{data_type}-from-string", val(text))) == SYNTAX


def test_integer_from_string_outside_the_interval_is_a_processing_error():
    expr = apply("integer-from-string", val(str(2 ** 63)))
    assert result(expr) == 2 ** 63  # the unbounded interval, by default
    assert status_of(expr, config=Config(integer_interval=INT64)) == PROCESSING


def test_round_trip_through_string():
    expr = apply("dateTime-from-string", apply("string-from-dateTime",
                                               val("2026-12-21T24:00:00Z", "dateTime")))
    assert result(apply("dateTime-equal", expr, val("2026-12-22T00:00:00Z", "dateTime"))) is True


# --- starts-with, ends-with, contains: the first argument holds the second ---------------------

@pytest.mark.parametrize("name,a,b,expected", [
    ("string-starts-with", "abc", "ab", True),
    ("string-starts-with", "ab", "abc", False),  # the arguments' order (swapped from XACML)
    ("string-starts-with", "abc", "", True),
    ("string-ends-with", "abc", "bc", True),
    ("string-ends-with", "bc", "abc", False),
    ("string-contains", "abcd", "bc", True),
    ("string-contains", "bc", "abcd", False),
    ("string-starts-with", "Abc", "a", False),  # codepoint comparison, case-sensitive
    # Reading R22: compared as string-equal does, as if both were NFC (Section 8.1.1).
    ("string-starts-with", "caf\u00e9 au lait", "cafe\u0301", True),
    ("string-ends-with", "cafe\u0301", "\u00e9", True),
    ("string-contains", "un caf\u00e9", "fe\u0301", True),
])
def test_string_predicates(name, a, b, expected):
    assert result(apply(name, val(a), val(b))) is expected


@pytest.mark.parametrize("name,expected", [
    ("anyURI-starts-with", True), ("anyURI-ends-with", False), ("anyURI-contains", True)])
def test_anyuri_predicates_take_the_uri_first(name, expected):
    expr = apply(name, val("http://example.com/x", "anyURI"), val("http://"))
    assert result(expr) is expected


# --- substring ----------------------------------------------------------------------------------

@pytest.mark.parametrize("text,begin,end,expected", [
    ("hello", 1, 3, "el"),
    ("hello", 0, -1, "hello"),
    ("hello", 5, -1, ""),      # the second argument may equal the length
    ("hello", 2, 2, ""),
    ("hello", 0, 5, "hello"),
    ("a\U0001F600b", 1, 2, "\U0001F600"),  # positions count characters
])
def test_substring(text, begin, end, expected):
    assert result(apply("string-substring", val(text), val(begin), val(end))) == expected


@pytest.mark.parametrize("begin,end", [(6, -1), (-1, 2), (3, 2), (0, 6), (0, -2)])
def test_substring_out_of_bounds_is_processing_error(begin, end):
    assert status_of(apply("string-substring", val("hello"), val(begin), val(end))) == PROCESSING


def test_anyuri_substring_gives_a_string():
    out = ev(apply("anyURI-substring", val("urn:example:x", "anyURI"), val(4), val(-1)))
    assert (out.dt, out.v) == ("string", "example:x")
