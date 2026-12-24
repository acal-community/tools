"""Compare ACAL documents by meaning, not by form.

The three hub serializations write one document differently: a value may be bare or typed, a
default may be written or left out, XML adds namespace bindings of its own. ``normalize`` maps a
document in the document model to a canonical form in which two documents that mean the same
thing are equal. It is used to check that converting between hub serializations is lossless.
"""
from __future__ import annotations

from typing import Any

from acal_rules import json_text

XPATH_NS = "urn:oasis:names:tc:xacml:4.0:xpath:schema"
JSONPATH_NS = "urn:oasis:names:tc:xacml:4.0:jsonpath:schema"
DT = "urn:oasis:names:tc:acal:1.0:data-type:"

# Properties whose absence means this value.
_DEFAULTS = {
    ("MustBePresent", False), ("IsObligation", False), ("IsBag", False),
    ("IncludeInResult", False), ("ReturnPolicyIdList", False), ("CombinedDecision", False),
    ("MediaType", "application/xml"),
}
# Objects whose DataType defaults to String.
_STRING_DEFAULT_DATATYPE = {"Attribute", "AttributeAssignment", "RequestAttribute", "Parameter"}
_VALUE_ARRAY_PARENTS = {"Attribute", "AttributeAssignment", "RequestAttribute",
                        "MissingAttributeDetail"}


def _canonical_value(value, inherited: str | None):
    """(DataType, value) for a value in any form the document model permits."""
    if isinstance(value, dict) and set(value) == {"DataType", "Value"}:
        dt, raw = value["DataType"], value["Value"]
    elif isinstance(value, bool):
        dt, raw = DT + "boolean", value
    elif isinstance(value, int):
        dt, raw = (inherited if inherited == DT + "double" else DT + "integer"), value
    elif isinstance(value, float):
        dt, raw = DT + "double", value
    else:
        dt, raw = inherited or DT + "string", value
    if dt == DT + "double":
        # Infinity and not-a-number compare by their lexical form, however written: YACAL
        # writes them as the floats .inf, -.inf and .nan, JACAL and XACML as INF, -INF, NaN.
        number = float({"INF": "inf", "+INF": "inf", "-INF": "-inf", "NaN": "nan"}.get(
            str(raw), raw))
        if number != number:
            return (dt, "NaN")
        if number in (float("inf"), float("-inf")):
            return (dt, "INF" if number > 0 else "-INF")
        return (dt, number)
    if dt == DT + "integer":
        return (dt, int(raw))
    if dt == DT + "boolean":
        return (dt, raw if isinstance(raw, bool) else str(raw) in ("true", "1"))
    return (dt, str(raw))


def _json_by_value(node: Any) -> Any:
    """JSON data with every number as its exact Decimal value (ACAL Core 7.36)."""
    from decimal import Decimal
    if isinstance(node, dict):
        return {k: _json_by_value(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_json_by_value(v) for v in node]
    if isinstance(node, json_text.JsonNumber):
        return Decimal(str.__str__(node))
    if isinstance(node, (int, float)) and not isinstance(node, bool):
        return Decimal(repr(node))
    return node


def _canonical_body(content: dict):
    """A Content's Body by content (ACAL Core 7.36): JSON as data with exact numbers, YAML as its
    node graph, XML canonical with its comments (formatting and prefixes aside)."""
    from .content import yaml_graph

    body = content.get("Body")
    media = str(content.get("MediaType", "application/xml")).split(";")[0].strip().lower()
    if "Encoding" in content or body is None:
        return body
    if media == "application/json" or media.endswith("+json"):
        if isinstance(body, str):
            body = json_text.loads(body, parse_float=json_text.JsonNumber,
                                   parse_int=json_text.JsonNumber)
        return _json_by_value(body)
    if media == "application/yaml" and isinstance(body, str):
        graph = yaml_graph(str.__str__(body))
        return ("yaml", graph) if graph is not None else body
    if isinstance(body, str) and (media in ("application/xml", "text/xml") or media.endswith("+xml")):
        from .xmltext import XMLTextError, canonical
        try:
            return canonical(body.strip())
        except XMLTextError:
            return body
    return body


def normalize(node: Any, key: str | None = None) -> Any:
    """*node* in canonical form (see the module docstring)."""
    if isinstance(node, dict) and key == "Content":
        node = {**node, "Body": _canonical_body(node)}
    if isinstance(node, list):
        return [normalize(item, key) for item in node]
    if not isinstance(node, dict):
        return node
    if set(node) == {"Value"} and isinstance(node["Value"], dict) and "XPath" in node["Value"]:
        # An xpathExpression value: its Namespaces normalize like a selector's.
        return {"Value": normalize(node["Value"], "Value")}
    if set(node) == {"Value"} and not isinstance(node["Value"], list):
        return {"Value": _canonical_value(node["Value"], None)}
    out = {}
    for k, v in node.items():
        if isinstance(v, (str, bool)) and (k, v) in _DEFAULTS:
            continue
        if k == "DataType" and v == DT + "string" and key in _STRING_DEFAULT_DATATYPE:
            continue
        if k == "Namespaces" and isinstance(v, dict):
            v = {p: u for p, u in v.items() if u not in (XPATH_NS, JSONPATH_NS)}
            if not v:
                continue
        if k == "Value" and key in _VALUE_ARRAY_PARENTS and isinstance(v, list):
            out[k] = [_canonical_value(item, node.get("DataType")) for item in v]
            continue
        out[k] = normalize(v, k)
    return out
