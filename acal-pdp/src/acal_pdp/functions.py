"""The Annex C.3 functions this evaluator implements, keyed by identifier.

Signatures come from ``acal_rules.functions`` (the one table of every function the specification
defines, checked there against the identifier files both ways); this module supplies only what
each function does. A function the specification defines that is not implemented here is either
unsupported, if Section 11.2.8 marks it optional, or a gap, if it is mandatory
(``availability``).

Implemented in this increment: C.3.1 equality (all but ``x500Name-equal``), C.3.2 arithmetic,
C.3.3 and C.3.4 conversions, C.3.5 logical, C.3.6 numeric and C.3.8 non-numeric comparison,
C.3.10 bag and C.3.11 set functions (all but those of ``x500Name``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Callable

from acal_rules.functions import FUNCTION_PREFIX, SIGNATURES, Signature
from acal_rules.functions import BAG as KIND_BAG
from acal_rules.functions import SINGLE as KIND_SINGLE

from .config import IMPLEMENTED_OPTIONAL_FUNCTIONS, Config
from .errors import Indeterminate, gap, processing_error
from .values import Bag, Value, compare, equal, nfc

# Section 11.2.8: the functions marked O. The XPath Profile's functions belong to an optional
# profile this evaluator does not implement.
OPTIONAL_FUNCTIONS = frozenset({
    "is-empty", "is-not-empty", "string-minimum", "string-maximum", "integer-minimum",
    "integer-maximum", "integer-sum", "integer-average", "double-minimum", "double-maximum",
    "double-sum", "double-average", "dateTime-minimum", "dateTime-maximum", "date-minimum",
    "date-maximum", "access-permitted",
    "xpath-node-count", "xpath-node-equal", "xpath-node-match",
})


@dataclass
class Ctx:
    """What a function needs from the evaluation beyond its arguments."""

    config: Config

    @property
    def tz(self) -> int:
        return self.config.implicit_timezone

    def integer(self, n: int, what: str) -> Value:
        """An integer result, or Indeterminate processing-error outside the supported interval
        (Annex C.2.6, C.3.2: never wrapped, saturated or rounded)."""
        if not self.config.in_interval(n):
            raise processing_error(f"{what}: the result {n} is outside the supported integer interval.")
        return Value("integer", n, None)


Thunk = Callable[[], Any]  # evaluates one argument: a Value or a Bag, or raises Indeterminate


@dataclass(frozen=True)
class Implementation:
    call: Callable[..., Any]
    lazy: bool = False  # True: receives the arguments unevaluated (C.3.5's logical functions)


IMPLEMENTATIONS: dict[str, Implementation] = {}


def _put(name: str, call: Callable[..., Any], lazy: bool = False) -> None:
    if name in IMPLEMENTATIONS:
        raise AssertionError(f"{name} implemented twice")
    if FUNCTION_PREFIX + name not in SIGNATURES:
        raise AssertionError(f"{name} is not a function the specification defines")
    IMPLEMENTATIONS[name] = Implementation(call, lazy)


def _bool(b: bool) -> Value:
    return Value("boolean", bool(b), None)


# --- C.3.1 Equality predicates ------------------------------------------------------------------

for _t in ("string", "boolean", "integer", "double", "date", "time", "dateTime",
           "dayTimeDuration", "yearMonthDuration", "anyURI", "rfc822Name", "hexBinary",
           "base64Binary"):
    _put(f"{_t}-equal", lambda ctx, a, b: _bool(equal(a, b, ctx.tz)))


def _equal_ignore_case(ctx: Ctx, a: Value, b: Value) -> Value:
    # Equal by string-equal after string-normalize-to-lower-case of both (fn:lower-case).
    return _bool(nfc(a.v.lower()) == nfc(b.v.lower()))


_put("string-equal-ignore-case", _equal_ignore_case)


# --- C.3.2 Arithmetic (Section 8.6 for double) --------------------------------------------------

def _int_add(ctx: Ctx, *args: Value) -> Value:
    return ctx.integer(sum(a.v for a in args), "integer-add")


def _int_multiply(ctx: Ctx, *args: Value) -> Value:
    product = 1
    for a in args:
        product *= a.v
    return ctx.integer(product, "integer-multiply")


def _trunc_div(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _int_divide(ctx: Ctx, a: Value, b: Value) -> Value:
    if b.v == 0:
        raise processing_error("integer-divide: the divisor is zero.")
    return ctx.integer(_trunc_div(a.v, b.v), "integer-divide")


def _int_mod(ctx: Ctx, a: Value, b: Value) -> Value:
    if b.v == 0:
        raise processing_error("integer-mod: the divisor is zero.")
    # The first argument minus the divisor times the truncated quotient, even where that
    # quotient is outside the interval (C.3.2): only the result is checked.
    return ctx.integer(a.v - b.v * _trunc_div(a.v, b.v), "integer-mod")


_put("integer-add", _int_add)
_put("integer-multiply", _int_multiply)
_put("integer-subtract", lambda ctx, a, b: ctx.integer(a.v - b.v, "integer-subtract"))
_put("integer-divide", _int_divide)
_put("integer-mod", _int_mod)
_put("integer-abs", lambda ctx, a: ctx.integer(abs(a.v), "integer-abs"))


def _double(x: float) -> Value:
    return Value("double", x, None)


def _double_add(ctx: Ctx, *args: Value) -> Value:
    xs = [a.v for a in args]
    if len(xs) == 2:
        return _double(xs[0] + xs[1])
    # The exact sum of all the arguments, rounded once (Section 8.6: "the mathematically exact
    # result of the corresponding operation, rounded to the nearest binary64 value").
    if any(math.isnan(x) for x in xs):
        return _double(math.nan)
    infinities = {x for x in xs if math.isinf(x)}
    if infinities:
        return _double(math.nan if len(infinities) == 2 else infinities.pop())
    if all(x == 0 and math.copysign(1, x) < 0 for x in xs):
        return _double(-0.0)
    exact = sum((Fraction(x) for x in xs), Fraction(0))
    return _double(_round_exact(exact))


def _double_multiply(ctx: Ctx, *args: Value) -> Value:
    xs = [a.v for a in args]
    if len(xs) == 2:
        return _double(xs[0] * xs[1])
    if any(math.isnan(x) for x in xs):
        return _double(math.nan)
    negative = sum(1 for x in xs if math.copysign(1, x) < 0) % 2 == 1
    if any(math.isinf(x) for x in xs):
        if any(x == 0 for x in xs):
            return _double(math.nan)  # 0 x infinity has no exact result
        return _double(-math.inf if negative else math.inf)
    exact = Fraction(1)
    for x in xs:
        exact *= Fraction(x)
    if exact == 0:
        return _double(-0.0 if negative else 0.0)
    return _double(_round_exact(exact))


def _round_exact(exact: Fraction) -> float:
    """The binary64 value nearest an exact rational, ties to even; an infinity past the range."""
    try:
        return exact.numerator / exact.denominator  # correctly rounded true division
    except OverflowError:
        return math.inf if exact > 0 else -math.inf


def _double_divide(ctx: Ctx, a: Value, b: Value) -> Value:
    if b.v == 0:
        # C.3.2: a zero divisor is Indeterminate, not a signed infinity or NaN.
        raise processing_error("double-divide: the divisor is zero.")
    try:
        return _double(a.v / b.v)
    except OverflowError:
        return _double(math.copysign(math.inf, a.v) * math.copysign(1, b.v))


def _round(ctx: Ctx, a: Value) -> Value:
    x = a.v
    if math.isnan(x) or math.isinf(x) or x == 0:
        return _double(x)
    floor = math.floor(x)
    result = float(floor + 1) if x - floor >= 0.5 else float(floor)  # a tie toward +infinity
    if result == 0 and x < 0:
        result = -0.0  # fn:round of a negative argument of magnitude at most 0.5
    return _double(result)


def _floor(ctx: Ctx, a: Value) -> Value:
    x = a.v
    if math.isnan(x) or math.isinf(x) or x == 0:
        return _double(x)
    return _double(float(math.floor(x)))


_put("double-add", _double_add)
_put("double-multiply", _double_multiply)
_put("double-subtract", lambda ctx, a, b: _double(a.v - b.v))
_put("double-divide", _double_divide)
_put("double-abs", lambda ctx, a: _double(abs(a.v)))
_put("round", _round)
_put("floor", _floor)


# --- C.3.3 and C.3.4 Conversions ----------------------------------------------------------------

_XML_SPACE = " \t\r\n"  # the S production of XML


def _double_to_integer(ctx: Ctx, a: Value) -> Value:
    if math.isnan(a.v) or math.isinf(a.v):
        raise processing_error("double-to-integer: the argument is NaN or infinite.")
    return ctx.integer(math.trunc(a.v), "double-to-integer")


def _integer_to_double(ctx: Ctx, a: Value) -> Value:
    try:
        return _double(float(a.v))  # CPython converts an int correctly rounded, ties to even
    except OverflowError:
        raise processing_error("integer-to-double: the result would be infinite.") from None


_put("string-normalize-space", lambda ctx, a: Value("string", a.v.strip(_XML_SPACE), None))
_put("string-normalize-to-lower-case", lambda ctx, a: Value("string", a.v.lower(), None))
_put("double-to-integer", _double_to_integer)
_put("integer-to-double", _integer_to_double)


# --- C.3.5 Logical functions (lazy: arguments evaluated in order, stopping when settled) -------

def _or(ctx: Ctx, *thunks: Thunk) -> Value:
    pending: Indeterminate | None = None
    for thunk in thunks:
        try:
            if thunk().v:
                return _bool(True)
        except Indeterminate as exc:
            pending = pending or exc
    if pending:
        raise pending
    return _bool(False)


def _and(ctx: Ctx, *thunks: Thunk) -> Value:
    pending: Indeterminate | None = None
    for thunk in thunks:
        try:
            if not thunk().v:
                return _bool(False)
        except Indeterminate as exc:
            pending = pending or exc
    if pending:
        raise pending
    return _bool(True)


def _n_of(ctx: Ctx, first: Thunk, *thunks: Thunk) -> Value:
    n = first().v  # evaluated first; Indeterminate propagates
    m = len(thunks)
    if n <= 0:
        return _bool(True)
    if n > m:
        return _bool(False)
    trues = falses = 0
    pending: Indeterminate | None = None
    for thunk in thunks:
        try:
            if thunk().v:
                trues += 1
            else:
                falses += 1
        except Indeterminate as exc:
            pending = pending or exc
        if trues >= n:
            return _bool(True)
        if falses >= m + 1 - n:
            return _bool(False)
    raise pending or processing_error("n-of: undecided")


def _not(ctx: Ctx, a: Value) -> Value:
    return _bool(not a.v)


def _ternary_if(ctx: Ctx, cond: Thunk, then: Thunk, otherwise: Thunk) -> Value:
    return then() if cond().v else otherwise()


_put("or", _or, lazy=True)
_put("and", _and, lazy=True)
_put("n-of", _n_of, lazy=True)
_put("not", _not)
_put("ternary-if", _ternary_if, lazy=True)


# --- C.3.6 Numeric comparison and C.3.8 non-numeric comparison ---------------------------------

_DOUBLE_ORDER = {
    "greater-than": lambda x, y: x > y, "greater-than-or-equal": lambda x, y: x >= y,
    "less-than": lambda x, y: x < y, "less-than-or-equal": lambda x, y: x <= y,
}
_SIGN_ORDER = {
    "greater-than": lambda c: c > 0, "greater-than-or-equal": lambda c: c >= 0,
    "less-than": lambda c: c < 0, "less-than-or-equal": lambda c: c <= 0,
}

for _op, _test in _DOUBLE_ORDER.items():
    # binary64 comparison: false whenever either argument is NaN; -0 equal to +0 (Section 8.6)
    _put(f"double-{_op}", lambda ctx, a, b, _test=_test: _bool(_test(a.v, b.v)))
for _t in ("integer", "string", "time", "dateTime", "date"):
    for _op, _test in _SIGN_ORDER.items():
        _put(f"{_t}-{_op}", lambda ctx, a, b, _test=_test: _bool(_test(compare(a, b, ctx.tz))))


def _time_in_range(ctx: Ctx, t: Value, low: Value, high: Value) -> Value:
    """C.3.8: the third argument is a time at or less than 24 hours after the second; the first
    takes the implicit timezone, the second and third the first's time zone, when they have none."""
    tz_first = ctx.tz if t.v.tz is None else t.v.tz
    day = 86400

    def seconds(v: Value, default_tz: int) -> Fraction:
        return v.v.instant(default_tz) % day

    x, a, b = seconds(t, ctx.tz), seconds(low, tz_first), seconds(high, tz_first)
    if b < a:
        b += day
    if x < a:
        x += day
    return _bool(a <= x <= b)


