"""How a bare value may be written for a data type, shared by the model rules.

A bare (untyped) value takes its data type from its context. The serializations give
Boolean, Integer and Double values their own native form, so a bare value of another form
cannot denote one of them, and a native Boolean or number cannot denote anything else.
"""
from __future__ import annotations

from typing import Any

DATATYPE_PREFIX = "urn:oasis:names:tc:acal:1.0:data-type:"
DT_STRING, DT_BOOLEAN, DT_INTEGER, DT_DOUBLE = (
    DATATYPE_PREFIX + "string", DATATYPE_PREFIX + "boolean",
    DATATYPE_PREFIX + "integer", DATATYPE_PREFIX + "double",
)
STANDARD_DATATYPES = frozenset(DATATYPE_PREFIX + t for t in (
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
    "rfc822Name", "ipAddress", "dnsName", "xpathExpression",
))


# Data types whose values a structured object (a mapping with no typed-form DataType) can never
# denote: those with a lexical form. A structured value is identified by its DataType, never
# from its content (JACAL 5.2.2.2, YACAL 5.4.5).
_LEXICAL_STANDARD = STANDARD_DATATYPES - {DATATYPE_PREFIX + "xpathExpression"}


def bare_value_contradiction(value: Any, data_type: str,
                             serialization: str | None = None) -> str | None:
    """Why a bare *value* cannot denote a value of *data_type* (a full URI), or None.

    Only clear contradictions are reported:

    - A bare boolean is always a Boolean.
    - A bare number is an Integer or a Double (or a value of an extension numeric type). In
      YACAL a float scalar never represents an integer (5.4.4.5), and an octal or hexadecimal
      integer scalar SHALL NOT be used under the standard Double (5.4.4.3). In JACAL a number
      with a zero fractional part is an integer (5.2.2.1 item 2); one with a fractional part is not.
    - A bare string can be the lexical form of any type except Boolean, Integer and Double,
      which have their own native form; and it must be in the lexical space of the type
      (YACAL 5.4.4.4 item 2; JACAL 5.2.2.1 item 5; ACAL Annex C.2.6). Untyped XML text is a
      lexical form of whatever type it takes, Boolean, Integer and Double included.
    - A structured object without a DataType of its own cannot denote a value of a type that
      has a lexical form.

    *serialization* is "yacal", "jacal" or "xacml" where the representation matters.
    """
    from .lexical import lexical_problem

    if isinstance(value, bool):
        return None if data_type == DT_BOOLEAN else "a boolean"
    if isinstance(value, int):
        if data_type == DT_DOUBLE and getattr(value, "yaml_base", 10) != 10:
            return "an octal or hexadecimal integer scalar"
        if data_type in (DT_INTEGER, DT_DOUBLE) or data_type not in STANDARD_DATATYPES:
            return None
        return "a number"
    if isinstance(value, float):
        if data_type == DT_INTEGER:
            if serialization == "yacal":
                return "a float scalar"
            return None if value.is_integer() else "a number with a fractional part"
        if data_type == DT_DOUBLE or data_type not in STANDARD_DATATYPES:
            return None
        return "a number"
    if isinstance(value, str):
        if data_type == DATATYPE_PREFIX + "xpathExpression":
            # An xpathExpression value is the structured XPathExpressionValueType (XPath
            # Profile 5.3.5); a string has no XPathCategory.
            return "a string"
        if data_type == DATATYPE_PREFIX + "entity":
            # "Values of this data type are objects of the EntityType object type" (C.2.5).
            return "a string" if value.strip() or not getattr(value, "xml_untyped", False) \
                else "an empty value"
        if getattr(value, "xml_untyped", False):
            problem = lexical_problem(value, data_type)
            return f"text outside the lexical space of {data_type.rsplit(':', 1)[-1]}" if problem else None
        if data_type in (DT_BOOLEAN, DT_INTEGER, DT_DOUBLE):
            return "a string"
        if lexical_problem(value, data_type):
            return f"a string outside the lexical space of {data_type.rsplit(':', 1)[-1]}"
        return None
    if isinstance(value, dict) and "DataType" not in value and data_type in _LEXICAL_STANDARD:
        return "a structured value"
    return None
