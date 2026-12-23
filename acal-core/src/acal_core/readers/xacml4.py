"""XACML 4.0 reader: the exact inverse of the XACML 4.0 writer.

XACML 4.0 is the XML serialization of ACAL 1.0, the hub, so reading it is lossless and
faithful: identifiers are never rewritten, values keep their types, and an element or
attribute the XACML 4.0 schema does not have raises ``XACML4ConformanceError``. Nothing is
dropped.

The reader is driven by the writer's element table (``acal_core.writers.xacml.ELEMENTS``), so
the two directions cannot drift apart: every element one handles, the other handles too. For
each element, its children are matched against the table's slots in schema order; a child that
fits no remaining slot is out of place, and raises.

XACML 2.0 and 3.0 are read by the converter in ``xacml.py``. They are foreign languages whose
constructs are mapped, which the hub reader never has to do.
"""
from __future__ import annotations

import warnings
import xml.etree.ElementTree as ET
from typing import Any

from .._signatures import SCOPES as _SCOPES, argument_types

from ..writers.xacml import (
    DOCUMENT_ROOTS,
    ELEMENTS,
    JSONPATH_NS,
    REPEATED,
    REQUIRED_ATTRIBUTES,
    REQUIRED_CHILDREN,
    XACML4_NS,
    XPATH_NS,
    _PROFILE_ELEMENTS,
)
from .xacml import (
    XACMLInvalidValueError,
    XACML4ConformanceError,
    XACMLUnsupportedFeatureError,
    _literal,
    _xsd_collapse,
)


class UntypedText(str):
    """The text of a <Value> that has no DataType and whose position gives it none the reader
    can see: its type comes from a context checked later (a parameter of a referenced policy or
    shared variable). Its text is a lexical form, not a string value."""

    xml_untyped = True


# Attributes whose XML Schema type collapses whitespace (IdentifierType, xs:anyURI, xs:Name): "its
# value is that collapsed form" (XACML 4.0 Section 5.1.2 on IdentifierType). Id and Value are
# collapsing only on the elements listed; elsewhere they are LocalIdentifierType or
# ShortIdValueType, which keep their text.
_COLLAPSED_ATTRIBUTES = frozenset({
    "AttributeId", "Category", "CombiningAlgId", "ContextSelectorId", "DataType", "FunctionId",
    "XPathVersion", "PolicyId", "Issuer",
})
_COLLAPSED_ID_ELEMENTS = frozenset({
    "PolicyReference", "ApplicablePolicyReference", "Notice", "NoticeExpression", "Function",
    "ShortIdSet", "SharedVariableDefinition", "SharedVariableReference",
})
_COLLAPSED_VALUE_ELEMENTS = frozenset({"StatusCode"})

_DT_STRING = "urn:oasis:names:tc:acal:1.0:data-type:string"
_DT_BOOLEAN = "urn:oasis:names:tc:acal:1.0:data-type:boolean"

_DT_XPATH_EXPRESSION = "urn:oasis:names:tc:acal:1.0:data-type:xpathExpression"
_DT_ENTITY = "urn:oasis:names:tc:acal:1.0:data-type:entity"
# The standard data types with a lexical form (ACAL Annex C.2): their <Value> holds text.
_LEXICAL_DATATYPES = frozenset("urn:oasis:names:tc:acal:1.0:data-type:" + t for t in (
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI", "hexBinary",
    "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name", "rfc822Name",
    "ipAddress", "dnsName",
))
# The XPath profile's structured value: an xpathExpression given by attributes of <Value>.
_XPATH_VALUE_ATTRIBUTES = frozenset({"XPathCategory", "XPath", "XPathVersion"})

# Every element that can stand where an expression is expected.
EXPRESSIONS = frozenset({
    "Value", "Function", "Apply", "AttributeDesignator", "EntityAttributeDesignator",
    "XPathAttributeSelector", "XPathEntityAttributeSelector", "JSONPathAttributeSelector",
    "JSONPathEntityAttributeSelector", "VariableReference", "SharedVariableReference",
    "ForAny", "ForAll", "Map", "Select",
})