_put("time-in-range", _time_in_range)


# --- C.3.10 Bag functions -----------------------------------------------------------------------

_BAG_TYPES = ("string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
              "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
              "rfc822Name", "ipAddress", "dnsName", "entity")
# The types whose equality function is implemented: is-in and the set functions use it.
_EQUALITY_TYPES = ("string", "boolean", "integer", "double", "time", "date", "dateTime",
                   "anyURI", "hexBinary", "base64Binary", "dayTimeDuration",
                   "yearMonthDuration", "rfc822Name")


def _one_and_only(ctx: Ctx, bag: Bag) -> Value:
    if len(bag.items) != 1:
        raise processing_error(f"one-and-only: the bag holds {len(bag.items)} values, not one.")
    return bag.items[0]


def _member(ctx: Ctx, value: Value, items: tuple[Value, ...]) -> bool:
    return any(equal(value, other, ctx.tz) for other in items)


def _distinct(ctx: Ctx, items: tuple[Value, ...]) -> tuple[Value, ...]:
    out: list[Value] = []
    for item in items:
        if not _member(ctx, item, tuple(out)):
            out.append(item)
    return tuple(out)


for _t in _BAG_TYPES:
    _put(f"{_t}-one-and-only", _one_and_only)
    _put(f"{_t}-bag-size", lambda ctx, bag: ctx.integer(len(bag.items), "bag-size"))
    _put(f"{_t}-bag", lambda ctx, *values, _t=_t: Bag(_t, tuple(values)))
