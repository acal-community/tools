"""XACML 4.0 writer: the document model (the JACAL shape) as XACML 4.0 XML.

XACML 4.0 is the XML serialization of ACAL 1.0, so this is serialization between hub forms,
not export: it is lossless, and anything it cannot represent faithfully raises
``XACMLWriterError`` instead of being dropped.

The document model's keys are XML element names, with a few exceptions this writer resolves:

- scalar properties become attributes;
- ``Description``, ``StatusMessage``, ``ShortIdSetReference`` and ``RequestEntityReference``
  become text elements;
- ``Condition`` and ``Target`` become elements holding one expression;
- the JSON-only wrappers ``CombinerInput``, ``Argument``, ``Expression``, ``Domain``,
  ``Iterant``, ``PolicyDefaults`` and ``RequestDefaults`` disappear: their contents become
  the element's own children;
- values become ``<Value>`` elements, with a ``DataType`` wherever the model's form says
  what the type is (see :func:`_value_element`).

Children are written in the order the XACML 4.0 schema's sequences require. An XPath
selector's ``Namespaces`` become ``xmlns:`` declarations on the selector, and the writer's
own profile prefixes are chosen so that they never collide with a prefix the document binds.

The output is checked against the published XACML 4.0 schemas by the tests, through
xacml-validator; the schemas are the oracle, not part of this module.
"""
from __future__ import annotations

import math
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any, TextIO

from .._signatures import CORE_SET, SCOPES, argument_types
from .. import xmltext
from ..content import json_text, xml_outside_element

XACML4_NS = "urn:oasis:names:tc:xacml:4.0:core:schema"
XPATH_NS = "urn:oasis:names:tc:xacml:4.0:xpath:schema"
JSONPATH_NS = "urn:oasis:names:tc:xacml:4.0:jsonpath:schema"

_DT = "urn:oasis:names:tc:acal:1.0:data-type:"
_DT_BOOLEAN, _DT_INTEGER, _DT_DOUBLE = _DT + "boolean", _DT + "integer", _DT + "double"

DOCUMENT_ROOTS = ("Policy", "Bundle", "Request", "Response", "ShortIdSet",
                  "SharedVariableDefinition")


class XACMLWriterError(ValueError):
    """The document cannot be written as XACML 4.0 without losing or inventing something."""


# --- the element table ------------------------------------------------------------------------
#
# For each element: its attributes, then its children in schema order as (key, kind):
#   obj        an element of that name, from an object (a list repeats it)
#   text       an element of that name holding text (a list repeats it)
#   wrapped    an element of that name holding one expression (Condition, Target)
#   expr       one expression, written as the element's own child (no wrapper element)
#   items      a list of one-key objects, each written as the element's own child
#   values     a list of values that take the parent's DataType, each a <Value>
#   content    a Content element (a list repeats it)

_E = dict[str, tuple[tuple[str, ...], tuple[tuple[str, str], ...]]]

