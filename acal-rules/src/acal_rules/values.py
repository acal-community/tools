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


def bare_value_contradiction(value: Any, data_type: str) -> str | None:
    """Why a bare *value* cannot denote a value of *data_type* (a full URI), or None.

    Only clear contradictions are reported. A bare boolean is always a Boolean; a bare number
    is an Integer or a Double (or a value of an extension numeric type); a bare string can be
    the lexical form of any type except the three that have their own native form.
    """
    if isinstance(value, bool):
        return None if data_type == DT_BOOLEAN else "a boolean"
    if isinstance(value, (int, float)):
        if data_type in (DT_INTEGER, DT_DOUBLE) or data_type not in STANDARD_DATATYPES:
            return None
        return "a number"
    if isinstance(value, str):
        if data_type in (DT_BOOLEAN, DT_INTEGER, DT_DOUBLE):
            return "a string"
        return None
    return None
