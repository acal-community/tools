"""Argument signatures of every function the ACAL specifications define.

What is recorded, for each argument position: whether the function takes a single value, a
bag of values, or a function (the first argument of a higher-order function), and the data
type it takes where the specification fixes one; plus how many arguments it takes, and the
kind (single or bag) and data type of its result. That is enough to decide, statically and
without evaluating anything, whether an expression passes a bag where a single value is
required or the reverse, and whether a stated data type contradicts the one required.

Source: ACAL Core 1.0 Annex C.3 and the ACAL XPath Profile 1.0 Annex C.3.1 (CSD-02).
The table is written out by function family rather than transcribed one function at a
time. A test compares its keys with every function identifier in the spec's identifier
files, in both directions: a function the spec defines and this table lacks, or one this
table invents, is a failure. Coverage is therefore complete by construction, not by
inspection.
"""
from __future__ import annotations

from dataclasses import dataclass

SINGLE = "single"
BAG = "bag"
FUNCTION = "function"
EITHER = "single or bag"

FUNCTION_PREFIX = "urn:oasis:names:tc:acal:1.0:function:"


@dataclass(frozen=True)
class Signature:
    """The argument shape of one function.

    ``required`` are the leading positions every application must supply; ``optional``
    may follow them; ``rest`` (if set) is the kind of every further argument, of which at
    least ``min_rest`` must be given. ``one_bag`` marks the higher-order functions whose
    arguments after the first must include exactly one bag (``any-of``, ``all-of``,
    ``map``).
    """

    required: tuple[str, ...]
    returns: str = SINGLE
    optional: tuple[str, ...] = ()
    rest: str | None = None
    min_rest: int = 0
    one_bag: bool = False
    # Data types, as ACAL type names (``integer``, not the URN), parallel to the kinds above;
    # None where the specification leaves the type open (a higher-order function's values,
    # ``is-empty``'s bag of any type). For a bag position, the type of its values.
    required_types: tuple[str | None, ...] = ()
    optional_types: tuple[str | None, ...] = ()
    rest_type: str | None = None
    return_type: str | None = None

    @property
    def min_args(self) -> int:
        return len(self.required) + self.min_rest

    @property
    def max_args(self) -> int | None:
        if self.rest is not None:
            return None
        return len(self.required) + len(self.optional)

    def kind_at(self, index: int) -> str | None:
        """The kind of argument expected at *index*, or None if there is no such position."""
        if index < len(self.required):
            return self.required[index]
        index -= len(self.required)
        if index < len(self.optional):
            return self.optional[index]
        return self.rest

    def type_at(self, index: int) -> str | None:
        """The data type expected at *index*, or None if open or there is no such position."""
        if index < len(self.required):
            return self.required_types[index] if index < len(self.required_types) else None
        index -= len(self.required)
        if index < len(self.optional):
            return self.optional_types[index] if index < len(self.optional_types) else None
        return self.rest_type

    def arity_text(self) -> str:
        low, high = self.min_args, self.max_args
        if high is None:
            return f"{low} or more arguments"
        if low == high:
            return f"{low} argument{'s' if low != 1 else ''}"
        return f"{low} to {high} arguments"


S, B, F, E = SINGLE, BAG, FUNCTION, EITHER


def _sig(kinds: str, types: tuple = (), returns: str | None = None, *, rest: str | None = None,
         rest_type: str | None = None, optional: str = "", optional_types: tuple = (),
         min_rest: int = 0, bag_result: bool = False, one_bag: bool = False) -> Signature:
    """A signature from compact codes: kinds as a string of S, B, F, E."""
    code = {"S": S, "B": B, "F": F, "E": E}
    return Signature(
        required=tuple(code[k] for k in kinds),
        required_types=tuple(types),
        optional=tuple(code[k] for k in optional),
        optional_types=tuple(optional_types),
        rest=code[rest] if rest else None,
        rest_type=rest_type,
        min_rest=min_rest,
        returns=B if bag_result else S,
        return_type=returns,
        one_bag=one_bag,
    )


def unary(t: str, returns: str) -> Signature:
    return _sig("S", (t,), returns)


def binary(t: str, returns: str, t2: str | None = None) -> Signature:
    return _sig("SS", (t, t2 or t), returns)