for _t in _EQUALITY_TYPES:
    _put(f"{_t}-is-in", lambda ctx, v, bag: _bool(_member(ctx, v, bag.items)))

_put("is-empty", lambda ctx, bag: _bool(not bag.items))
_put("is-not-empty", lambda ctx, bag: _bool(bool(bag.items)))


# --- C.3.11 Set functions -----------------------------------------------------------------------

for _t in _EQUALITY_TYPES:
    _put(f"{_t}-intersection", lambda ctx, a, b, _t=_t: Bag(
        _t, _distinct(ctx, tuple(x for x in a.items if _member(ctx, x, b.items)))))
    _put(f"{_t}-at-least-one-member-of", lambda ctx, a, b: _bool(
        any(_member(ctx, x, b.items) for x in a.items)))
    _put(f"{_t}-union", lambda ctx, *bags, _t=_t: Bag(
        _t, _distinct(ctx, tuple(x for bag in bags for x in bag.items))))
    _put(f"{_t}-subset", lambda ctx, a, b: _bool(all(_member(ctx, x, b.items) for x in a.items)))
    _put(f"{_t}-set-equals", lambda ctx, a, b: _bool(
        all(_member(ctx, x, b.items) for x in a.items)
        and all(_member(ctx, x, a.items) for x in b.items)))


