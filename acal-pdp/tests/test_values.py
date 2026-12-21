"""How a literal gets its data type and value (Section 7.15, Annex C.2, JACAL 5.2.2.1)."""
from __future__ import annotations

import json
import math

import pytest

from acal_pdp.errors import Indeterminate
from acal_pdp.values import JsonNumber, literal, parse_lexical
from helpers import DT, SYNTAX


def jacal(text: str):
    return json.loads(text, parse_float=JsonNumber)


@pytest.mark.parametrize("raw,expected,dt,v", [
    (True, None, "boolean", True),
    (7, None, "integer", 7),
    (7, "double", "double", 7.0),           # inherited type double (JACAL 5.2.2.1 item 3)
    (jacal("2.5"), None, "double", 2.5),
    (jacal("2.0"), None, "integer", 2),     # zero fractional part: a JSON integer (item 2)
    (jacal("1e3"), None, "integer", 1000),
    (jacal("2.0"), "double", "double", 2.0),
    ("abc", None, "string", "abc"),
    ("abc", frozenset({"entity", "anyURI"}), "string", "abc"),  # a set: the default, string
    ("12", "integer", "integer", 12),        # an untyped string takes the expected type
    ({"DataType": DT + "integer", "Value": "123456789012345678901234567890"}, None,
     "integer", 123456789012345678901234567890),
    ({"DataType": DT + "double", "Value": "-INF"}, None, "double", -math.inf),
    ({"DataType": DT + "double", "Value": 1}, None, "double", 1.0),
])
def test_literal_types(raw, expected, dt, v):
    value = literal(raw, expected)
    assert value.dt == dt
    assert value.v == v


def test_a_json_number_keeps_its_exact_value():
    assert literal(jacal("9007199254740993"), None).v == 9007199254740993
    assert literal(jacal("9007199254740993.0"), None).v == 9007199254740993


@pytest.mark.parametrize("dt,text", [
    ("boolean", "yes"), ("integer", "1e3"), ("double", "inf"), ("date", "2026-13-01"),
    ("date", "2025-02-29"), ("time", "24:00:01"), ("dateTime", "2026-12-20T10:00"),
    ("dayTimeDuration", "P1Y"), ("dayTimeDuration", "PT"), ("yearMonthDuration", "P1D"),
    ("hexBinary", "abc"), ("base64Binary", "A==="), ("rfc822Name", "no-at-sign"),
])
def test_lexical_errors(dt, text):
    with pytest.raises(Indeterminate) as exc:
        parse_lexical(dt, text)
    assert exc.value.status.code == SYNTAX


@pytest.mark.parametrize("dt,text", [
    ("date", "2024-02-29"), ("date", "0000-01-01"), ("date", "-0001-12-31Z"),
    ("dateTime", "12026-01-01T00:00:00.123456789+14:00"), ("time", "24:00:00"),
    ("double", "+INF"), ("double", ".5e-3"), ("dayTimeDuration", "-P1DT2H3M4.5S"),
    ("boolean", "0"), ("base64Binary", "YW Jj"),
])
def test_lexical_forms_accepted(dt, text):
    assert parse_lexical(dt, text).lex == text
