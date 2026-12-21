"""Annex C.3 functions implemented in this increment, and Section 8.6 double arithmetic."""
from __future__ import annotations

import math

import pytest

from acal_pdp.config import INT64, Config
from acal_pdp.errors import Indeterminate
from acal_pdp.values import Bag
from helpers import MISSING, PROCESSING, apply, designator, error, ev, false, missing, true, val


def value(expr: dict, **kwargs):
    result = ev(expr, **kwargs)
    return [v.v for v in result.items] if isinstance(result, Bag) else result.v


def indeterminate(expr: dict, **kwargs) -> str:
    with pytest.raises(Indeterminate) as exc:
        ev(expr, **kwargs)
    return exc.value.status.code


def T(name: str, *args):
    return apply(name, *args)


# --- C.3.1 equality --------------------------------------------------------------------------

@pytest.mark.parametrize("name,a,b,expected", [
    ("string-equal", val("abc"), val("abc"), True),
    ("string-equal", val("abc"), val("ABC"), False),
    # Section 8.1.1: as if both were NFC (U+00E9 against e + U+0301)
    ("string-equal", val("caf\u00e9"), val("cafe\u0301"), True),
    ("string-equal-ignore-case", val("Hello"), val("hELLO"), True),
    ("boolean-equal", val(True), val(True), True),
    ("integer-equal", val(10), val("+10", "integer"), True),
    ("double-equal", val(0.0, "double"), val("-0", "double"), True),
    ("double-equal", val("NaN", "double"), val("NaN", "double"), False),
    ("date-equal", val("2026-12-20Z", "date"), val("2026-12-20+00:00", "date"), True),
    ("date-equal", val("2026-12-20+01:00", "date"), val("2026-12-20Z", "date"), False),
    ("dateTime-equal", val("2026-12-20T12:00:00+02:00", "dateTime"), val("2026-12-20T10:00:00Z", "dateTime"), True),
    ("dateTime-equal", val("2026-12-20T24:00:00Z", "dateTime"), val("2026-12-21T00:00:00Z", "dateTime"), True),
    ("time-equal", val("24:00:00", "time"), val("00:00:00", "time"), True),
    ("time-equal", val("13:20:00-05:00", "time"), val("18:20:00Z", "time"), True),
    ("dayTimeDuration-equal", val("P1D", "dayTimeDuration"), val("PT24H", "dayTimeDuration"), True),
    ("yearMonthDuration-equal", val("P1Y", "yearMonthDuration"), val("P12M", "yearMonthDuration"), True),
    ("anyURI-equal", val("http://a/b", "anyURI"), val("http://a/b", "anyURI"), True),
    ("hexBinary-equal", val("0fA0", "hexBinary"), val("0FA0", "hexBinary"), True),
    ("base64Binary-equal", val("AQID", "base64Binary"), val("AQ ID", "base64Binary"), True),
    ("rfc822Name-equal", val("Anne@Example.COM", "rfc822Name"), val("Anne@example.com", "rfc822Name"), True),
    ("rfc822Name-equal", val("anne@example.com", "rfc822Name"), val("Anne@example.com", "rfc822Name"), False),
])
def test_equality(name, a, b, expected):
    assert value(T(name, a, b)) is expected


def test_untyped_literals_take_the_functions_data_type():
    # Section 7.16: a Value with no DataType takes the parameter's data type.
    assert value(T("date-equal", val("2026-12-20"), val("2026-12-20Z", "date"))) is True
    assert value(T("integer-equal", val("7"), val(7))) is True


def test_implicit_timezone_is_used_for_a_value_without_one():
    a, b = val("2026-12-20T10:00:00", "dateTime"), val("2026-12-20T10:00:00Z", "dateTime")
    assert value(T("dateTime-equal", a, b)) is True
    assert value(T("dateTime-equal", a, b), config=Config(implicit_timezone=60)) is False


def test_lexical_errors_are_syntax_errors():
    from helpers import SYNTAX
    assert indeterminate(T("integer-equal", val("1.5", "integer"), val(1))) == SYNTAX
    assert indeterminate(T("date-equal", val("2026-02-30", "date"), val("2026-02-28", "date"))) == SYNTAX


# --- C.3.2 arithmetic --------------------------------------------------------------------------

