"""Read and write one XML document's element as text, with its namespaces exactly right.

Standard library only, and nothing from the rest of acal-core, so that it can stand alone.

Why not ``xml.etree.ElementTree.canonicalize``: it can write ``xmlns`` twice on one element (an
element that undeclares the default namespace, followed by a sibling with an attribute, back in
the default: ``<r xmlns='urn:d'><a xmlns=''/><b x='1'/></r>``), which no XML parser reads, and
ElementTree forgets the prefixes a document was written with. This module keeps its own small
tree, built from expat with prefixes reported, and writes it by one rule:

- **Namespace declarations.** Every element keeps the in-scope namespaces it had (the XML
  Infoset's [in-scope namespaces]): it declares exactly the bindings that differ from those around
  it, used by a name or not, since a value or text may use a prefix as a qualified name
  (``xsi:type="q:T"``) and no converter can see which do. A binding declared again with the same
  value is dropped; a prefix is a dict key, so no element declares one twice; the default
  namespace is undeclared (``xmlns=""``) where the element has none and its surroundings do.
  Writing an element into another document (``outer``, the bindings around it) needs nothing
  more. XML 1.0 cannot undeclare a prefix, so one bound around the element and not in its scope
  stays bound; the XACML 4.0 writer declares no prefix around a Body.
- **Names** keep the prefix they were written with. An element read from an ElementTree tree,
  which has lost it, takes the default namespace if that is its namespace, else a prefix bound to
  it in its scope.
- **Attributes** are written sorted by namespace and local name; **text** escapes ``&``, ``<``,
  ``>`` and the carriage return; **attribute values** also escape ``"``, tab, line feed and
  carriage return, which attribute-value normalization would otherwise turn into spaces.
  Comments and processing instructions are kept. Empty elements are written with an end tag. No
  XML declaration is written: the text is the element, as a Content Body holds it.
- **Checked.** What ``serialize`` writes is parsed again before it is returned; a result that is
  not well-formed raises :class:`XMLTextError`, never reaches a caller.
"""
from __future__ import annotations

import xml.parsers.expat as expat
from dataclasses import dataclass, field
from typing import Any, Union

XML_NS = "http://www.w3.org/XML/1998/namespace"


class XMLTextError(ValueError):
    """XML text that cannot be read as one document, or a tree that cannot be written."""


@dataclass
class Element:
    uri: str                     # "" for no namespace
    local: str
    prefix: str | None           # as written; None when not known (chosen from the scope)
    scope: dict[str, str]        # the in-scope bindings: prefix ("" for the default) -> URI
    attrs: list[tuple[str, str, str | None, str]] = field(default_factory=list)  # uri, local, prefix, value
    children: list[Node] = field(default_factory=list)


@dataclass
class Text:
    value: str


@dataclass
class Comment:
    value: str


@dataclass
class PI:
    target: str
    data: str


Node = Union[Element, Text, Comment, PI]


# --- Reading -------------------------------------------------------------------------------------