# Data type families, as the identifier files enumerate them. They are not uniform: the
# set functions and is-in stop at rfc822Name, and entity has only the three bag basics.
_BAG_BASIC_TYPES = (
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
    "rfc822Name", "ipAddress", "dnsName", "entity",
)
_SET_TYPES = (
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
    "rfc822Name",
)
_EQUALITY_TYPES = (
    "string", "boolean", "integer", "double", "date", "time", "dateTime",
    "dayTimeDuration", "yearMonthDuration", "anyURI", "x500Name", "rfc822Name",
    "hexBinary", "base64Binary",
)
_STRING_CONVERSION_TYPES = (
    "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "dayTimeDuration", "yearMonthDuration", "x500Name", "rfc822Name", "ipAddress",
    "dnsName",
)
_ORDERED_TYPES = ("integer", "double", "string", "time", "dateTime", "date")
_REGEXP_TYPES = ("string", "anyURI", "ipAddress", "dnsName", "rfc822Name", "x500Name")
# (type, operation) -> (default argument type or None for no default, return type)
_AGGREGATES = {
    ("string", "minimum"): ("string", "string"), ("string", "maximum"): ("string", "string"),
    ("integer", "minimum"): ("integer", "integer"), ("integer", "maximum"): ("integer", "integer"),
    ("integer", "sum"): (None, "integer"), ("integer", "average"): ("double", "double"),
    ("double", "minimum"): ("double", "double"), ("double", "maximum"): ("double", "double"),
    ("double", "sum"): (None, "double"), ("double", "average"): ("double", "double"),
    ("dateTime", "minimum"): ("dateTime", "dateTime"),
    ("dateTime", "maximum"): ("dateTime", "dateTime"),
    ("date", "minimum"): ("date", "date"), ("date", "maximum"): ("date", "date"),
}
_DATE_ARITHMETIC = {
    "dateTime-add-dayTimeDuration": ("dateTime", "dayTimeDuration"),
    "dateTime-add-yearMonthDuration": ("dateTime", "yearMonthDuration"),
    "dateTime-subtract-dayTimeDuration": ("dateTime", "dayTimeDuration"),
    "dateTime-subtract-yearMonthDuration": ("dateTime", "yearMonthDuration"),
    "date-add-yearMonthDuration": ("date", "yearMonthDuration"),
    "date-subtract-yearMonthDuration": ("date", "yearMonthDuration"),
}


