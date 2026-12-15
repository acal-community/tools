"""Argument signatures of every function the ACAL specifications define.

What is recorded is *cardinality*, not data type: for each argument position, whether the
function takes a single value, a bag of values, or a function (the first argument of a
higher-order function); plus how many arguments it takes and whether it returns a single
value or a bag. That is enough to decide, statically and without evaluating anything,
whether an expression passes a bag where a single value is required or the reverse.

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

    def arity_text(self) -> str:
        low, high = self.min_args, self.max_args
        if high is None:
            return f"{low} or more arguments"
        if low == high:
            return f"{low} argument{'s' if low != 1 else ''}"
        return f"{low} to {high} arguments"


S, B, F, E = SINGLE, BAG, FUNCTION, EITHER

UNARY = Signature((S,))
BINARY = Signature((S, S))
TERNARY = Signature((S, S, S))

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
_AGGREGATES = {
    "string": ("minimum", "maximum"),
    "integer": ("minimum", "maximum", "sum", "average"),
    "double": ("minimum", "maximum", "sum", "average"),
    "dateTime": ("minimum", "maximum"),
    "date": ("minimum", "maximum"),
}


def _build() -> dict[str, Signature]:
    sigs: dict[str, Signature] = {}

    def put(name: str, sig: Signature) -> None:
        if name in sigs:
            raise AssertionError(f"function {name} defined twice")
        sigs[name] = sig

    # C.3.1 Equality predicates
    for t in _EQUALITY_TYPES:
        put(f"{t}-equal", BINARY)
    put("string-equal-ignore-case", BINARY)

    # C.3.2 Arithmetic: add and multiply take two or more
    for t in ("integer", "double"):
        put(f"{t}-add", Signature((S, S), rest=S))
        put(f"{t}-multiply", Signature((S, S), rest=S))
        put(f"{t}-subtract", BINARY)
        put(f"{t}-divide", BINARY)
        put(f"{t}-abs", UNARY)
    put("integer-mod", BINARY)
    put("round", UNARY)
    put("floor", UNARY)

    # C.3.3 and C.3.4 Conversions
    for name in ("string-normalize-space", "string-normalize-to-lower-case",
                 "double-to-integer", "integer-to-double"):
        put(name, UNARY)

    # C.3.5 Logical functions
    put("or", Signature((), rest=S))
    put("and", Signature((), rest=S))
    put("n-of", Signature((S,), rest=S))
    put("not", UNARY)
    put("ternary-if", TERNARY)

    # C.3.6 and C.3.8 Comparisons
    for t in _ORDERED_TYPES:
        for op in ("greater-than", "greater-than-or-equal", "less-than", "less-than-or-equal"):
            put(f"{t}-{op}", BINARY)
    put("time-in-range", TERNARY)

    # C.3.7 Date and time arithmetic
    for name in ("dateTime-add-dayTimeDuration", "dateTime-add-yearMonthDuration",
                 "dateTime-subtract-dayTimeDuration", "dateTime-subtract-yearMonthDuration",
                 "date-add-yearMonthDuration", "date-subtract-yearMonthDuration"):
        put(name, BINARY)

    # C.3.9 String functions
    put("string-concatenate", Signature((S, S), rest=S))
    for t in _STRING_CONVERSION_TYPES:
        put(f"{t}-from-string", UNARY)
        put(f"string-from-{t}", UNARY)
    for t in ("string", "anyURI"):
        put(f"{t}-starts-with", BINARY)
        put(f"{t}-ends-with", BINARY)
        put(f"{t}-contains", BINARY)
        put(f"{t}-substring", TERNARY)

    # C.3.10 Bag functions
    for t in _BAG_BASIC_TYPES:
        put(f"{t}-one-and-only", Signature((B,)))
        put(f"{t}-bag-size", Signature((B,)))
        put(f"{t}-bag", Signature((), rest=S, returns=B))
    for t in _SET_TYPES:
        put(f"{t}-is-in", Signature((S, B)))
    put("is-empty", Signature((B,)))
    put("is-not-empty", Signature((B,)))

    # C.3.11 Set functions
    for t in _SET_TYPES:
        put(f"{t}-intersection", Signature((B, B), returns=B))
        put(f"{t}-at-least-one-member-of", Signature((B, B)))
        put(f"{t}-union", Signature((B, B), rest=B, returns=B))
        put(f"{t}-subset", Signature((B, B)))
        put(f"{t}-set-equals", Signature((B, B)))

    # C.3.12 Higher-order bag functions
    put("any-of", Signature((F, E), rest=E, one_bag=True))
    put("all-of", Signature((F, E), rest=E, one_bag=True))
    put("any-of-any", Signature((F, E), rest=E))
    put("all-of-any", Signature((F, B, B)))
    put("any-of-all", Signature((F, B, B)))
    put("all-of-all", Signature((F, B, B)))
    put("map", Signature((F, E), rest=E, one_bag=True, returns=B))

    # C.3.13 Regular-expression-based functions
    for t in _REGEXP_TYPES:
        put(f"{t}-regexp-match", BINARY)

    # C.3.14 Aggregate functions: a bag, then an optional single default
    for t, ops in _AGGREGATES.items():
        for op in ops:
            put(f"{t}-{op}", Signature((B,), optional=(S,)))

    # C.3.15 and C.3.16
    put("x500Name-match", BINARY)
    put("rfc822Name-match", BINARY)
    put("access-permitted", BINARY)

    # XPath Profile C.3.1: each argument is one xpathExpression value
    put("xpath-node-count", UNARY)
    put("xpath-node-equal", BINARY)
    put("xpath-node-match", BINARY)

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