def parse(text: str | bytes) -> Element:
    """The document element of an XML document, with every prefix as written. Anything outside
    the document element (a declaration, comments, processing instructions) is not kept; a
    document type declaration is refused. Bytes are decoded by the document's own declaration."""
    parser = expat.ParserCreate(namespace_separator="\x1f")
    parser.namespace_prefixes = True
    parser.ordered_attributes = True
    stack: list[Element] = []
    root: list[Element] = []
    pending: dict[str, str] = {}

    def split(name: str) -> tuple[str, str, str | None]:
        parts = name.split("\x1f")
        if len(parts) == 1:
            return "", parts[0], None
        if len(parts) == 2:
            return parts[0], parts[1], None
        return parts[0], parts[1], parts[2]

    def start_ns(prefix, uri):
        pending[prefix or ""] = uri or ""

    def start(name, attrs):
        uri, local, prefix = split(name)
        scope = dict(stack[-1].scope if stack else {})
        scope.update(pending)
        pending.clear()
        # Written unprefixed: in the default namespace, or in none.
        element = Element(uri, local, prefix if prefix is not None else "", scope)
        for i in range(0, len(attrs), 2):
            a_uri, a_local, a_prefix = split(attrs[i])
            if a_uri == XML_NS and a_prefix is None:
                a_prefix = "xml"
            element.attrs.append((a_uri, a_local, a_prefix, attrs[i + 1]))
        if stack:
            stack[-1].children.append(element)
        else:
            root.append(element)
        stack.append(element)

    def end(name):
        stack.pop()

    def chars(data):
        if stack:
            children = stack[-1].children
            if children and isinstance(children[-1], Text):
                children[-1].value += data
            else:
                children.append(Text(data))

    def comment(data):
        if stack:
            stack[-1].children.append(Comment(data))

    def pi(target, data):
        if stack:
            stack[-1].children.append(PI(target, data))

    def doctype(*_):
        raise XMLTextError("the XML document has a document type declaration")

    parser.StartNamespaceDeclHandler = start_ns
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    parser.CommentHandler = comment
    parser.ProcessingInstructionHandler = pi
    parser.StartDoctypeDeclHandler = doctype
    try:
        parser.Parse(text, True)
    except expat.ExpatError as exc:
        raise XMLTextError(f"not a well-formed XML document: {exc}") from None
    if not root:
        raise XMLTextError("no document element")
    return root[0]


def from_etree(elem: Any, scopes: dict, inherited: dict[str, str] | None = None) -> Element:
    """An ElementTree element (comments and processing instructions as ElementTree makes them)
    as a tree of this module, *scopes* giving each element's in-scope bindings as they were
    recorded while parsing (prefix "" for the default)."""
    import xml.etree.ElementTree as ET

    def name_of(tag: str) -> tuple[str, str]:
        if tag.startswith("{"):
            uri, local = tag[1:].split("}", 1)
            return uri, local
        return "", tag

    def build(node: Any, parent_scope: dict[str, str]) -> Element:
        scope = dict(scopes.get(node, parent_scope))
        uri, local = name_of(node.tag)
        element = Element(uri, local, None, scope)
        for key, value in node.attrib.items():
            a_uri, a_local = name_of(key)
            element.attrs.append((a_uri, a_local, "xml" if a_uri == XML_NS else None, value))
        if node.text:
            element.children.append(Text(node.text))
        for child in node:
            if child.tag is ET.Comment:
                element.children.append(Comment(child.text or ""))
            elif child.tag is ET.ProcessingInstruction:
                target, _, data = (child.text or "").partition(" ")
                element.children.append(PI(target, data))
            elif isinstance(child.tag, str):
                element.children.append(build(child, scope))
            if child.tail:
                element.children.append(Text(child.tail))
        return element

    return build(elem, dict(inherited or {}))


# --- Writing -------------------------------------------------------------------------------------

def _escape_text(value: str) -> str:
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\r", "&#xD;"))


def _escape_attr(value: str) -> str:
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
            .replace("\t", "&#x9;").replace("\n", "&#xA;").replace("\r", "&#xD;"))


def _element_prefix(element: Element) -> str:
    """The prefix to write *element*'s name with: as written if known, else from its scope."""
    if element.prefix is not None:
        return element.prefix
    if element.scope.get("", "") == element.uri:
        return ""
    for prefix, uri in element.scope.items():
        if prefix and uri == element.uri and prefix != "xml":
            return prefix
    if not element.uri:
        return ""  # in no namespace: written unprefixed, the default undeclared if need be
    raise XMLTextError(f"no prefix is bound to the namespace {element.uri!r} of <{element.local}>")


def _attr_prefix(element: Element, uri: str, prefix: str | None) -> str:
    if not uri:
        return ""
    if uri == XML_NS:
        return "xml"
    if prefix:
        return prefix
    for p, u in element.scope.items():
        if p and u == uri and p != "xml":
            return p
    raise XMLTextError(f"no prefix is bound to the namespace {uri!r} of an attribute of "
                       f"<{element.local}>")