# --- Availability --------------------------------------------------------------------------------

IMPLEMENTED = "implemented"
UNSUPPORTED = "unsupported"  # optional (Section 11.2.8 "O") and not supported: Section 8.17.1
GAP = "gap"  # mandatory and not implemented here yet
UNKNOWN = "unknown"  # not a function the specification defines


def availability(function_id: str, config: Config) -> str:
    if not function_id.startswith(FUNCTION_PREFIX) or function_id not in SIGNATURES:
        return UNKNOWN
    name = function_id[len(FUNCTION_PREFIX):]
    if name in config.unsupported_functions and name in IMPLEMENTED_OPTIONAL_FUNCTIONS:
        return UNSUPPORTED
    if name in IMPLEMENTATIONS:
        return IMPLEMENTED
    return UNSUPPORTED if name in OPTIONAL_FUNCTIONS else GAP


def unavailable(function_id: str, status: str) -> Indeterminate:
    """The Indeterminate an unavailable function gives (Section 8.17.1: processing-error)."""
    if status == GAP:
        return gap(f"The mandatory function {function_id}")
    if status == UNSUPPORTED:
        return processing_error(f"The optional function {function_id} is not supported.")
    return processing_error(f"{function_id} is not a function this evaluator knows.")


def signature(function_id: str) -> Signature:
    return SIGNATURES[function_id]


def check_argument(sig: Signature, index: int, value: Any, function_id: str) -> None:
    """A static type error found at run time (Section 8.17.2: processing-error)."""
    kind = sig.kind_at(index)
    if kind is None:
        raise processing_error(f"{function_id} takes {sig.arity_text()}.")
    expected_type = sig.type_at(index)
    if kind == KIND_SINGLE and not isinstance(value, Value):
        raise processing_error(f"Argument {index + 1} of {function_id} must be a single value, not a bag.")
    if kind == KIND_BAG and not isinstance(value, Bag):
        raise processing_error(f"Argument {index + 1} of {function_id} must be a bag.")
    actual = value.dt
    if expected_type is not None and actual is not None and actual != expected_type:
        raise processing_error(
            f"Argument {index + 1} of {function_id} must be of data type {expected_type}, not {actual}.")
