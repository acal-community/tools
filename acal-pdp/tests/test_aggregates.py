"""Annex C.3.14 aggregate functions, which Section 11.2.8 makes optional: implemented, and each can
be declared unsupported with --unsupported-function (Section 8.17.1: processing-error)."""
from __future__ import annotations

import math

import pytest

from acal_pdp.config import INT64, Config
from acal_pdp.errors import Indeterminate
from helpers import PROCESSING, apply, ev, val


def bag(type_name: str, *values) -> dict:
    return apply(f"{type_name}-bag", *[val(v, type_name) if isinstance(v, str) and type_name != "string"
                                       else val(v) for v in values])


def result(expr: dict, **kwargs):
    return ev(expr, **kwargs)


def status_of(expr: dict, **kwargs) -> str:
    with pytest.raises(Indeterminate) as exc:
        ev(expr, **kwargs)
    return exc.value.status.code


@pytest.mark.parametrize("name,values,expected", [
    ("string-minimum", ("b", "a", "c"), "a"),
    ("string-maximum", ("b", "a", "c"), "c"),
    ("string-minimum", ("Z", "a"), "Z"),  # codepoint collation
    ("integer-minimum", (3, -1, 2), -1),
    ("integer-maximum", (3, -1, 3), 3),
    ("integer-sum", (1, 2, 3), 6),
    ("integer-sum", (), 0),
])
def test_values(name, values, expected):
    type_name = name.split("-")[0]
    assert result(apply(name, bag(type_name, *values))).v == expected


def test_an_empty_bag_gives_the_default_or_is_indeterminate():
    assert result(apply("integer-minimum", apply("integer-bag"), val(7))).v == 7
    assert result(apply("string-maximum", apply("string-bag"), val("x"))).v == "x"
    assert status_of(apply("integer-maximum", apply("integer-bag"))) == PROCESSING  # reading R37


def test_integer_sum_must_be_in_the_interval_but_the_order_does_not_matter():
    # Annex C.2.6's own example, on an int64 implementation.
    big = 2 ** 62
    numbers = apply("integer-bag", val(big), val(big), val(-big))
    config = Config(integer_interval=INT64)
    assert result(apply("integer-sum", numbers), config=config).v == big
    assert status_of(apply("integer-sum", apply("integer-bag", val(big), val(big))),
                     config=config) == PROCESSING


def test_integer_average_is_the_exact_quotient_rounded_once():
    out = result(apply("integer-average", apply("integer-bag", val(1), val(2))))
    assert (out.dt, out.v) == ("double", 1.5)
    # The sum need not be in the supported interval.
    big = 2 ** 63 - 1
    out = result(apply("integer-average", apply("integer-bag", val(big), val(big))),
                 config=Config(integer_interval=INT64))
    assert out.v == float(big)


def _doubles(*xs: str) -> dict:
    return apply("double-bag", *[val(x, "double") for x in xs])


@pytest.mark.parametrize("name,xs,expected", [
    ("double-minimum", ("1", "NaN", "-5"), "NaN"),
    ("double-minimum", ("0", "-0"), "-0.0"),
    ("double-maximum", ("0", "-0"), "0.0"),
    ("double-maximum", ("-0", "-0"), "-0.0"),
    ("double-minimum", ("2.5", "-INF"), "-inf"),
    ("double-sum", ("0.1", "0.2", "0.3"), repr(float(__import__("fractions").Fraction("0.6")))),
    ("double-sum", ("-0", "-0"), "-0.0"),
    ("double-sum", ("-0", "0"), "0.0"),
    ("double-sum", ("INF", "-INF"), "NaN"),
    ("double-sum", (), "0.0"),
    ("double-average", ("1", "2", "4"), repr(7 / 3)),
    ("double-average", ("-0", "-0"), "-0.0"),
    ("double-average", ("INF", "1"), "inf"),
])
def test_double_aggregates(name, xs, expected):
    got = result(apply(name, _doubles(*xs))).v
    if expected == "NaN":
        assert math.isnan(got)
    else:
        assert repr(got) == expected


def test_double_sum_of_three_is_the_exact_sum_rounded_once():
    # 0.1 + 0.2 + 0.3 rounded once is 0.6; added pairwise it is 0.6000000000000001.
    assert result(apply("double-sum", _doubles("0.1", "0.2", "0.3"))).v == 0.6


def test_date_time_extremes_prefer_a_value_with_a_time_zone():
    dates = apply("dateTime-bag", val("2026-12-21T10:00:00", "dateTime"),
                  val("2026-12-21T10:00:00Z", "dateTime"), val("2026-12-22T00:00:00Z", "dateTime"))
    least = result(apply("dateTime-minimum", dates))
    assert least.lex == "2026-12-21T10:00:00Z"
    assert result(apply("dateTime-maximum", dates)).lex == "2026-12-22T00:00:00Z"
    alone = apply("date-bag", val("2026-12-21", "date"), val("2026-12-25", "date"))
    assert result(apply("date-minimum", alone)).lex == "2026-12-21"  # returned as it is


def test_each_can_be_declared_unsupported():
    config = Config(unsupported_functions=frozenset({"integer-sum"}))
    from helpers import EMPTY_REQUEST, decide, fn, policy, result_of, rule
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "integer-equal", apply("integer-sum", apply("integer-bag", val(1))), val(1))))
    out = decide(EMPTY_REQUEST, p, config=config)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert out.findings.unsupported == [fn("integer-sum")]
    assert result_of(decide(EMPTY_REQUEST, p))["Decision"] == "Permit"