ELEMENTS: _E = {
    "Policy": (("PolicyId", "Version", "CombiningAlgId", "MaxDelegationDepth"), (
        ("ShortIdSetReference", "text"), ("Description", "text"), ("Metadata", "obj"),
        ("PolicyIssuer", "obj"),
        ("PolicyDefaults", "items"), ("Parameter", "obj"), ("VariableDefinition", "obj"),
        ("Target", "wrapped"), ("CombinerInput", "items"), ("NoticeExpression", "obj"),
    )),
    "Rule": (("Id", "Effect"), (
        ("Description", "text"), ("VariableDefinition", "obj"), ("Condition", "wrapped"),
        ("NoticeExpression", "obj"),
    )),
    "PolicyIssuer": ((), (("Content", "content"), ("Attribute", "obj"))),
    # The unadopted Metadata proposal's XML form (docs/proposals/metadata/xsd.fragment.xsd):
    # Attribute children only; Content is refused (→ provenance-rides-a-metadata-property-
    # behind-an-opt-in-flag). Output that carries it is valid only with that proposal applied.
    "Metadata": ((), (("Attribute", "obj"),)),
    "Attribute": (("AttributeId", "Issuer", "DataType"), (("Value", "values"),)),
    "Parameter": (("Name", "DataType", "IsBag"), (("Description", "text"), ("Expression", "expr"))),
    "VariableDefinition": (("VariableId",), (("Expression", "expr"),)),
    "NoticeExpression": (("Id", "IsObligation", "AppliesTo"), (
        ("Condition", "wrapped"), ("AttributeAssignmentExpression", "obj"),
    )),
    "AttributeAssignmentExpression": (("AttributeId", "Category", "Issuer"), (("Expression", "expr"),)),
    "PolicyReference": (("Id", "Version"), (("Argument", "items"),)),
    "SharedVariableReference": (("Id", "Version"), (("Argument", "items"),)),
    "NamedArgument": (("Name",), (("Expression", "expr"),)),
    "Apply": (("FunctionId",), (("Description", "text"), ("Argument", "items"))),
    "AttributeDesignator": (("AttributeId", "DataType", "Issuer", "MustBePresent", "Category"), ()),
    "EntityAttributeDesignator": (("AttributeId", "DataType", "Issuer", "MustBePresent"), (
        ("Expression", "expr"),
    )),
    "XPathAttributeSelector": (("Path", "DataType", "MustBePresent", "Category", "ContextSelectorId"), ()),
    "XPathEntityAttributeSelector": (("Path", "DataType", "MustBePresent", "ContextSelectorId"), (
        ("Expression", "expr"),
    )),
    "JSONPathAttributeSelector": (("Path", "DataType", "MustBePresent", "Category"), ()),
    "JSONPathEntityAttributeSelector": (("Path", "DataType", "MustBePresent"), (("Expression", "expr"),)),
    "VariableReference": (("VariableId",), ()),
    "Function": (("Id",), ()),
    "ForAny": (("VariableId",), (("Domain", "expr"), ("Iterant", "expr"))),
    "ForAll": (("VariableId",), (("Domain", "expr"), ("Iterant", "expr"))),
    "Map": (("VariableId",), (("Domain", "expr"), ("Iterant", "expr"))),
    "Select": (("VariableId",), (("Domain", "expr"), ("Iterant", "expr"))),
    "Bundle": ((), (
        ("Metadata", "obj"), ("ShortIdSet", "obj"), ("SharedVariableDefinition", "obj"), ("Policy", "obj"),
        ("PolicyReference", "obj"),
    )),
    "SharedVariableDefinition": (("Id", "Version"), (
        ("Description", "text"), ("ShortIdSetReference", "text"), ("Parameter", "obj"),
        ("Expression", "expr"),
    )),
    "ShortIdSet": (("Id",), (("ShortIdSetReference", "text"), ("ShortId", "obj"))),
    "ShortId": (("Name", "Value"), ()),
    "Request": (("ReturnPolicyIdList", "CombinedDecision"), (
        ("ShortIdSetReference", "text"), ("RequestDefaults", "items"), ("RequestEntity", "obj"),
        ("MultiRequests", "obj"),
    )),
    "RequestEntity": (("Category", "Id"), (("Content", "content"), ("RequestAttribute", "obj"))),
    "RequestAttribute": (("AttributeId", "Issuer", "DataType", "IncludeInResult"), (("Value", "values"),)),
    "MultiRequests": ((), (("RequestReference", "obj"),)),
    "RequestReference": ((), (("RequestEntityReference", "text"),)),
    "XPathPolicyDefaults": (("XPathVersion",), ()),
    "XPathRequestDefaults": (("XPathVersion",), ()),
    "Response": ((), (("ShortIdSetReference", "text"), ("Result", "obj"))),
    "Result": (("Decision",), (
        ("Status", "obj"), ("Notice", "obj"), ("ResultEntity", "obj"),
        ("ApplicablePolicyReference", "obj"),
    )),
    "Status": ((), (("StatusCode", "obj"), ("StatusMessage", "text"), ("StatusDetail", "obj"))),
    "StatusCode": (("Value",), (("StatusCode", "obj"),)),
    "StatusDetail": ((), (("MissingAttributeDetail", "obj"), ("Content", "content"))),
    "MissingAttributeDetail": (("Category", "AttributeId", "DataType", "Issuer"), (("Value", "values"),)),
    "Notice": (("Id", "IsObligation"), (("AttributeAssignment", "obj"),)),
    "AttributeAssignment": (("AttributeId", "Issuer", "DataType", "Category"), (("Value", "values"),)),
    "ResultEntity": (("Category", "Id"), (("Attribute", "obj"),)),
    "ApplicablePolicyReference": (("Id", "Version"), ()),
}

