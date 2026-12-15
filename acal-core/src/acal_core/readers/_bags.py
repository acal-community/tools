"""Bridging bags to single-value functions, shared by the readers of foreign languages.

An attribute designator or selector yields a *bag*; the comparison, arithmetic and logical
functions take *single* values. A reader that emits such a function over a designator must
bridge the two explicitly (→ bag-to-single-value-bridging-is-the-readers-job):

| Case | Encoding |
|---|---|
| Neither operand a bag | the function, directly |
| Equality, exactly one bag | ``<type>-is-in(single, bag)`` |
| Two bags, or a non-equality Boolean function against a bag | ``any-of-any(function, a, b)`` |
| A bag passed to a function that is not lifted (named calls, arithmetic, logic) | ``<type>-one-and-only(bag)`` |

``any-of-any`` keeps argument order, so an ordering keeps its orientation. Lifting needs a
Boolean function; a function that returns anything else is reduced instead.

The XACML 4.0 reader never bridges: XACML 4.0 is the hub, read faithfully, and a bag passed to
a single-value function there is the document's own error, for the validator to report.
"""
from __future__ import annotations

from typing import Any, Mapping

from acal_rules.functions import BAG, signature

# A reader's variables, as far as bridging needs them: VariableId -> (is a bag, type name).
Variables = Mapping[str, tuple[bool, "str | None"]]

ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"
_ACAL_DATATYPE = "urn:oasis:names:tc:acal:1.0:data-type:"

# Types with <type>-is-in and <type>-at-least-one-member-of, and those with
# <type>-one-and-only, as the ACAL core identifier set defines them.
IS_IN_TYPES = frozenset({
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
    "rfc822Name",
})
ONE_AND_ONLY_TYPES = IS_IN_TYPES | {"ipAddress", "dnsName"}

def _is_designator_or_selector(key: str) -> bool:
    return key.endswith("AttributeDesignator") or key.endswith("AttributeSelector")


def is_bag_valued(node: Any, variables: Variables | None = None) -> bool:
    """Whether an expression yields a bag rather than a single value.

    An attribute designator or selector always yields a bag. That is the model, not a property
    of how the source declared the attribute, so a comparison against one is bridged even when
    the source language treats the attribute as single-valued. A function's result is a bag
    when its signature says so (``acal_rules.functions``, the validators' own table); a
    ``Select`` or ``Map`` is a bag; a variable is a bag when the reader recorded its
    definition as one in *variables*.
    """
    if not isinstance(node, dict) or len(node) != 1:
        return False
    (key, value), = node.items()
    if _is_designator_or_selector(key) or key in ("Select", "Map"):
        return True
    if key == "Apply" and isinstance(value, dict):
        sig = signature(value.get("FunctionId"))
        return sig is not None and sig.returns == BAG
    if key == "VariableReference" and isinstance(value, dict) and variables:
        return variables.get(value.get("VariableId"), (False, None))[0]
    return False


def datatype_of(node: Any, variables: Variables | None = None) -> str | None:
    """The ACAL type name (`integer`, not its URN) an operand carries, where it says so."""
    if not isinstance(node, dict) or len(node) != 1:
        return None
    (key, value), = node.items()
    if _is_designator_or_selector(key) and isinstance(value, dict):
        dt = value.get("DataType") or _ACAL_DATATYPE + "string"
        return dt[len(_ACAL_DATATYPE):] if dt.startswith(_ACAL_DATATYPE) else None
    if key == "VariableReference" and isinstance(value, dict) and variables:
        return variables.get(value.get("VariableId"), (False, None))[1]
    return None


def lift(function_id: str, datatype: str | None, lhs: Any, rhs: Any, *, equality: bool,
         variables: Variables | None = None) -> dict:
    """Apply a Boolean two-argument function to operands that may be bags."""
    lhs_bag, rhs_bag = is_bag_valued(lhs, variables), is_bag_valued(rhs, variables)
    if not lhs_bag and not rhs_bag:
        return {"Apply": {"FunctionId": function_id, "Argument": [lhs, rhs]}}
    if equality and lhs_bag != rhs_bag and datatype in IS_IN_TYPES:
        single, bag = (rhs, lhs) if lhs_bag else (lhs, rhs)
        return {"Apply": {"FunctionId": f"{ACAL_FN}{datatype}-is-in", "Argument": [single, bag]}}
    return {"Apply": {
        "FunctionId": f"{ACAL_FN}any-of-any",
        "Argument": [{"Function": {"Id": function_id}}, lhs, rhs],
    }}


def reduce(node: Any, datatype: str | None, variables: Variables | None = None) -> Any:
    """A bag reduced to its single value with ``<type>-one-and-only``; anything else as is.

    A bag whose type has no ``one-and-only`` function is returned unchanged: the validator then
    reports it, rather than the reader guessing at a function that does not exist.
    """
    if not is_bag_valued(node, variables):
        return node
    datatype = datatype or datatype_of(node, variables)
    if datatype not in ONE_AND_ONLY_TYPES:
        return node
    return {"Apply": {"FunctionId": f"{ACAL_FN}{datatype}-one-and-only", "Argument": [node]}}


def type_of_function(function_id: str) -> str | None:
    """The type a typed ACAL function operates on (`integer-add` -> `integer`), if any."""
    if not function_id.startswith(ACAL_FN):
        return None
    name = function_id[len(ACAL_FN):]
    for candidate in sorted(ONE_AND_ONLY_TYPES, key=len, reverse=True):
        if name.startswith(candidate + "-"):
            return candidate
    return None