@pytest.mark.parametrize("expr,expected", [
    (T("integer-add", val(1), val(2), val(3)), 6),
    (T("integer-subtract", val(1), val(5)), -4),
    (T("integer-multiply", val(4), val(5), val(-1)), -20),
    (T("integer-divide", val(-7), val(2)), -3),   # truncated toward zero
    (T("integer-divide", val(7), val(-2)), -3),
    (T("integer-mod", val(-7), val(2)), -1),      # the sign of the first argument
    (T("integer-mod", val(7), val(-2)), 1),
    (T("integer-abs", val(-9)), 9),
    (T("integer-add", val(2 ** 200), val(1)), 2 ** 200 + 1),  # unbounded by default
])
def test_integer_arithmetic(expr, expected):
    assert value(expr) == expected


@pytest.mark.parametrize("expr", [
    T("integer-divide", val(1), val(0)),
    T("integer-mod", val(1), val(0)),
    T("double-divide", val(1.5), val(0, "double")),
    T("double-divide", val(1.5), val("-0", "double")),
])
def test_division_by_zero_is_processing_error(expr):
    assert indeterminate(expr) == PROCESSING


def test_int64_interval():
    config = Config(integer_interval=INT64)
    low = -(2 ** 63)
    assert indeterminate(T("integer-abs", val(str(low), "integer")), config=config) == PROCESSING
    assert indeterminate(T("integer-divide", val(str(low), "integer"), val(-1)), config=config) == PROCESSING
    assert indeterminate(T("integer-subtract", val(0), val(str(low), "integer")), config=config) == PROCESSING
    # C.3.2: integer-mod of -2^63 and -1 is 0, though integer-divide of them is not in range.
    assert value(T("integer-mod", val(str(low), "integer"), val(-1)), config=config) == 0


@pytest.mark.parametrize("expr,expected", [
    (T("double-add", val(0.1), val(0.2)), 0.1 + 0.2),
    (T("double-subtract", val(1.5), val(0.25)), 1.25),
    (T("double-multiply", val(1.5), val(2, "double")), 3.0),
    (T("double-divide", val(1, "double"), val(3, "double")), 1 / 3),
    (T("double-abs", val(-2.5)), 2.5),
    # Section 8.6: overflow is infinity, infinity times zero is NaN
    (T("double-multiply", val(1e308), val(10, "double")), math.inf),
    (T("round", val(2.5)), 3.0),
    (T("round", val(-2.5)), -2.0),   # a tie toward positive infinity (fn:round)
    (T("floor", val(-2.5)), -3.0),
])
def test_double_arithmetic(expr, expected):
    assert value(expr) == expected


def test_double_nan_and_signed_zero():
    assert math.isnan(value(T("double-multiply", val("INF", "double"), val(0, "double"))))
    assert math.copysign(1, value(T("round", val(-0.4)))) == -1  # negative zero
    # three arguments: the exact sum rounded once (Section 8.6)
    assert value(T("double-add", val(1e16, "double"), val(1.0), val(1.0))) == 1e16 + 2


# --- C.3.3 and C.3.4 ---------------------------------------------------------------------------

def test_conversions():
    assert value(T("string-normalize-space", val("  a b \t\n"))) == "a b"
    assert value(T("string-normalize-to-lower-case", val("ÀB"))) == "àb"
    assert value(T("double-to-integer", val(-3.9))) == -3
    assert indeterminate(T("double-to-integer", val("NaN", "double"))) == PROCESSING
    assert indeterminate(T("double-to-integer", val(1e300)), config=Config(integer_interval=INT64)) == PROCESSING
    assert value(T("integer-to-double", val(2 ** 53 + 1))) == float(2 ** 53)  # ties to even
    assert indeterminate(T("integer-to-double", val(10 ** 400))) == PROCESSING


# --- C.3.5 logical -------------------------------------------------------------------------

@pytest.mark.parametrize("expr,expected", [
    (T("or"), False),
    (T("and"), True),
    (T("or", false(), true()), True),
    (T("or", error(), true()), True),     # true wins over Indeterminate
    (T("and", error(), false()), False),  # false wins over Indeterminate
    (T("not", false()), True),
    (T("n-of", val(0), error()), True),   # N <= 0
    (T("n-of", val(-1)), True),
    (T("n-of", val(2), true()), False),   # N > M
    (T("n-of", val(2), true(), error(), true()), True),
    (T("n-of", val(2), false(), error(), false()), False),
    (T("ternary-if", true(), true(), error()), True),
    (T("ternary-if", false(), error(), false()), False),
])
def test_logical(expr, expected):
    assert value(expr) is expected