# Children that repeat (maxOccurs > 1 in the schema): JSON arrays in the document model. Every
# other child is a single value. "items" and "values" children are always arrays.
REPEATED: frozenset[tuple[str, str]] = frozenset({
    ("Policy", "ShortIdSetReference"), ("Policy", "Parameter"), ("Policy", "VariableDefinition"),
    ("Policy", "NoticeExpression"), ("Rule", "VariableDefinition"), ("Rule", "NoticeExpression"),
    ("PolicyIssuer", "Attribute"), ("Metadata", "Attribute"),
    ("NoticeExpression", "AttributeAssignmentExpression"),
    ("Bundle", "ShortIdSet"), ("Bundle", "SharedVariableDefinition"), ("Bundle", "Policy"),
    ("SharedVariableDefinition", "ShortIdSetReference"), ("SharedVariableDefinition", "Parameter"),
    ("ShortIdSet", "ShortIdSetReference"), ("ShortIdSet", "ShortId"),
    ("Request", "ShortIdSetReference"), ("Request", "RequestEntity"),
    ("RequestEntity", "RequestAttribute"), ("MultiRequests", "RequestReference"),
    ("RequestReference", "RequestEntityReference"), ("Response", "ShortIdSetReference"),
    ("Response", "Result"), ("Result", "Notice"), ("Result", "ResultEntity"),
    ("Result", "ApplicablePolicyReference"), ("StatusDetail", "MissingAttributeDetail"),
    ("StatusDetail", "Content"), ("Notice", "AttributeAssignment"), ("ResultEntity", "Attribute"),
})

# Elements of the profile namespaces; everything else is in the core namespace.
_PROFILE_ELEMENTS = {
    "XPathAttributeSelector": XPATH_NS, "XPathEntityAttributeSelector": XPATH_NS,
    "XPathPolicyDefaults": XPATH_NS, "XPathRequestDefaults": XPATH_NS,
    "JSONPathAttributeSelector": JSONPATH_NS, "JSONPathEntityAttributeSelector": JSONPATH_NS,
}
# Keys an element carries that are neither attributes nor children in the table.
_EXTRA_KEYS = {"XPathAttributeSelector": {"Namespaces"}, "XPathEntityAttributeSelector": {"Namespaces"}}
# Required attributes and children, from the schema (use="required"; minOccurs >= 1). The
# writer refuses an object that lacks one, and the reader a document that does.
REQUIRED_ATTRIBUTES: dict[str, frozenset[str]] = {name: frozenset(attrs) for name, attrs in {
    "ApplicablePolicyReference": ("Id", "Version"), "Apply": ("FunctionId",),
    "Attribute": ("AttributeId",), "AttributeAssignment": ("AttributeId",),
    "AttributeAssignmentExpression": ("AttributeId",),
    "AttributeDesignator": ("AttributeId", "Category"), "EntityAttributeDesignator": ("AttributeId",),
    "ForAll": ("VariableId",), "ForAny": ("VariableId",), "Map": ("VariableId",),
    "Select": ("VariableId",), "Function": ("Id",),
    "MissingAttributeDetail": ("AttributeId", "DataType"), "NamedArgument": ("Name",),
    "Notice": ("Id",), "NoticeExpression": ("Id",), "Parameter": ("Name",),
    "Policy": ("PolicyId", "Version", "CombiningAlgId"), "PolicyReference": ("Id",),
    "RequestAttribute": ("AttributeId",), "RequestEntity": ("Category",), "Result": ("Decision",),
    "ResultEntity": ("Category",), "Rule": ("Id", "Effect"),
    "SharedVariableDefinition": ("Id", "Version"), "SharedVariableReference": ("Id",),
    "ShortId": ("Name", "Value"), "ShortIdSet": ("Id",), "StatusCode": ("Value",),
    "VariableDefinition": ("VariableId",), "VariableReference": ("VariableId",),
    "JSONPathAttributeSelector": ("Path", "Category"), "JSONPathEntityAttributeSelector": ("Path",),
    "XPathAttributeSelector": ("Path", "Category"), "XPathEntityAttributeSelector": ("Path",),
    "XPathPolicyDefaults": ("XPathVersion",), "XPathRequestDefaults": ("XPathVersion",),
}.items()}
REQUIRED_CHILDREN: frozenset[tuple[str, str]] = frozenset({
    ("Attribute", "Value"), ("AttributeAssignment", "Value"), ("RequestAttribute", "Value"),
    ("AttributeAssignmentExpression", "Expression"), ("EntityAttributeDesignator", "Expression"),
    ("XPathEntityAttributeSelector", "Expression"), ("JSONPathEntityAttributeSelector", "Expression"),
    ("ForAll", "Domain"), ("ForAll", "Iterant"), ("ForAny", "Domain"), ("ForAny", "Iterant"),
    ("Map", "Domain"), ("Map", "Iterant"), ("Select", "Domain"), ("Select", "Iterant"),
    ("MultiRequests", "RequestReference"), ("NamedArgument", "Expression"),
    ("Request", "RequestEntity"), ("RequestReference", "RequestEntityReference"),
    ("Response", "Result"), ("ResultEntity", "Attribute"), ("SharedVariableDefinition", "Expression"),
    ("Status", "StatusCode"), ("VariableDefinition", "Expression"), ("Metadata", "Attribute"),
})