# What each "items" slot accepts.
_ITEMS = {
    "CombinerInput": frozenset({"Policy", "Rule", "PolicyReference"}),
    "Argument": EXPRESSIONS | {"NamedArgument"},
    "PolicyDefaults": frozenset({"XPathPolicyDefaults"}),
    "RequestDefaults": frozenset({"XPathRequestDefaults"}),
}

# Attributes that are not strings in the document model.
_BOOLEAN_ATTRIBUTES = frozenset({
    "MustBePresent", "IsObligation", "IsBag", "IncludeInResult", "ReturnPolicyIdList",
    "CombinedDecision",
})
_INTEGER_ATTRIBUTES = frozenset({"MaxDelegationDepth"})

# Elements whose DataType, when absent, is String, so that their values inherit String.
_STRING_DEFAULT_DATATYPE = frozenset({"Attribute", "AttributeAssignment", "RequestAttribute"})

_NAMESPACES = {XACML4_NS, XPATH_NS, JSONPATH_NS}


def _split(tag: str) -> tuple[str, str]:
    if tag.startswith("{"):
        ns, _, local = tag[1:].partition("}")
        return ns, local
    return "", tag


class Reader:
    def __init__(self, in_scope: dict[ET.Element, dict[str, str]], strict: bool = False,
                 for_validation: bool = False) -> None:
        self.for_validation = for_validation
        self.in_scope = in_scope
        self.strict = strict
        # ShortIdSetReferences of the enclosing scope objects, innermost last.
        self._scopes: list[list[str]] = []

    # documents and elements

    def document(self, root: ET.Element) -> dict:
        ns, name = _split(root.tag)
        if ns != XACML4_NS or name not in DOCUMENT_ROOTS:
            raise XACML4ConformanceError(
                f"<{name}> is not an XACML 4.0 document; the document element is one of "
                f"{', '.join(DOCUMENT_ROOTS)}."
            )
        return {name: self.element(root, name)}

    def element(self, elem: ET.Element, name: str) -> dict:
        if name in _SCOPES:
            self._scopes.append([(c.text or "").strip() for c in elem
                                 if isinstance(c.tag, str)
                                 and _split(c.tag)[1] == "ShortIdSetReference"])
            try:
                return self._element(elem, name)
            finally:
                self._scopes.pop()
        return self._element(elem, name)

    def _argument_types(self, elem: ET.Element) -> list[str | None]:
        """The data type each argument of an <Apply> takes, as full URIs (None if open).

        An untyped <Value> takes the expected type from its context (ACAL §7.15): for a
        function argument, the parameter's type (acal_core._signatures).
        """
        children = [c for c in elem if isinstance(c.tag, str)
                    and _split(c.tag)[1] != "Description"]
        applied = (children[0].get("Id")
                   if children and _split(children[0].tag)[1] == "Function" else None)
        return argument_types(elem.get("FunctionId"), applied, len(children),
                              self._scopes[-1] if self._scopes else None)

    def _element(self, elem: ET.Element, name: str) -> dict:
        self._check_namespace(elem, name)
        attrs, slots = ELEMENTS[name]
        out: dict[str, Any] = {}
        for attr, raw in elem.attrib.items():
            if attr not in attrs:
                raise XACML4ConformanceError(
                    f"<{name}> has no attribute {attr!r} in XACML 4.0."
                )
            out[attr] = self._attribute(attr, raw, name)
        if name in ("XPathAttributeSelector", "XPathEntityAttributeSelector"):
            namespaces = self._namespaces(elem, name)
            if namespaces:
                out["Namespaces"] = namespaces
        if not slots:
            self._no_children(elem, name)
            self._required(name, out)
            return out

        children = [c for c in elem if isinstance(c.tag, str)]
        position = 0
        for key, kind in slots:
            taken: list[ET.Element] = []
            while position < len(children) and self._fits(children[position], key, kind):
                taken.append(children[position])
                position += 1
                if kind in ("expr", "wrapped") or (
                    kind in ("obj", "text", "content") and (name, key) not in REPEATED
                ):
                    break
            if taken:
                if kind == "values":
                    out[key] = self._values(elem, name, taken)
                elif name == "Apply" and key == "Argument":
                    out[key] = self._arguments(elem, taken)
                else:
                    out[key] = self._slot(name, key, kind, taken)
        if position < len(children):
            child = _split(children[position].tag)[1]
            raise XACML4ConformanceError(
                f"<{child}> is not part of XACML 4.0 here: in the XACML 4.0 schema, <{name}> has "
                "no such child at this position."
            )
        self._no_text(elem, name)
        self._required(name, out)
        return out

    @staticmethod
    def _required(name: str, out: dict) -> None:
        missing = [a for a in sorted(REQUIRED_ATTRIBUTES.get(name, ())) if a not in out]
        missing += [k for k, _ in ELEMENTS[name][1] if (name, k) in REQUIRED_CHILDREN and k not in out]
        if missing:
            raise XACML4ConformanceError(
                f"<{name}> lacks {', '.join(missing)}, which XACML 4.0 requires."
            )

    def _fits(self, child: ET.Element, key: str, kind: str) -> bool:
        local = _split(child.tag)[1]
        if kind in ("obj", "text", "wrapped", "content"):
            return local == key
        if kind == "values":
            return local == "Value"
        if kind == "expr":
            return local in EXPRESSIONS
        if kind == "items":
            return local in _ITEMS[key]
        raise AssertionError(kind)

    def _slot(self, parent: str, key: str, kind: str, taken: list[ET.Element]) -> Any:
        if kind == "obj":
            values = [self.element(c, key) for c in taken]
        elif kind == "text":
            values = [self._text(c, key) for c in taken]
        elif kind == "content":
            values = [self.content(c) for c in taken]
        elif kind == "wrapped":
            return self._wrapped(taken[0], key)
        elif kind == "expr":
            return self.expression(taken[0])
        elif kind == "items":
            return [self.expression(c) if _split(c.tag)[1] in EXPRESSIONS or _split(c.tag)[1] == "Value"
                    else {_split(c.tag)[1]: self.element(c, _split(c.tag)[1])} for c in taken]
        elif kind == "values":
            raise AssertionError("values are read by _values")
        else:
            raise AssertionError(kind)
        return values if (parent, key) in REPEATED else values[0]

    def _arguments(self, apply_elem: ET.Element, taken: list[ET.Element]) -> list:
        """An <Apply>'s arguments, each untyped <Value> read as the type its position takes."""
        types = self._argument_types(apply_elem)
        out = []
        for i, child in enumerate(taken):
            local = _split(child.tag)[1]
            if local == "Value":
                try:
                    value = self.value(child, inherited=types[i] if i < len(types) else None)
                except XACMLInvalidValueError as exc:
                    raise XACMLInvalidValueError(
                        f"{exc} (argument {i} of {apply_elem.get('FunctionId')}, which takes "
                        f"{(types[i] or '').rsplit(':', 1)[-1] or 'a value'} there)") from exc
                out.append({"Value": value})
            elif local in EXPRESSIONS:
                out.append(self.expression(child))
            else:
                out.append({local: self.element(child, local)})
        return out

    def expression(self, elem: ET.Element) -> dict:
        name = _split(elem.tag)[1]
        if name == "Value":
            return {"Value": self.value(elem, inherited=None)}
        return {name: self.element(elem, name)}

    def _wrapped(self, elem: ET.Element, name: str) -> dict:
        self._check_namespace(elem, name)
        if elem.attrib:
            raise XACML4ConformanceError(f"<{name}> has no attributes in XACML 4.0.")
        children = [c for c in elem if isinstance(c.tag, str)]
        if len(children) != 1 or _split(children[0].tag)[1] not in EXPRESSIONS:
            raise XACML4ConformanceError(f"<{name}> holds exactly one expression in XACML 4.0.")
        self._no_text(elem, name)
        return self.expression(children[0])

    # values

    def value(self, elem: ET.Element, *, inherited: str | None) -> Any:
        """A <Value> in the document model's form (→ readers-keep-every-value-type)."""
        self._check_namespace(elem, "Value")
        unknown = set(elem.attrib) - {"DataType"}
        if unknown and unknown <= _XPATH_VALUE_ATTRIBUTES:
            return self._xpath_value(elem)
        if unknown:
            raise XACML4ConformanceError(f"<Value> has no attribute {sorted(unknown)[0]!r}.")
        data_type = elem.get("DataType")
        if any(isinstance(c.tag, str) for c in elem):
            # Read only for validation: JACAL and YACAL have no form for an entity value yet
            # (their schemas reject one), so a converter keeps refusing it.
            if (data_type or inherited) == _DT_ENTITY and self.for_validation:
                return self._entity_value(elem, data_type)
            effective = data_type or inherited or _DT_STRING
            if effective in _LEXICAL_DATATYPES:
                # "the element content MUST conform to the lexical ... representation defined
                # for that type" (XACML 4.0 5.2.3): a type with a lexical form holds text.
                raise XACML4ConformanceError(
                    f"A <Value> of data type {effective.rsplit(':', 1)[-1]} holds element "
                    "content; its content is the value's lexical form."
                )
            raise XACMLUnsupportedFeatureError(
                "A <Value> with element content (a structured value) is not supported yet."
            )
        text = elem.text or ""
        if data_type is not None:
            return _explicit(text, data_type, keep_typed=self.for_validation)
        if inherited is not None:
            return _literal(text, inherited, inherited=True, collapse=False)
        if self.for_validation:
            return UntypedText(text)
        return _literal(text, _DT_STRING, inherited=False)

    def _entity_value(self, elem: ET.Element, data_type: str | None) -> dict:
        """An entity value: an EntityType object (ACAL 7.47, Annex C.2.5), written in XML as the
        <Value>'s children, an optional <Content> then <Attribute> elements, as PolicyIssuer is.
        An explicit DataType is kept, in the typed form, for the model rules to compare."""
        self._no_text(elem, "Value")
        out: dict[str, Any] = {"DataType": data_type} if data_type is not None else {}
        attributes: list = []
        for child in (c for c in elem if isinstance(c.tag, str)):
            local = _split(child.tag)[1]
            if local == "Content" and "Content" not in out and not attributes:
                out["Content"] = self.content(child)
            elif local == "Attribute":
                attributes.append(self.element(child, "Attribute"))
            else:
                raise XACML4ConformanceError(
                    f"<{local}> is not part of an entity value: an entity holds an optional "
                    "<Content> and then <Attribute> elements."
                )
        if attributes:
            out["Attribute"] = attributes
        return out

    def _xpath_value(self, elem: ET.Element) -> dict:
        """An xpathExpression value: XPathCategory, XPath and an optional XPathVersion as
        attributes, its prefixes resolved from the element's in-scope namespaces. In the
        document model it is an object whose Namespaces carry those bindings."""
        if not {"XPathCategory", "XPath"} <= set(elem.attrib):
            raise XACML4ConformanceError("An xpathExpression <Value> needs XPathCategory and XPath.")
        data_type = elem.get("DataType")
        if data_type is not None and data_type != _DT_XPATH_EXPRESSION:
            raise XACML4ConformanceError(
                f"A <Value> with XPath attributes is an xpathExpression, not {data_type!r}."
            )
        if any(isinstance(c.tag, str) for c in elem) or (elem.text or "").strip():
            raise XACML4ConformanceError("An xpathExpression <Value> has no content.")
        out: dict[str, Any] = {k: elem.get(k) for k in ("XPathCategory", "XPath", "XPathVersion")
                               if elem.get(k) is not None}
        namespaces = self._namespaces(elem, "Value")
        if namespaces:
            out["Namespaces"] = namespaces
        return out

    def _values(self, elem: ET.Element, name: str, taken: list[ET.Element]) -> list:
        data_type = elem.get("DataType") or (_DT_STRING if name in _STRING_DEFAULT_DATATYPE else None)
        return [self.value(v, inherited=data_type or _DT_STRING) for v in taken]

    # Content

    def content(self, elem: ET.Element) -> dict:
        self._check_namespace(elem, "Content")
        out: dict[str, Any] = {}
        for attr, raw in elem.attrib.items():
            if attr not in ("MediaType", "Encoding"):
                raise XACML4ConformanceError(f"<Content> has no attribute {attr!r} in XACML 4.0.")
            out[attr] = raw
        children = [c for c in elem if isinstance(c.tag, str)]
        if len(children) != 1 or _split(children[0].tag) != (XACML4_NS, "Body"):
            raise XACML4ConformanceError("<Content> holds exactly one <Body> in XACML 4.0.")
        body = children[0]
        media = out.get("MediaType", "application/xml").split(";", 1)[0].strip().lower()
        inner = [c for c in body if isinstance(c.tag, str)]
        if "Encoding" in out or not (media in ("application/xml", "text/xml") or media.endswith("+xml")):
            if inner:
                raise XACML4ConformanceError(
                    "<Body> holds character content here (a non-XML media type or an Encoding)."
                )
            text = body.text or ""
            if not self.for_validation:
                # What a validator rejects is never converted: the same check, as each Content
                # is read (ACAL Core 7.36). In validation mode the validator makes it itself.
                from acal_rules.content_rules import content_body_problems
                problems = content_body_problems({**out, "Body": text}, "xacml")
                if problems:
                    raise XACML4ConformanceError(
                        "; ".join(f"<Content> {prop}: {message.rstrip('.')}"
                                  for prop, message in problems) + " (ACAL Core 7.36).")
            # Text stays text: the target's form is given when the document is written
            # (acal_core.content), and "When both forms are text, the converter keeps the text".
            out["Body"] = text
            return out
        if len(inner) != 1 or (body.text or "").strip():
            raise XACML4ConformanceError("<Body> holds exactly one element for XML content.")
        out["Body"] = _canonical_xml(inner[0], self.in_scope)
        return out

    # helpers

    def _attribute(self, attr: str, raw: str, name: str) -> Any:
        if attr in _BOOLEAN_ATTRIBUTES:
            value = raw.strip()
            if value in ("true", "1"):
                return True
            if value in ("false", "0"):
                return False
            raise XACML4ConformanceError(f"<{name}> {attr}={raw!r} is not a boolean.")
        if attr in _INTEGER_ATTRIBUTES:
            try:
                return int(raw.strip())
            except ValueError:
                raise XACML4ConformanceError(f"<{name}> {attr}={raw!r} is not an integer.") from None
        if (attr in _COLLAPSED_ATTRIBUTES
                or (attr == "Id" and name in _COLLAPSED_ID_ELEMENTS)
                or (attr == "Value" and name in _COLLAPSED_VALUE_ELEMENTS)):
            return _xsd_collapse(raw)
        return raw

    def _text(self, elem: ET.Element, name: str) -> str:
        self._check_namespace(elem, name)
        if elem.attrib or any(isinstance(c.tag, str) for c in elem):
            raise XACML4ConformanceError(f"<{name}> holds text only in XACML 4.0.")
        return elem.text or ""

    def _check_namespace(self, elem: ET.Element, name: str) -> None:
        ns, local = _split(elem.tag)
        expected = _PROFILE_ELEMENTS.get(name, XACML4_NS)
        if local != name or ns != expected:
            raise XACML4ConformanceError(
                f"<{local}> in namespace {ns or '(none)'!r} is not part of XACML 4.0 here."
            )

    def _no_children(self, elem: ET.Element, name: str) -> None:
        for child in elem:
            if isinstance(child.tag, str):
                raise XACML4ConformanceError(
                    f"<{_split(child.tag)[1]}> is not part of XACML 4.0 here: <{name}> has no "
                    "child elements."
                )
        self._no_text(elem, name)

    @staticmethod
    def _no_text(elem: ET.Element, name: str) -> None:
        if (elem.text or "").strip() or any((c.tail or "").strip() for c in elem):
            raise XACML4ConformanceError(f"<{name}> has no text content in XACML 4.0.")

    def _namespaces(self, elem: ET.Element, name: str) -> dict | None:
        """The prefixed bindings in scope at an XPath selector
        (→ xacml-selectors-carry-their-in-scope-namespaces)."""
        scope = self.in_scope.get(elem, {})
        default = scope.get("")
        if default is not None and default != XACML4_NS:
            msg = (
                f"The <{name}> element has the default namespace {default!r} in scope. It is not "
                "carried into the selector's Namespaces, so any unprefixed name in its Path "
                f"({elem.get('Path')!r}) selects elements in no namespace."
            )
            if self.strict:
                raise XACMLUnsupportedFeatureError(msg)
            warnings.warn(msg, UserWarning, stacklevel=2)
        bindings = {p: u for p, u in scope.items() if p and p != "xml"}
        return dict(sorted(bindings.items())) or None