def test_logical_indeterminate():
    assert indeterminate(T("or", false(), missing())) == MISSING
    assert indeterminate(T("and", true(), error())) == PROCESSING
    assert indeterminate(T("n-of", val(2), true(), error(), false())) == PROCESSING
    assert indeterminate(T("not", error())) == PROCESSING
    assert indeterminate(T("ternary-if", error(), true(), true())) == PROCESSING


# --- C.3.6 and C.3.8 comparison ------------------------------------------------------------

@pytest.mark.parametrize("expr,expected", [
    (T("integer-greater-than", val(3), val(2)), True),
    (T("integer-less-than-or-equal", val(2), val(2)), True),
    (T("double-greater-than", val("NaN", "double"), val(1.0)), False),
    (T("double-less-than", val("NaN", "double"), val(1.0)), False),
    (T("double-greater-than-or-equal", val("-0", "double"), val(0.0)), True),
    (T("string-less-than", val("B"), val("a")), True),  # codepoint order
    (T("date-less-than", val("-0044-03-15", "date"), val("0001-01-01", "date")), True),
    (T("dateTime-greater-than", val("2026-12-20T00:00:00-01:00", "dateTime"),
       val("2026-12-20T00:30:00Z", "dateTime")), True),
    (T("time-less-than", val("09:00:00Z", "time"), val("10:00:00+00:30", "time")), True),
    (T("time-in-range", val("23:30:00Z", "time"), val("22:00:00Z", "time"), val("02:00:00Z", "time")), True),
    (T("time-in-range", val("03:00:00Z", "time"), val("22:00:00Z", "time"), val("02:00:00Z", "time")), False),
    (T("time-in-range", val("10:00:00Z", "time"), val("10:00:00Z", "time"), val("10:00:00Z", "time")), True),
])
def test_comparisons(expr, expected):
    assert value(expr) is expected


def test_time_in_range_bounds_take_the_first_arguments_time_zone():
    # 10:30+02:00 is 08:30Z; the bounds have no zone, so they are 10:00+02:00 and 11:00+02:00.
    expr = T("time-in-range", val("10:30:00+02:00", "time"), val("10:00:00", "time"), val("11:00:00", "time"))
    assert value(expr, config=Config(implicit_timezone=-300)) is True


# --- C.3.10 bag and C.3.11 set ----------------------------------------------------------------

def bag(t: str, *values):
    return T(f"{t}-bag", *[val(v) for v in values])


@pytest.mark.parametrize("expr,expected", [
    (T("string-one-and-only", bag("string", "a")), "a"),
    (T("string-bag-size", bag("string", "a", "a")), 2),
    (T("string-bag-size", bag("string")), 0),
    (T("integer-is-in", val(2), bag("integer", 1, 2)), True),
    (T("is-empty", bag("string")), True),
    (T("is-not-empty", bag("integer", 1)), True),
    (T("string-at-least-one-member-of", bag("string", "x", "b"), bag("string", "a", "b")), True),
    (T("string-subset", bag("string", "a", "a"), bag("string", "a", "b")), True),
    (T("string-subset", bag("string", "a", "c"), bag("string", "a", "b")), False),
    (T("string-set-equals", bag("string", "a", "b", "a"), bag("string", "b", "a")), True),
    (T("string-intersection", bag("string", "a", "b", "b"), bag("string", "b", "c", "b")), ["b"]),
    (T("integer-union", bag("integer", 1, 2), bag("integer", 2, 3), bag("integer", 3, 1)), [1, 2, 3]),
])
def test_bags_and_sets(expr, expected):
    assert value(expr) == expected


def test_one_and_only_of_not_one_is_processing_error():
    assert indeterminate(T("string-one-and-only", bag("string"))) == PROCESSING
    assert indeterminate(T("string-one-and-only", bag("string", "a", "b"))) == PROCESSING


def test_a_bag_where_a_single_value_is_required_is_processing_error():
    assert indeterminate(T("string-equal", bag("string", "a"), val("a"))) == PROCESSING
    assert indeterminate(T("string-equal", designator("urn:example:r"), val("a"))) == PROCESSING


def test_an_argument_of_the_wrong_data_type_is_processing_error():
    assert indeterminate(T("integer-equal", val(True), val(1))) == PROCESSING


def test_wrong_number_of_arguments_is_processing_error():
    assert indeterminate(T("integer-subtract", val(1))) == PROCESSING
    assert indeterminate(T("not", true(), true())) == PROCESSING