# Keys the document model may carry that XACML 4.0 has no place for.
_NO_XML_FORM: dict[str, str] = {}


# --- a minimal XML tree, so namespace declarations stay under this module's control -----------

class _Node:
    __slots__ = ("ns", "name", "attrs", "children", "text", "raw")

    def __init__(self, ns: str, name: str) -> None:
        self.ns = ns
        self.name = name
        self.attrs: list[tuple[str, str]] = []
        self.children: list[_Node] = []
        self.text: str | None = None
        self.raw: str | None = None  # already-serialized XML content (a Content body)


# XML 1.0's Char production: what XML text can carry at all.
_NOT_XML_CHAR = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _carriable(text: str) -> str:
    """*text*, if XML can carry every character of it; otherwise refused, naming the character,
    rather than written as a document no XML processor will read."""
    bad = _NOT_XML_CHAR.search(text)
    if bad:
        cp = ord(bad.group())
        kind = "a lone surrogate" if 0xD800 <= cp <= 0xDFFF else "a character"
        raise XACMLWriterError(
            f"The text {text[:40]!r} holds U+{cp:04X}, {kind} XML cannot carry, so it has no "
            "XACML 4.0 form.")
    return text


def _escape_text(text: str) -> str:
    # A carriage return is written as a character reference: written raw, an XML processor reads
    # it as a line feed (XML 1.0 2.11), which changes the value (ACAL Core 7.36: "a character
    # that the carrier would alter is written with the carrier's escape").
    return (_carriable(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\r", "&#13;"))


def _escape_attr(text: str) -> str:
    return (_escape_text(text).replace('"', "&quot;")
            .replace("\n", "&#10;").replace("\t", "&#9;"))


def _scalar(value: Any, where: str) -> str:
    """An attribute or text value in its XML lexical form."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise XACMLWriterError(f"{where}: {value!r} is not a finite number")
        return repr(value)
    if isinstance(value, str):
        return value
    raise XACMLWriterError(f"{where}: expected a scalar value, got {type(value).__name__}")


class _Writer:
    def __init__(self, document: dict) -> None:
        # ShortIdSetReferences of the enclosing scope objects, innermost last.
        self._scopes: list[list[str]] = []
        # The policies and shared variable definitions in this document that a reference can
        # select (ACAL 8.13: not nested ones), for their parameters' data types.
        self._definitions = _referenceable(document)
        bindings = _bindings(document)
        self.prefixes = {
            XACML4_NS: "",
            XPATH_NS: _profile_prefix("xp", XPATH_NS, bindings),
            JSONPATH_NS: _profile_prefix("jp", JSONPATH_NS, bindings),
        }

    # elements

    def element(self, name: str, obj: Any, where: str) -> _Node:
        if name in SCOPES and isinstance(obj, dict):
            refs = obj.get("ShortIdSetReference")
            self._scopes.append(list(refs) if isinstance(refs, list) else [])
            try:
                return self._element(name, obj, where)
            finally:
                self._scopes.pop()
        return self._element(name, obj, where)

    def _arguments(self, apply_: dict, arguments: list, where: str) -> list[_Node]:
        """An Apply's arguments; a bare string where the argument takes Integer, Double or
        Boolean gets DataType String written.

        In the document model a bare string cannot denote an Integer, Double or Boolean, so
        there it is a String literal. In XML an untyped <Value> takes its argument's type
        (ACAL §7.15), so without the DataType it would be read back as the number or Boolean.
        """
        first = arguments[0] if arguments else None
        applied = (first.get("Function") or {}).get("Id") \
            if isinstance(first, dict) and isinstance(first.get("Function"), dict) else None
        types = argument_types(apply_.get("FunctionId"), applied, len(arguments),
                               self._scopes[-1] if self._scopes else None)
        nodes = []
        for i, item in enumerate(arguments):
            node = self.one_key(item, f"{where}[{i}]")
            if (isinstance(item, dict) and set(item) == {"Value"} and isinstance(item["Value"], str)
                    and types[i] in (_DT_INTEGER, _DT_DOUBLE, _DT_BOOLEAN)):
                node.attrs.insert(0, ("DataType", _DT + "string"))
            _as_inherited_double(item, node, types[i])
            nodes.append(node)
        return nodes

    def _reference_arguments(self, name: str, ref: dict, arguments: list, where: str) -> list[_Node]:
        """A PolicyReference's or SharedVariableReference's arguments. Each takes its parameter's
        data type (ACAL 7.11, 7.26), known when the referenced definition is in this document."""
        params = self._parameters(name, ref)
        nodes = []
        for i, item in enumerate(arguments):
            node = self.one_key(item, f"{where}[{i}]")
            if isinstance(item, dict) and isinstance(item.get("NamedArgument"), dict):
                named = item["NamedArgument"]
                expected = params.get(named.get("Name")) if params is not None else None
                expression_nodes = [c for c in node.children if c.name != "Description"]
                if expression_nodes:
                    _as_inherited_double(named.get("Expression"), expression_nodes[-1], expected)
            elif params is not None:
                _as_inherited_double(item, node, params.get(i))
            nodes.append(node)
        return nodes

    def _parameters(self, name: str, ref: dict) -> dict | None:
        """The data type of each parameter of the definition *ref* selects, by position and by
        name; None when no definition in this document is selected."""
        from acal_rules.expressions import _Checker

        kind = "policies" if name == "PolicyReference" else "shared"
        key = "PolicyId" if kind == "policies" else "Id"
        candidates = [d for d in self._definitions[kind] if d.get(key) == ref.get("Id")]
        if not candidates:
            return None
        chosen, _ = _Checker._select(candidates, ref.get("Version"), "the reference")
        if chosen is None:
            return None
        types: dict = {}
        for i, param in enumerate(chosen.get("Parameter") or []):
            if isinstance(param, dict):
                declared = _full_type(param.get("DataType") or _DT + "string", self._scopes)
                types[i] = declared
                types[param.get("Name")] = declared
        return types

    def _element(self, name: str, obj: Any, where: str) -> _Node:
        if name not in ELEMENTS:
            raise XACMLWriterError(f"{where}: <{name}> is not an XACML 4.0 element this writer knows")
        if not isinstance(obj, dict):
            raise XACMLWriterError(f"{where}: <{name}> must be an object")
        attrs, children = ELEMENTS[name]
        known = set(attrs) | {key for key, _ in children} | _EXTRA_KEYS.get(name, set())
        for key in obj:
            if key in _NO_XML_FORM:
                raise XACMLWriterError(f"{where}.{key}: {_NO_XML_FORM[key]}")
            if key not in known:
                raise XACMLWriterError(f"{where}: <{name}> has no property {key!r} in XACML 4.0")

        missing = [a for a in sorted(REQUIRED_ATTRIBUTES.get(name, ())) if obj.get(a) is None]
        missing += [k for k, _ in children if (name, k) in REQUIRED_CHILDREN and not obj.get(k)]
        if missing:
            raise XACMLWriterError(f"{where}: <{name}> requires {', '.join(missing)}")
        node = _Node(_PROFILE_ELEMENTS.get(name, XACML4_NS), name)
        for attr in attrs:
            if obj.get(attr) is not None:
                node.attrs.append((attr, _scalar(obj[attr], f"{where}.{attr}")))
        if "Namespaces" in obj:
            node.attrs.extend(self.namespace_declarations(obj["Namespaces"], f"{where}.Namespaces"))
        for key, kind in children:
            if obj.get(key) is not None and kind == "values":
                if not isinstance(obj[key], list):
                    raise XACMLWriterError(f"{where}.{key}: must be an array")
                declared = obj.get("DataType") or _DT + "string"
                node.children.extend(
                    self.declared_value(item, declared, f"{where}.{key}[{i}]")
                    for i, item in enumerate(obj[key])
                )
                continue
            if obj.get(key) is not None:
                value = obj[key]
                if kind in ("obj", "text", "content"):
                    repeated = (name, key) in REPEATED
                    if repeated != isinstance(value, list):
                        shape = "an array" if repeated else "a single value"
                        raise XACMLWriterError(f"{where}.{key}: must be {shape}")
                elif kind in ("items", "values") and not isinstance(value, list):
                    raise XACMLWriterError(f"{where}.{key}: must be an array")
                if name == "Apply" and key == "Argument":
                    node.children.extend(self._arguments(obj, value, f"{where}.{key}"))
                    continue
                if name in ("PolicyReference", "SharedVariableReference") and key == "Argument":
                    node.children.extend(
                        self._reference_arguments(name, obj, value, f"{where}.{key}"))
                    continue
                if name == "Parameter" and key == "Expression":
                    # A default value takes its parameter's data type (ACAL 7.6).
                    expr_node = self.expression(value, f"{where}.{key}")
                    declared = _full_type(obj.get("DataType") or _DT + "string", self._scopes)
                    _as_inherited_double(value, expr_node, declared)
                    node.children.append(expr_node)
                    continue
                node.children.extend(self.children(key, kind, value, f"{where}.{key}"))
        return node

    def children(self, key: str, kind: str, value: Any, where: str) -> list[_Node]:
        items = value if isinstance(value, list) else [value]
        if kind == "obj":
            return [self.element(key, item, f"{where}[{i}]") for i, item in enumerate(items)]
        if kind == "text":
            out = []
            for i, item in enumerate(items):
                node = _Node(XACML4_NS, key)
                node.text = _scalar(item, f"{where}[{i}]")
                out.append(node)
            return out
        if kind == "wrapped":
            node = _Node(XACML4_NS, key)
            node.children.append(self.expression(value, where))
            return [node]
        if kind == "expr":
            return [self.expression(value, where)]
        if kind == "items":
            return [self.one_key(item, f"{where}[{i}]") for i, item in enumerate(items)]
        if kind == "values":
            raise AssertionError("values are written in element(), with their parent's DataType")
        if kind == "content":
            return [self.content(item, f"{where}[{i}]") for i, item in enumerate(items)]
        raise AssertionError(kind)

    def one_key(self, item: Any, where: str) -> _Node:
        if not isinstance(item, dict) or len(item) != 1:
            raise XACMLWriterError(f"{where}: expected an object with exactly one key")
        ((name, value),) = item.items()
        if name == "Value":
            return self.expression(item, where)
        return self.element(name, value, f"{where}.{name}")

    def expression(self, expr: Any, where: str) -> _Node:
        if not isinstance(expr, dict) or len(expr) != 1:
            raise XACMLWriterError(f"{where}: an expression is an object with exactly one key")
        ((name, value),) = expr.items()
        if name == "Value":
            return self.value(value, f"{where}.Value", inherited=False)
        return self.element(name, value, f"{where}.{name}")

    def declared_value(self, value: Any, declared: str, where: str) -> _Node:
        """A value under a parent that declares its DataType.

        A bare value that cannot denote that type (a string under Integer, a boolean under
        String) is a defect of the document-model form that XML cannot express: in XML every
        value is text, so writing it would silently turn the defect into a valid value.
        It is refused instead.
        """
        if not isinstance(value, dict):
            contradiction = _bare_contradiction(value, declared)
            if contradiction:
                raise XACMLWriterError(
                    f"{where}: {contradiction} ({value!r}) cannot denote a value of DataType "
                    f"{declared!r}; XML cannot carry that defect, so it is not written"
                )
        return self.value(value, where, inherited=True)

    def value(self, value: Any, where: str, *, inherited: bool) -> _Node:
        if isinstance(value, dict) and "XPath" in value:
            return self.xpath_value(value, where)
        return _value_element(value, where, inherited=inherited)

    def xpath_value(self, value: dict, where: str) -> _Node:
        """The XPath profile's xpathExpression value: attributes of <Value>, its Namespaces as
        xmlns declarations. Its type is implied, so no DataType is written."""
        unknown = set(value) - {"XPathCategory", "XPath", "XPathVersion", "Namespaces"}
        if unknown:
            raise XACMLWriterError(f"{where}: an xpathExpression value has no {sorted(unknown)[0]!r}")
        if not {"XPathCategory", "XPath"} <= set(value):
            raise XACMLWriterError(f"{where}: an xpathExpression value needs XPathCategory and XPath")
        node = _Node(XACML4_NS, "Value")
        for attr in ("XPathCategory", "XPath", "XPathVersion"):
            if value.get(attr) is not None:
                node.attrs.append((attr, _scalar(value[attr], f"{where}.{attr}")))
        if "Namespaces" in value:
            node.attrs.extend(self.namespace_declarations(value["Namespaces"], f"{where}.Namespaces"))
        return node

    def content(self, obj: Any, where: str) -> _Node:
        if not isinstance(obj, dict):
            raise XACMLWriterError(f"{where}: Content must be an object")
        unknown = set(obj) - {"MediaType", "Encoding", "Body"}
        if unknown:
            raise XACMLWriterError(f"{where}: Content has no property {sorted(unknown)[0]!r}")
        node = _Node(XACML4_NS, "Content")
        for attr in ("MediaType", "Encoding"):
            if obj.get(attr) is not None:
                node.attrs.append((attr, _scalar(obj[attr], f"{where}.{attr}")))
        body = _Node(XACML4_NS, "Body")
        media = obj.get("MediaType", "application/xml")
        raw = obj.get("Body")
        if obj.get("Encoding") is not None or not _is_xml_media(media):
            # Base64 data, or a JSON/YAML text: character content.
            if isinstance(raw, (dict, list)):
                body.text = json_text(raw)
            elif raw is not None:
                body.text = _scalar(raw, f"{where}.Body")
        else:
            if not isinstance(raw, str):
                raise XACMLWriterError(f"{where}.Body: XML content must be the document as text")
            try:
                outside = xml_outside_element(raw)
                if outside:
                    # The Body holds the one child element; the converter writes such a document
                    # in base64 (acal_core.content).
                    raise XACMLWriterError(
                        f"{where}.Body: the XML document has {outside} outside its document "
                        "element, which a Body's child element cannot hold")
                # Written by acal_core.xmltext, inside this document's default namespace: every
                # prefix kept, each binding declared where it is needed and nowhere twice, and
                # xmlns="" exactly where a name of the content would otherwise join XACML 4.0's
                # namespace. Comments and processing instructions inside it are kept.
                body.raw = xmltext.serialize(xmltext.parse(raw), outer={"": XACML4_NS})
            except (ET.ParseError, xmltext.XMLTextError) as exc:
                raise XACMLWriterError(f"{where}.Body: {exc}") from None
        node.children.append(body)
        return node

    def namespace_declarations(self, namespaces: Any, where: str) -> list[tuple[str, str]]:
        if not isinstance(namespaces, dict):
            raise XACMLWriterError(f"{where}: Namespaces must map prefixes to namespace names")
        out = []
        for prefix, uri in namespaces.items():
            if prefix in ("xml", "xmlns") or not prefix:
                raise XACMLWriterError(f"{where}: {prefix!r} cannot be declared as a prefix")
            uri = _scalar(uri, f"{where}.{prefix}")
            # Declared here even when it is a profile prefix: the root declares none of those.
            out.append((f"xmlns:{prefix}", uri))
        return out

    # serialization

    def serialize(self, root: _Node) -> str:
        # The root declares only the default namespace. A profile prefix is declared on the
        # topmost element that uses it, never above a Body: XML 1.0 cannot undeclare a prefix,
        # and one declared around a Body would join its content's in-scope namespaces.
        root.attrs = [("xmlns", XACML4_NS)] + root.attrs
        lines = ['<?xml version="1.0" encoding="UTF-8"?>']
        self._write(root, 0, lines, frozenset())
        return "\n".join(lines) + "\n"

    def _tag(self, node: _Node) -> str:
        prefix = self.prefixes[node.ns]
        return f"{prefix}:{node.name}" if prefix else node.name

    def _write(self, node: _Node, depth: int, lines: list[str], declared: frozenset) -> None:
        pad = "  " * depth
        tag = self._tag(node)
        node_attrs = list(node.attrs)
        if node.ns in (XPATH_NS, JSONPATH_NS) and node.ns not in declared:
            declaration = (f"xmlns:{self.prefixes[node.ns]}", node.ns)
            if declaration not in node_attrs:  # an XPath Namespaces binding may already say it
                node_attrs.insert(0, declaration)
            declared = declared | {node.ns}
        attrs = "".join(f' {k}="{_escape_attr(v)}"' for k, v in node_attrs)
        if node.raw is not None:
            lines.append(f"{pad}<{tag}{attrs}>{node.raw}</{tag}>")
        elif node.children:
            lines.append(f"{pad}<{tag}{attrs}>")
            for child in node.children:
                self._write(child, depth + 1, lines, declared)
            lines.append(f"{pad}</{tag}>")
        elif node.text is not None:
            lines.append(f"{pad}<{tag}{attrs}>{_escape_text(node.text)}</{tag}>")
        else:
            lines.append(f"{pad}<{tag}{attrs}/>")


_STANDARD_DATATYPES = frozenset(_DT + t for t in (
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
    "rfc822Name", "ipAddress", "dnsName", "xpathExpression",
))
_STANDARD_NAMES = frozenset(t[len(_DT):] for t in _STANDARD_DATATYPES)


def _bare_contradiction(value: Any, declared: str) -> str | None:
    """What a bare value is, when it cannot denote a value of the declared DataType.

    The same rule the validators apply (value-representation-matches-datatype): a boolean only
    under Boolean; a number only under Integer, Double or a non-standard type; a string under
    anything but Boolean, Integer and Double.
    """
    if isinstance(value, bool):
        return None if declared == _DT_BOOLEAN else "a boolean"
    if isinstance(value, (int, float)):
        return None if declared in (_DT_INTEGER, _DT_DOUBLE) or declared not in _STANDARD_DATATYPES \
            else "a number"
    if isinstance(value, str) and declared in (_DT_BOOLEAN, _DT_INTEGER, _DT_DOUBLE):
        return "a string"
    return None


def _value_element(value: Any, where: str, *, inherited: bool) -> _Node:
    """A value as <Value>.

    The typed form {"DataType", "Value"} writes both. A bare value under a parent that
    declares the DataType (*inherited*) is written as text alone. A bare value in an
    expression has its type in its form: a boolean, an integer or a non-integral number gets
    the Boolean, Integer or Double DataType, and a string is a String, the default.
    """
    node = _Node(XACML4_NS, "Value")
    if isinstance(value, dict):
        if set(value) != {"DataType", "Value"}:
            raise XACMLWriterError(
                f"{where}: a structured value ({', '.join(sorted(value))}) is not supported by "
                "this writer"
            )
        node.attrs.append(("DataType", _scalar(value["DataType"], f"{where}.DataType")))
        node.text = _scalar(value["Value"], f"{where}.Value")
        return node
    if not inherited and not isinstance(value, str):
        if isinstance(value, bool):
            node.attrs.append(("DataType", _DT_BOOLEAN))
        elif isinstance(value, int):
            node.attrs.append(("DataType", _DT_INTEGER))
        elif isinstance(value, float):
            node.attrs.append(("DataType", _DT_DOUBLE))
    node.text = _scalar(value, where)
    return node


def _as_inherited_double(expr: Any, node: _Node, expected: str | None) -> None:
    """A bare integer whose inherited data type is double is a double (JACAL 5.2.2.1 item 3), so
    its <Value> is written with the Double DataType, not the Integer one its form alone gives."""
    if expected != _DT_DOUBLE or not (isinstance(expr, dict) and set(expr) == {"Value"}):
        return
    value = expr["Value"]
    if isinstance(value, int) and not isinstance(value, bool):
        node.attrs = [(k, _DT_DOUBLE if k == "DataType" else v) for k, v in node.attrs]


def _full_type(identifier: Any, scopes: list[list[str]]) -> str | None:
    """A DataType as a full URI where it can be told without a short identifier set: written in
    full, or the core set's own name for a standard type where the scope references that set."""
    if not isinstance(identifier, str):
        return None
    if identifier.startswith(_DT):
        return identifier
    refs = scopes[-1] if scopes else []
    name = identifier[1:-1] if identifier.startswith("{") and identifier.endswith("}") else identifier
    if CORE_SET in refs and name in _STANDARD_NAMES:
        return _DT + name
    return None


def _referenceable(document: dict) -> dict[str, list[dict]]:
    """The top-level policies and shared variable definitions of a document (a reference cannot
    select a nested policy, ACAL 8.13)."""
    out: dict[str, list[dict]] = {"policies": [], "shared": []}
    for key, value in document.items():
        if key == "Policy" and isinstance(value, dict):
            out["policies"].append(value)
        elif key == "SharedVariableDefinition" and isinstance(value, dict):
            out["shared"].append(value)
        elif key == "Bundle" and isinstance(value, dict):
            out["policies"].extend(p for p in value.get("Policy") or [] if isinstance(p, dict))
            out["shared"].extend(d for d in value.get("SharedVariableDefinition") or []
                                 if isinstance(d, dict))
    return out


def _is_xml_media(media: str) -> bool:
    media = media.split(";", 1)[0].strip().lower()
    return media in ("application/xml", "text/xml") or media.endswith("+xml")


def _walk(node: _Node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _bindings(node: Any, found: dict[str, set[str]] | None = None) -> dict[str, set[str]]:
    """Every prefix any selector's Namespaces binds, with the namespace names it binds."""
    found = {} if found is None else found
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "Namespaces" and isinstance(value, dict):
                for prefix, uri in value.items():
                    found.setdefault(prefix, set()).add(uri)
            else:
                _bindings(value, found)
    elif isinstance(node, list):
        for item in node:
            _bindings(item, found)
    return found


def _profile_prefix(preferred: str, namespace: str, bindings: dict[str, set[str]]) -> str:
    """A prefix for a profile namespace that no selector binds to anything else.

    A prefix the document already binds to this very namespace is reused, so that writing a
    document, reading it back and writing it again gives the same XML.
    """
    for prefix, uris in bindings.items():
        if uris == {namespace}:
            return prefix
    candidate, n = preferred, 1
    while candidate in bindings:
        candidate, n = f"{preferred}{n}", n + 1
    return candidate


def to_string(document: dict) -> str:
    """The document as an XACML 4.0 XML text."""
    if not isinstance(document, dict):
        raise XACMLWriterError("a document is an object with one top-level key")
    keys = [k for k in document if k != "$schema"]  # JACAL's schema marker has no XML form
    if len(keys) != 1 or keys[0] not in DOCUMENT_ROOTS:
        raise XACMLWriterError(
            f"a document has exactly one of {', '.join(DOCUMENT_ROOTS)} at the top level; got "
            f"{', '.join(keys) or 'none'}"
        )
    writer = _Writer(document)
    root = writer.element(keys[0], document[keys[0]], keys[0])
    return writer.serialize(root)


def dump(data: dict, stream: TextIO | None = None) -> None:
    (stream or sys.stdout).write(to_string(data))
