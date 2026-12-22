"""The Annex C.3 functions this evaluator implements, keyed by identifier.

Signatures come from ``acal_rules.functions`` (the one table of every function the specification
defines, checked there against the identifier files both ways); this module supplies only what
each function does. A function the specification defines that is not implemented here is either
unsupported, if Section 11.2.8 marks it optional, or a gap, if it is mandatory
(``availability``).

Every function of Annex C.3 is implemented but ``access-permitted`` (C.3.16, optional): C.3.1
equality, C.3.2 arithmetic, C.3.3 and C.3.4 conversions, C.3.5 logical, C.3.6 and C.3.8
comparisons, C.3.7 date and time arithmetic, C.3.9 string functions, C.3.10 bag and C.3.11 set
functions, C.3.12 higher-order bag functions (evaluated by ``expressions.Evaluator``, since their
first argument names a function), C.3.13 regular expressions, the optional C.3.14 aggregates, and
C.3.15 special match functions. A Unicode block escape in a regular expression is a gap.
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
from . import names
from .regex import RegexGap, RegexInvalid, matches
from .temporal import plus_duration
from .values import Bag, Value, canonical_text, compare, equal, nfc, parse_lexical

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
    # Records a gap a function reaches while it runs (a regular expression feature, for one).
    note_gap: Callable[[str], None] = lambda what: None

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
           "dayTimeDuration", "yearMonthDuration", "anyURI", "x500Name", "rfc822Name",
           "hexBinary", "base64Binary"):
    _put(f"{_t}-equal", lambda ctx, a, b: _bool(equal(a, b, ctx.tz)))


def _lower(text: str) -> str:
    """string-normalize-to-lower-case (fn:lower-case) of the input taken in NFC (Section 8.1.1)."""
    return nfc(text).lower()


def _equal_ignore_case(ctx: Ctx, a: Value, b: Value) -> Value:
    # Equal by string-equal after string-normalize-to-lower-case of both. Normalization-sensitive
    # (Section 8.1.1): the inputs are taken in NFC before lower-casing, and string-equal compares
    # the results as if NFC.
    return _bool(nfc(_lower(a.v)) == nfc(_lower(b.v)))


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
_put("string-normalize-to-lower-case", lambda ctx, a: Value("string", _lower(a.v), None))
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


# The higher-order bag functions of C.3.12 are evaluated by the evaluator itself, since their
# first argument is a function, not a value; it combines the applications with these.
combine_or = _or
combine_and = _and
HIGHER_ORDER = frozenset({"any-of", "all-of", "any-of-any", "all-of-any", "any-of-all",
                          "all-of-all", "map"})
ONE_BAG = frozenset({"any-of", "all-of", "map"})
TWO_BAGS = frozenset({"all-of-any", "any-of-all", "all-of-all"})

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


# --- C.3.7 Date and time arithmetic (XS 1.1 Appendix E.3.3) ------------------------------------

def _plus(t: Value, months: int, seconds: Fraction) -> Value:
    result = plus_duration(t.v, months, seconds)
    value = Value(t.dt, result, None)
    return Value(t.dt, result, canonical_text(value))


def _add(ctx: Ctx, t: Value, d: Value) -> Value:
    if d.dt == "yearMonthDuration":
        return _plus(t, d.v, Fraction(0))
    return _plus(t, 0, d.v)


def _subtract(ctx: Ctx, t: Value, d: Value) -> Value:
    # "If the second argument is equal to a zero duration under the equality function of its
    # type, the function SHALL return the first argument"; otherwise the negated duration is
    # added (a negative one, as if the add function had been applied to its magnitude). Reading
    # R28: the first argument itself is returned, its lexical form included.
    if d.v == 0:
        return t
    if d.dt == "yearMonthDuration":
        return _plus(t, -d.v, Fraction(0))
    return _plus(t, 0, -d.v)


for _t, _d in (("dateTime", "dayTimeDuration"), ("dateTime", "yearMonthDuration"),
               ("date", "yearMonthDuration")):
    _put(f"{_t}-add-{_d}", _add)
    _put(f"{_t}-subtract-{_d}", _subtract)


# --- C.3.9 String functions ---------------------------------------------------------------------

_STRING_TYPES = ("boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
                 "dayTimeDuration", "yearMonthDuration", "x500Name", "rfc822Name", "ipAddress",
                 "dnsName")


def _from_string(dt: str) -> Callable[..., Value]:
    def convert(ctx: Ctx, a: Value) -> Value:
        # The lexical mapping of the data type: text outside the lexical space is syntax-error
        # (no whitespace is trimmed, C.2.6). Normalization-sensitive (Section 8.1.1): NFC can
        # turn a character outside a lexical space into one inside it, or the reverse (U+037E
        # becomes ";", U+1FEF "`"), so the mapping is applied to the input taken in NFC.
        # Reading R40: a literal in a document is read as written, as the validators read it.
        value = parse_lexical(dt, nfc(a.v))
        if dt == "integer":
            return ctx.integer(value.v, "integer-from-string")
        return value
    return convert


def _to_string(ctx: Ctx, a: Value) -> Value:
    # The canonical form specified in [XS]; the original string for x500Name, rfc822Name,
    # ipAddress and dnsName; the character sequence of an anyURI.
    return Value("string", canonical_text(a), None)


for _t in _STRING_TYPES:
    _put(f"{_t}-from-string", _from_string(_t))
    _put(f"string-from-{_t}", _to_string)

_put("string-concatenate", lambda ctx, *args: Value("string", "".join(a.v for a in args), None))


def _text(a: Value) -> str:
    # The anyURI functions convert the URI with string-from-anyURI: its character sequence.
    return a.v


# Reading R22: "Equality testing SHALL be done as defined for string-equal", which behaves as if
# both strings were NFC (Section 8.1.1, R13); so both strings are taken in NFC before the test.
_put("string-starts-with", lambda ctx, a, b: _bool(nfc(_text(a)).startswith(nfc(b.v))))
_put("anyURI-starts-with", lambda ctx, a, b: _bool(nfc(_text(a)).startswith(nfc(b.v))))
_put("string-ends-with", lambda ctx, a, b: _bool(nfc(_text(a)).endswith(nfc(b.v))))
_put("anyURI-ends-with", lambda ctx, a, b: _bool(nfc(_text(a)).endswith(nfc(b.v))))
_put("string-contains", lambda ctx, a, b: _bool(nfc(b.v) in nfc(_text(a))))
_put("anyURI-contains", lambda ctx, a, b: _bool(nfc(b.v) in nfc(_text(a))))


def _substring(ctx: Ctx, a: Value, begin: Value, end: Value) -> Value:
    """Positions count characters (code points) from zero; an end of -1 is the end of the
    string. Normalization-sensitive (Section 8.1.1): "e" + U+0301 and U+00E9 have different
    first characters, which stay different when normalized; so the positions count in the
    input taken in NFC, and the result is part of that (reading R23)."""
    text = nfc(_text(a))
    n, b, e = len(text), begin.v, end.v
    if not 0 <= b <= n or not (e == -1 or b <= e <= n):
        raise processing_error(f"substring: the positions {b} and {e} are out of bounds for a "
                               f"string of length {n}.")
    return Value("string", text[b:] if e == -1 else text[b:e], None)


_put("string-substring", _substring)
_put("anyURI-substring", _substring)


# --- C.3.13 Regular-expression-based functions (fn:matches, XF 3.1 5.6.3) ----------------------

def _regexp(ctx: Ctx, a: Value, pattern: Value) -> Value:
    try:
        # Normalization-sensitive (Section 8.1.1): the subject and the expression are both taken
        # in NFC. NFC maps no character to a regular expression metacharacter, so the
        # expression's syntax is the one written.
        return _bool(matches(nfc(_regexp_subject(a)), nfc(pattern.v)))
    except RegexInvalid as exc:
        # Reading R24: an invalid regular expression (XF err:FORX0002) is an operational error
        # of the function, processing-error.
        raise processing_error(f"An invalid regular expression: {exc}.") from None
    except RegexGap as exc:
        what = f"{exc} in a regular expression"
        ctx.note_gap(what)
        raise gap(what) from None


def _regexp_subject(a: Value) -> str:
    # string-from-anyURI, string-from-ipAddress, string-from-dnsName, string-from-rfc822Name,
    # string-from-x500Name: the character sequence, or the string it was originally written as.
    return a.v if a.dt in ("string", "anyURI") else a.lex


for _t in ("string", "anyURI", "ipAddress", "dnsName", "rfc822Name", "x500Name"):
    _put(f"{_t}-regexp-match", _regexp)


# --- C.3.15 Special match functions -------------------------------------------------------------

_put("x500Name-match", lambda ctx, a, b: _bool(names.x500_match(a.v, b.v)))
# The pattern is a string, taken in NFC (Section 8.1.1); the rfc822Name is ASCII (RFC 5321).
_put("rfc822Name-match", lambda ctx, a, b: _bool(names.rfc822_match(a.v, nfc(b.v))))


# --- C.3.10 Bag functions -----------------------------------------------------------------------

_BAG_TYPES = ("string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
              "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
              "rfc822Name", "ipAddress", "dnsName", "entity")
# The types whose equality function is implemented: is-in and the set functions use it.
_EQUALITY_TYPES = ("string", "boolean", "integer", "double", "time", "date", "dateTime",
                   "anyURI", "hexBinary", "base64Binary", "dayTimeDuration",
                   "yearMonthDuration", "x500Name", "rfc822Name")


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


# --- C.3.14 Aggregate functions (optional, Section 11.2.8) --------------------------------------

def _empty(name: str, default: Value | None) -> Value:
    # "If the first argument evaluates to an empty bag and the second argument is absent, then
    # the function SHALL return Indeterminate." Reading R37: with processing-error.
    if default is None:
        raise processing_error(f"{name}: the bag is empty and no default value is given.")
    return default


def _ordered_extreme(name: str, least: bool) -> Callable[..., Value]:
    def extreme(ctx: Ctx, bag: Bag, default: Value | None = None) -> Value:
        if not bag.items:
            return _empty(name, default)
        best = bag.items[0]
        for item in bag.items[1:]:
            c = compare(item, best, ctx.tz)
            if (c < 0 if least else c > 0):
                best = item
            elif c == 0 and best.dt in ("dateTime", "date") and best.v.tz is None \
                    and item.v.tz is not None:
                best = item  # "a value with a time-zone MUST be preferred over one without"
        return best  # returned as it is, without a time zone if it has none
    return extreme


def _double_extreme(name: str, least: bool) -> Callable[..., Value]:
    def extreme(ctx: Ctx, bag: Bag, default: Value | None = None) -> Value:
        if not bag.items:
            return _empty(name, default)
        xs = [item.v for item in bag.items]
        if any(math.isnan(x) for x in xs):
            return _double(math.nan)
        best = min(xs) if least else max(xs)
        if best == 0:
            zeros = [x for x in xs if x == 0]
            signs = {math.copysign(1, x) for x in zeros}
            # -0 is the least of +0 and -0, and +0 the greatest.
            best = (-0.0 if -1.0 in signs else 0.0) if least else (0.0 if 1.0 in signs else -0.0)
        return _double(best)
    return extreme


def _integer_sum(ctx: Ctx, bag: Bag) -> Value:
    return ctx.integer(sum(item.v for item in bag.items), "integer-sum")


def _integer_average(ctx: Ctx, bag: Bag, default: Value | None = None) -> Value:
    if not bag.items:
        return _empty("integer-average", default)
    # The exact quotient, rounded once; the sum need not be in the supported interval.
    return _double(_round_exact(Fraction(sum(item.v for item in bag.items), len(bag.items))))


def _double_sum(ctx: Ctx, bag: Bag) -> Value:
    if not bag.items:
        return _double(0.0)
    if len(bag.items) == 1:
        return _double(bag.items[0].v)
    return _double_add(ctx, *bag.items)  # the exact sum rounded once, Section 8.6 otherwise


def _double_average(ctx: Ctx, bag: Bag, default: Value | None = None) -> Value:
    if not bag.items:
        return _empty("double-average", default)
    xs = [item.v for item in bag.items]
    if any(math.isnan(x) for x in xs):
        return _double(math.nan)
    infinities = {x for x in xs if math.isinf(x)}
    if infinities:
        return _double(math.nan if len(infinities) == 2 else infinities.pop())
    if all(x == 0 and math.copysign(1, x) < 0 for x in xs):
        return _double(-0.0)
    exact = sum((Fraction(x) for x in xs), Fraction(0)) / len(xs)
    return _double(_round_exact(exact) if exact else 0.0)


for _t in ("string", "integer", "dateTime", "date"):
    _put(f"{_t}-minimum", _ordered_extreme(f"{_t}-minimum", True))
    _put(f"{_t}-maximum", _ordered_extreme(f"{_t}-maximum", False))
_put("double-minimum", _double_extreme("double-minimum", True))
_put("double-maximum", _double_extreme("double-maximum", False))
_put("integer-sum", _integer_sum)
_put("integer-average", _integer_average)
_put("double-sum", _double_sum)
_put("double-average", _double_average)


# --- Availability --------------------------------------------------------------------------------

IMPLEMENTED = "implemented"
UNSUPPORTED = "unsupported"  # optional (Section 11.2.8 "O") and not supported: Section 8.17.1
GAP = "gap"  # mandatory and not implemented here yet
UNKNOWN = "unknown"  # not a function the specification defines


def availability(function_id: str, config: Config) -> str:
    if not isinstance(function_id, str) or not function_id.startswith(FUNCTION_PREFIX) \
            or function_id not in SIGNATURES:
        return UNKNOWN
    name = function_id[len(FUNCTION_PREFIX):]
    if name in config.unsupported_functions and name in IMPLEMENTED_OPTIONAL_FUNCTIONS:
        return UNSUPPORTED
    if name in IMPLEMENTATIONS or name in HIGHER_ORDER:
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