def serialize(element: Element, outer: dict[str, str] | None = None) -> str:
    """*element* as XML text, declaring exactly the bindings it needs where it is written: within a
    document whose bindings around it are *outer* (prefix "" for the default), or on its own."""
    parts: list[str] = []
    stack: list[Any] = [(element, dict(outer or {}))]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            parts.append(item)
            continue
        node, rendered = item
        if isinstance(node, Text):
            parts.append(_escape_text(node.value))
            continue
        if isinstance(node, Comment):
            parts.append(f"<!--{node.value}-->")
            continue
        if isinstance(node, PI):
            parts.append(f"<?{node.target} {node.data}?>" if node.data else f"<?{node.target}?>")
            continue
        prefix = _element_prefix(node)
        # The element's in-scope namespaces, as the source had them (the XML Infoset's
        # [in-scope namespaces]): a value or text may use a prefix as a qualified name, which no
        # converter can see, so every binding in scope is kept, used or not.
        wanted: dict[str, str] = {p: u for p, u in node.scope.items() if p != "xml"}
        wanted.setdefault("", "")  # no default namespace in scope: none
        uses = {prefix: node.uri}
        attrs = []
        for uri, local, a_prefix, value in node.attrs:
            p = _attr_prefix(node, uri, a_prefix)
            if p and p != "xml":
                if uses.get(p, uri) != uri:
                    raise XMLTextError(f"the prefix {p!r} names two namespaces on <{node.local}>")
                uses[p] = uri
            attrs.append((uri, local, p, value))
        for p, uri in uses.items():
            if wanted.get(p, None if p else "") != uri:
                if p == "" and uri == "" or node.prefix is None:
                    wanted[p] = uri  # a name read without its prefix: bound where it is written
                else:
                    raise XMLTextError(f"the prefix {p!r} of <{node.local}> is not bound to "
                                       f"{uri!r} in its scope")
        here = dict(rendered)
        declarations = []
        for p in sorted(wanted):
            if here.get(p, "" if p == "" else None) != wanted[p]:
                if p and not wanted[p]:
                    continue  # XML 1.0 cannot undeclare a prefix
                declarations.append(f' xmlns="{_escape_attr(wanted[p])}"' if p == ""
                                    else f' xmlns:{p}="{_escape_attr(wanted[p])}"')
                here[p] = wanted[p]
        qname = f"{prefix}:{node.local}" if prefix else node.local
        attr_text = "".join(
            f' {(p + ":") if p else ""}{local}="{_escape_attr(value)}"'
            for uri, local, p, value in sorted(attrs, key=lambda a: (a[0], a[1])))
        parts.append(f"<{qname}{''.join(declarations)}{attr_text}>")
        stack.append(f"</{qname}>")
        for child in reversed(node.children):
            stack.append((child, here))
    text = "".join(parts)
    _check(text, outer or {})
    return text


def _check(text: str, outer: dict[str, str]) -> None:
    """Parse *text* as it will be read: inside an element binding *outer*."""
    wrapper = "".join(f' xmlns="{_escape_attr(u)}"' if p == "" else f' xmlns:{p}="{_escape_attr(u)}"'
                      for p, u in sorted(outer.items()) if p != "xml")
    parser = expat.ParserCreate(namespace_separator="\x1f")
    try:
        parser.Parse(f"<w{wrapper}>{text}</w>", True)
    except expat.ExpatError as exc:  # a defect of this module: never written
        raise XMLTextError(f"the XML written is not well-formed ({exc})") from None


def canonical(text: str) -> str:
    """One text for every way of writing the same XML document element: for comparison."""
    return serialize(parse(text))


__all__ = ["Element", "Text", "Comment", "PI", "XMLTextError", "parse", "from_etree", "serialize",
           "canonical"]
