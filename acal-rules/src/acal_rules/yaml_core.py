"""The YAML 1.2.2 Core Schema, as far as the model rules need it: how a plain scalar resolves,
and when two mapping keys are the same key.

YAML 1.2.2 Section 3.2.1.1: "The content of a mapping node is an unordered set of key/value
node pairs, with the restriction that each of the keys is unique." Two keys are the same key
when they are the same node value: the same resolved type and the same value, so ``1`` and
``"1"`` are different keys and ``1`` and ``0x1`` are not. yacal-validator reads a YACAL document
by these rules, and the check on YAML content text (``content_rules``) uses the same ones, so a
repeated key is refused alike whether a YAML document is written natively or as text.
"""
from __future__ import annotations

import math
import re
from typing import Any

# YAML 1.2.2 Section 10.3.2, the Core Schema's resolution of a plain scalar, in this order.
NULL = re.compile(r"null|Null|NULL|~|")
TRUE = re.compile(r"true|True|TRUE")
FALSE = re.compile(r"false|False|FALSE")
INT10 = re.compile(r"[-+]?[0-9]+")
INT8 = re.compile(r"0o[0-7]+")
INT16 = re.compile(r"0x[0-9a-fA-F]+")
FLOAT = re.compile(r"[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?")
INF = re.compile(r"[-+]?(\.inf|\.Inf|\.INF)")
NAN = re.compile(r"\.nan|\.NaN|\.NAN")

_CORE = "tag:yaml.org,2002:"
# CPython's own default limit on decimal conversion; converting this many digits is cheap.
_DECIMAL_BY_VALUE = 4300


def key_identity(value: Any) -> tuple:
    """Two mapping keys are the same key when they are the same Core Schema value."""
    if value is None:
        return ("null",)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, int):
        return ("int", int(value))
    if isinstance(value, float):
        return ("float", "nan" if math.isnan(value) else value)
    if isinstance(value, str):
        return ("str", str(value))
    return ("node", id(value))


def _plain_identity(text: str) -> tuple:
    if NULL.fullmatch(text):
        return ("null",)
    if TRUE.fullmatch(text):
        return ("bool", True)
    if FALSE.fullmatch(text):
        return ("bool", False)
    # Integers are compared by value, in any base, in time proportional to their length. Base 8
    # and 16 convert in linear time. A decimal converts in time that grows with the square of
    # its length (the reason for CPython's limit on it), so only a decimal of up to
    # _DECIMAL_BY_VALUE significant digits is converted; a longer one is compared by its sign and
    # its digits without leading zeros. What that leaves out: a decimal key of more digits than
    # that is not recognised as the same key as the same value written in base 8 or 16.
    if INT10.fullmatch(text):
        digits = text.lstrip("+-").lstrip("0") or "0"
        negative = text.startswith("-") and digits != "0"
        if len(digits) <= _DECIMAL_BY_VALUE:
            return ("int", -int(digits) if negative else int(digits))
        return ("long-decimal", negative, digits)
    if INT8.fullmatch(text):
        return ("int", int(text[2:], 8))
    if INT16.fullmatch(text):
        return ("int", int(text[2:], 16))
    if FLOAT.fullmatch(text):
        return key_identity(float(text))
    if INF.fullmatch(text):
        return key_identity(-math.inf if text.startswith("-") else math.inf)
    if NAN.fullmatch(text):
        return key_identity(math.nan)
    return ("str", text)


def scalar_identity(value: str, tag: str | None, plain: bool) -> tuple:
    """The identity of a scalar key node: its text *value*, its explicit *tag* if any, and
    whether it was written as a plain scalar (only a plain scalar is resolved by its text)."""
    if tag in (None, "!") and not plain:
        return ("str", value)
    if tag is None:
        return _plain_identity(value)
    if tag == _CORE + "str" or tag == "!":
        return ("str", value)
    if tag in (_CORE + "int", _CORE + "float", _CORE + "bool", _CORE + "null"):
        resolved = _plain_identity(value)
        kind = tag[len(_CORE):]
        if resolved[0] == kind:
            return resolved
        if kind == "float" and resolved[0] == "int" and INT10.fullmatch(value):
            return key_identity(float(value))
    return ("tagged", tag, value)


def repeated_key(events: list) -> str | None:
    """The text of the first key that a mapping in this event stream repeats, or None.

    Keys that are collections, and aliases, are not compared with one another: each is a
    different key here."""
    from ruamel.yaml import events as ev

    stack: list[dict] = []

    def complete(identity: Any, text: str | None) -> str | None:
        if not stack or stack[-1]["kind"] != "map":
            return None
        top = stack[-1]
        if top["want"] == "key":
            top["want"] = "value"
            if identity in top["seen"]:
                return text
            top["seen"].add(identity)
        else:
            top["want"] = "key"
        return None

    for event in events:
        found = None
        if isinstance(event, ev.ScalarEvent):
            found = complete(scalar_identity(event.value, event.tag, event.style is None),
                             event.value)
        elif isinstance(event, ev.AliasEvent):
            found = complete(object(), None)
        elif isinstance(event, ev.MappingStartEvent):
            stack.append({"kind": "map", "seen": set(), "want": "key"})
        elif isinstance(event, ev.SequenceStartEvent):
            stack.append({"kind": "seq"})
        elif isinstance(event, (ev.MappingEndEvent, ev.SequenceEndEvent)):
            stack.pop()
            found = complete(object(), None)
        if found is not None:
            return found
    return None


__all__ = ["key_identity", "repeated_key", "scalar_identity",
           "NULL", "TRUE", "FALSE", "INT10", "INT8", "INT16", "FLOAT", "INF", "NAN"]