def _explicit(text: str, data_type: str, keep_typed: bool = False) -> Any:
    """A <Value> whose own DataType attribute says its type.

    The explicit DataType is kept, in the typed form, because the model rules compare it: with
    a parent's DataType, with a parameter's, with what an iterant must be. Boolean and String,
    which the document model never writes in the typed form, are bare, except when reading for
    validation (*keep_typed*): there the typed form keeps the fact that the type was stated, so
    a String or Boolean stated where another type is expected is reported as the disagreement
    of data types it is (ACAL 7.15 rule 3), not as a bare value of the wrong form.
    """
    value = _literal(text, data_type, inherited=False, collapse=False)
    if data_type in (_DT_STRING, _DT_BOOLEAN):
        return {"DataType": data_type, "Value": text} if keep_typed else value
    if isinstance(value, dict):
        return value
    lexical = text  # Integer, the only other type _literal can return bare
    return {"DataType": data_type, "Value": lexical}


def _canonical_xml(elem: ET.Element, in_scope: dict[ET.Element, dict[str, str]]) -> str:
    """An embedded XML document as canonical XML text, its original prefixes kept.

    ElementTree forgets the prefixes a document was written with, so the subtree is
    re-serialized from the bindings recorded while parsing, then canonicalized: two Bodies
    holding the same XML document give the same text.
    """
    scope = in_scope.get(elem, {})

    def prefixed(tag: str, element_scope: dict[str, str]) -> str:
        ns, local = _split(tag)
        if not ns:
            return local
        if ns == "http://www.w3.org/XML/1998/namespace":
            return f"xml:{local}"  # bound in every document, never declared (XML Namespaces 3)
        for prefix, uri in element_scope.items():
            if uri == ns and prefix != "xml":
                return f"{prefix}:{local}" if prefix else local
        raise XACML4ConformanceError(f"<Body> content uses namespace {ns!r} with no prefix in scope.")

    def write(node: ET.Element, parts: list[str], declare: dict[str, str]) -> None:
        node_scope = in_scope.get(node, scope)
        # A binding first declared below the root is declared where it comes into scope.
        attrs = "".join(
            f' {"xmlns" if not p else "xmlns:" + p}="{_esc_attr(u)}"' for p, u in sorted(declare.items())
        )
        for key, value in node.attrib.items():
            name = prefixed(key, node_scope) if key.startswith("{") else key
            attrs += f' {name}="{_esc_attr(value)}"'
        tag = prefixed(node.tag, node_scope)
        parts.append(f"<{tag}{attrs}>")
        parts.append(_esc_text(node.text or ""))
        for child in node:
            if child.tag is ET.Comment:
                parts.append(f"<!--{child.text or ''}-->")
            elif child.tag is ET.ProcessingInstruction:
                parts.append(f"<?{child.text or ''}?>")
            elif isinstance(child.tag, str):
                child_scope = in_scope.get(child, node_scope)
                write(child, parts, {p: u for p, u in child_scope.items()
                                     if p != "xml" and node_scope.get(p) != u})
            parts.append(_esc_text(child.tail or ""))
        parts.append(f"</{tag}>")

    parts: list[str] = []
    write(elem, parts, {p: u for p, u in scope.items() if p != "xml"})
    # Comments and processing instructions are part of the content's infoset (ACAL Core 7.36).
    return ET.canonicalize("".join(parts), strip_text=False, with_comments=True)


def _esc_text(text: str) -> str:
    # A carriage return is written as a character reference: the text is parsed again, and a raw
    # one would be read as a line feed (XML 1.0 2.11), changing the content's infoset.
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#13;")


def _esc_attr(text: str) -> str:
    # A line feed, tab or carriage return in an attribute value is written as a character
    # reference: written raw, attribute-value normalization would turn it into a space.
    return (_esc_text(text).replace('"', "&quot;")
            .replace("\n", "&#10;").replace("\r", "&#13;").replace("\t", "&#9;"))