def _build() -> dict[str, Signature]:
    sigs: dict[str, Signature] = {}

    def put(name: str, sig: Signature) -> None:
        if name in sigs:
            raise AssertionError(f"function {name} defined twice")
        sigs[name] = sig

    # C.3.1 Equality predicates
    for t in _EQUALITY_TYPES:
        put(f"{t}-equal", binary(t, "boolean"))
    put("string-equal-ignore-case", binary("string", "boolean"))

    # C.3.2 Arithmetic: add and multiply take two or more
    for t in ("integer", "double"):
        put(f"{t}-add", _sig("SS", (t, t), t, rest="S", rest_type=t))
        put(f"{t}-multiply", _sig("SS", (t, t), t, rest="S", rest_type=t))
        put(f"{t}-subtract", binary(t, t))
        put(f"{t}-divide", binary(t, t))
        put(f"{t}-abs", unary(t, t))
    put("integer-mod", binary("integer", "integer"))
    put("round", unary("double", "double"))
    put("floor", unary("double", "double"))

    # C.3.3 and C.3.4 Conversions
    put("string-normalize-space", unary("string", "string"))
    put("string-normalize-to-lower-case", unary("string", "string"))
    put("double-to-integer", unary("double", "integer"))
    put("integer-to-double", unary("integer", "double"))

    # C.3.5 Logical functions
    put("or", _sig("", (), "boolean", rest="S", rest_type="boolean"))
    put("and", _sig("", (), "boolean", rest="S", rest_type="boolean"))
    put("n-of", _sig("S", ("integer",), "boolean", rest="S", rest_type="boolean"))
    put("not", unary("boolean", "boolean"))
    put("ternary-if", _sig("SSS", ("boolean",) * 3, "boolean"))

    # C.3.6 and C.3.8 Comparisons
    for t in _ORDERED_TYPES:
        for op in ("greater-than", "greater-than-or-equal", "less-than", "less-than-or-equal"):
            put(f"{t}-{op}", binary(t, "boolean"))
    put("time-in-range", _sig("SSS", ("time",) * 3, "boolean"))

    # C.3.7 Date and time arithmetic
    for name, (t, duration) in _DATE_ARITHMETIC.items():
        put(name, binary(t, t, duration))

    # C.3.9 String functions
    put("string-concatenate", _sig("SS", ("string", "string"), "string",
                                   rest="S", rest_type="string"))
    for t in _STRING_CONVERSION_TYPES:
        put(f"{t}-from-string", unary("string", t))
        put(f"string-from-{t}", unary(t, "string"))
    for t in ("string", "anyURI"):
        put(f"{t}-starts-with", binary(t, "boolean", "string"))
        put(f"{t}-ends-with", binary(t, "boolean", "string"))
        put(f"{t}-contains", binary(t, "boolean", "string"))
        put(f"{t}-substring", _sig("SSS", (t, "integer", "integer"), "string"))

    # C.3.10 Bag functions
    for t in _BAG_BASIC_TYPES:
        put(f"{t}-one-and-only", _sig("B", (t,), t))
        put(f"{t}-bag-size", _sig("B", (t,), "integer"))
        put(f"{t}-bag", _sig("", (), t, rest="S", rest_type=t, bag_result=True))
    for t in _SET_TYPES:
        put(f"{t}-is-in", _sig("SB", (t, t), "boolean"))
    put("is-empty", _sig("B", (None,), "boolean"))
    put("is-not-empty", _sig("B", (None,), "boolean"))

    # C.3.11 Set functions
    for t in _SET_TYPES:
        put(f"{t}-intersection", _sig("BB", (t, t), t, bag_result=True))
        put(f"{t}-at-least-one-member-of", _sig("BB", (t, t), "boolean"))
        put(f"{t}-union", _sig("BB", (t, t), t, rest="B", rest_type=t, bag_result=True))
        put(f"{t}-subset", _sig("BB", (t, t), "boolean"))
        put(f"{t}-set-equals", _sig("BB", (t, t), "boolean"))

    # C.3.12 Higher-order bag functions: value types follow the applied function
    put("any-of", _sig("FE", (), "boolean", rest="E", one_bag=True))
    put("all-of", _sig("FE", (), "boolean", rest="E", one_bag=True))
    put("any-of-any", _sig("FE", (), "boolean", rest="E"))
    put("all-of-any", _sig("FBB", (), "boolean"))
    put("any-of-all", _sig("FBB", (), "boolean"))
    put("all-of-all", _sig("FBB", (), "boolean"))
    put("map", _sig("FE", (), None, rest="E", one_bag=True, bag_result=True))

    # C.3.13 Regular-expression-based functions: the value first, then the expression
    for t in _REGEXP_TYPES:
        put(f"{t}-regexp-match", binary(t, "boolean", "string"))

    # C.3.14 Aggregate functions: a bag, then (for most) an optional single default
    for (t, op), (default, returns) in _AGGREGATES.items():
        if default is None:
            put(f"{t}-{op}", _sig("B", (t,), returns))
        else:
            put(f"{t}-{op}", _sig("B", (t,), returns, optional="S", optional_types=(default,)))

    # C.3.15 and C.3.16
    put("x500Name-match", binary("x500Name", "boolean"))
    put("rfc822Name-match", binary("rfc822Name", "boolean", "string"))
    put("access-permitted", binary("anyURI", "boolean", "entity"))

    # XPath Profile C.3.1: each argument is one xpathExpression value
    put("xpath-node-count", unary("xpathExpression", "integer"))
    put("xpath-node-equal", binary("xpathExpression", "boolean"))
    put("xpath-node-match", binary("xpathExpression", "boolean"))

    return {FUNCTION_PREFIX + name: sig for name, sig in sigs.items()}


SIGNATURES: dict[str, Signature] = _build()


def signature(function_id: str | None) -> Signature | None:
    """The signature of a function given by its full identifier, or None if unknown."""
    if not isinstance(function_id, str):
        return None
    return SIGNATURES.get(function_id)


def local_name(function_id: str) -> str:
    """``urn:...:function:string-equal`` → ``string-equal``; anything else unchanged."""
    if function_id.startswith(FUNCTION_PREFIX):
        return function_id[len(FUNCTION_PREFIX):]
    return function_id
