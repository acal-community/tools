"""acal_core.xmltext writes an XML element with its namespaces exactly right, and XML content keeps
its infoset through every conversion (ACAL Core 7.36: "for XML, the same infoset").

ElementTree's canonicalize can declare xmlns twice on one element, which no parser reads; the
module's own writer declares each binding once, where it is used. The seeded generator below
builds XML documents of the kinds that broke it (nested and undeclared default namespaces,
prefixes rebound at depth, attributes in and out of namespaces, mixed text, comments, processing
instructions, white space characters in attribute values) and takes each through a chain of
conversions; every document is compared with the original by a structural comparison built on
the standard library's parser, independent of the module."""
from __future__ import annotations

import json
import random
import xml.etree.ElementTree as ET

import pytest

from acal_core import xmltext
from acal_core.readers import load
from acal_core.writers import write_to_string

SUBJ = "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
X4 = "urn:oasis:names:tc:xacml:4.0:core:schema"
EXT = {"jacal": "json", "yacal": "yaml", "xacml": "xml"}


def _structure(text: str):
    """The infoset an XML parser reads from *text* (expanded names, attributes, text, comments,
    processing instructions), independent of the module under test."""
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    root = ET.fromstring(text, parser=parser)

    def walk(node):
        if node.tag is ET.Comment:
            return ("comment", node.text, node.tail or "")
        if node.tag is ET.ProcessingInstruction:
            return ("pi", node.text, node.tail or "")
        return ("element", node.tag, tuple(sorted(node.attrib.items())), node.text or "",
                tuple(walk(c) for c in node), node.tail or "")
    return walk(root)


def _prefixed(text: str):
    """Names as written, prefixes included, read by xml.dom.minidom (namespace declarations
    themselves aside: an unused one is not written)."""
    from xml.dom import minidom
    document = minidom.parseString(text.encode("utf-8"))
    document.normalize()

    def walk(node):
        if node.nodeType == node.ELEMENT_NODE:
            attrs = sorted((a.prefix or "", a.namespaceURI or "", a.localName, a.value)
                           for a in node.attributes.values()
                           if a.prefix != "xmlns" and a.name != "xmlns")
            return ("element", node.prefix, node.namespaceURI, node.localName, tuple(attrs),
                    tuple(walk(c) for c in node.childNodes))
        if node.nodeType == node.TEXT_NODE:
            return ("text", node.data)
        if node.nodeType == node.COMMENT_NODE:
            return ("comment", node.data)
        return ("pi", node.target, node.data)
    return walk(document.documentElement)


def _scopes(text: str):
    """Each element's in-scope namespaces, computed from the xmlns attributes minidom reports."""
    from xml.dom import minidom
    document = minidom.parseString(text.encode("utf-8"))

    def walk(node, scope):
        here = dict(scope)
        for a in node.attributes.values():
            if a.name == "xmlns":
                here[""] = a.value
            elif a.prefix == "xmlns":
                here[a.localName] = a.value
        children = tuple(walk(c, here) for c in node.childNodes if c.nodeType == c.ELEMENT_NODE)
        visible = frozenset((p, u) for p, u in here.items() if u)
        return (node.tagName, visible, children)
    return walk(document.documentElement, {})


# --- The module itself ---------------------------------------------------------------------------

def test_each_binding_is_declared_once_where_it_is_used():
    # ElementTree's canonicalize writes b with both xmlns="" and xmlns="urn:d".
    text = "<r xmlns='urn:d'><a xmlns=''/><b x='1'/></r>"
    out = xmltext.serialize(xmltext.parse(text))
    assert out == '<r xmlns="urn:d"><a xmlns=""></a><b x="1"></b></r>'
    assert _structure(out) == _structure(text)


def test_parsed_names_decide_where_xmlns_is_undeclared():
    # An attribute value that reads like a declaration decides nothing.
    root = xmltext.parse("<p:r xmlns:p='urn:p' a=' xmlns=&quot;x&quot;'><d/></p:r>")
    inside = xmltext.serialize(root, outer={"": X4})
    assert inside == '<p:r xmlns="" xmlns:p="urn:p" a=" xmlns=&quot;x&quot;"><d></d></p:r>'


def test_prefixes_attributes_and_characters_are_kept():
    text = ("<x:r xmlns:x='urn:x' xmlns:y='urn:y' y:b='2' a='t&#9;l&#10;c&#13;&amp;&lt;&quot;'>"
            "m&amp;&lt;&gt;&#13;<!-- c --><?pi data?><y:c/></x:r>")
    out = xmltext.serialize(xmltext.parse(text))
    assert out.startswith('<x:r xmlns:x="urn:x" xmlns:y="urn:y" a="t&#x9;l&#xA;c&#xD;&amp;&lt;&quot;" y:b="2">')
    assert _structure(out) == _structure(text)


def test_a_document_type_declaration_is_refused():
    with pytest.raises(xmltext.XMLTextError, match="document type declaration"):
        xmltext.parse("<!DOCTYPE r><r/>")


def test_a_tree_that_cannot_be_written_is_refused():
    element = xmltext.Element("urn:a", "r", "p", {"p": "urn:a"},
                              attrs=[("urn:b", "a", "p", "1")])  # one prefix, two namespaces
    with pytest.raises(xmltext.XMLTextError, match="two namespaces"):
        xmltext.serialize(element)


def test_written_text_is_checked_before_it_is_returned():
    # A name no XML document can have: what would be written is parsed, and refused.
    with pytest.raises(xmltext.XMLTextError, match="not well-formed"):
        xmltext.serialize(xmltext.Element("", "1r", "", {}))


def test_every_binding_in_scope_is_kept_used_or_not():
    # A value may use a prefix as a qualified name; a binding declared again alike is dropped.
    text = "<r xmlns:u='urn:u' xmlns:v='urn:v'><c u:a='1' xmlns:v='urn:v' ref='v:n'/></r>"
    out = xmltext.serialize(xmltext.parse(text))
    assert out == '<r xmlns:u="urn:u" xmlns:v="urn:v"><c ref="v:n" u:a="1"></c></r>'
    assert _scopes(out) == _scopes(text)


# --- Through the converter -----------------------------------------------------------------------

def _jacal(xml_text: str) -> str:
    return json.dumps({"Request": {"RequestEntity": [{"Category": SUBJ, "Content": {
        "MediaType": "application/xml", "Body": xml_text}}]}})


def _step(tmp_path, text: str, src: str, dst: str, n: int) -> str:
    path = tmp_path / f"{n}.{EXT[src]}"
    path.write_text(text, encoding="utf-8")
    return write_to_string(load(str(path), src), dst, source=src)


def _chain(tmp_path, xml_text: str) -> str:
    """JACAL -> XACML 4.0 -> YACAL -> XACML 4.0 -> JACAL; the final Body."""
    text, fmt = _jacal(xml_text), "jacal"
    for n, dst in enumerate(("xacml", "yacal", "xacml", "jacal")):
        text = _step(tmp_path, text, fmt, dst, n)
        if dst == "xacml":
            ET.fromstring(text)  # every XACML 4.0 document written is XML
        fmt = dst
    return json.loads(text)["Request"]["RequestEntity"][0]["Content"]["Body"]


@pytest.mark.parametrize("xml_text", [
    "<r xmlns='urn:d'><a xmlns=''/><b x='1'/></r>",
    "<p:r xmlns:p='urn:p' a=' xmlns=&quot;x&quot;'><d/></p:r>",
    # Prefixes used only in values and text: qualified names a converter cannot see.
    "<r xmlns:q='urn:q'><e ref='q:n'/></r>",
    "<r xmlns:q='urn:q'><e>q:n</e></r>",
    "<r xmlns:xsi='http://www.w3.org/2001/XMLSchema-instance' xmlns:q='urn:q' xsi:type='q:T'/>",
    # A prefix bound again to another namespace below, and back.
    "<r xmlns:q='urn:q'><q:c xmlns:q='urn:q2'><e xmlns:q='urn:q' ref='q:n'/></q:c></r>",
])
def test_the_review_cases_keep_their_infoset_through_a_chain(tmp_path, xml_text):
    back = _chain(tmp_path, xml_text)
    assert _structure(back) == _structure(xml_text)
    assert _prefixed(back) == _prefixed(xml_text)
    assert _scopes(back) == _scopes(xml_text)


def test_a_namespace_declared_outside_the_body_is_declared_in_the_written_text(tmp_path):
    # Core 7.36: "XML text that it writes SHALL declare the namespaces that the source took from
    # outside the child element", whether a name uses them or a value does.
    xml_doc = (f'<Request xmlns="{X4}" xmlns:q="urn:q"><RequestEntity Category="{SUBJ}"><Content>'
               '<Body><r xmlns="" ref="q:n"><q:c/></r></Body></Content></RequestEntity></Request>')
    path = tmp_path / "in.xml"
    path.write_text(xml_doc, encoding="utf-8")
    body = json.loads(write_to_string(load(str(path), "xacml"), "jacal", source="xacml"))[
        "Request"]["RequestEntity"][0]["Content"]["Body"]
    assert body == '<r xmlns:q="urn:q" ref="q:n"><q:c></q:c></r>'
    assert _scopes(body) == ("r", frozenset({("q", "urn:q")}), (("q:c", frozenset({("q", "urn:q")}), ()),))


# --- Random documents ----------------------------------------------------------------------------

_NAMESPACES = ["", "urn:a", "urn:b", "urn:c"]
_PREFIXES = ["a", "b", "p"]
_CHARS = "xyz é<>&\"' \t\n\r]]>"


def _escape_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#13;")


def _escape_attr(s: str) -> str:
    return (_escape_text(s).replace('"', "&quot;").replace("\t", "&#9;").replace("\n", "&#10;"))


def _random_document(rng: random.Random) -> str:
    def text():
        return "".join(rng.choice(_CHARS) for _ in range(rng.randint(0, 6)))

    def element(scope: dict[str, str], depth: int) -> str:
        declared: dict[str, str] = {}
        if rng.random() < 0.4:
            declared[""] = rng.choice(_NAMESPACES)
        for prefix in _PREFIXES:
            if rng.random() < 0.25:
                declared[prefix] = rng.choice(_NAMESPACES[1:])  # a prefix cannot be undeclared
        here = {**scope, **declared}
        bound = [p for p in _PREFIXES if p in here]
        prefix = rng.choice(bound) if bound and rng.random() < 0.5 else ""
        name = f"{prefix}:e{depth}" if prefix else f"e{depth}"
        attrs, seen = [], set()
        for i in range(rng.randint(0, 3)):
            p = rng.choice(bound) if bound and rng.random() < 0.5 else ""
            key = (here[p] if p else "", f"t{i % 2}")
            if key in seen:
                continue
            seen.add(key)
            attrs.append(f' {p + ":" if p else ""}t{i % 2}="{_escape_attr(text())}"')
        decls = "".join(f' xmlns="{u}"' if p == "" else f' xmlns:{p}="{u}"' for p, u in declared.items())
        parts = [_escape_text(text())]
        for _ in range(rng.randint(0, 3) if depth < 4 else 0):
            kind = rng.random()
            if kind < 0.6:
                parts.append(element(here, depth + 1))
            elif kind < 0.8:
                parts.append(f"<!--{text().replace('-', '').replace(chr(13), '')}-->")
            else:
                parts.append(f"<?pi{depth} {text().replace('?', '').replace(chr(13), '')}?>")
            parts.append(_escape_text(text()))
        return f"<{name}{decls}{''.join(attrs)}>{''.join(parts)}</{name}>"

    return element({}, 0)


@pytest.mark.parametrize("seed", range(60))
def test_random_xml_content_keeps_its_infoset_through_a_chain(tmp_path, seed):
    xml_text = _random_document(random.Random(seed))
    original = _structure(xml_text)  # the generator writes XML
    assert _structure(xmltext.serialize(xmltext.parse(xml_text))) == original
    back = _chain(tmp_path, xml_text)
    assert _structure(back) == original
    # Every name keeps the prefix it was written with, through XACML 4.0 and back, and every
    # element its in-scope namespaces.
    assert _prefixed(back) == _prefixed(xml_text)
    assert _scopes(back) == _scopes(xml_text)


def test_a_profile_prefix_does_not_join_the_contents_namespaces(tmp_path):
    # XML 1.0 cannot undeclare a prefix, so the XACML 4.0 writer declares a profile prefix on the
    # element that uses it, never around a Body.
    jacal = json.dumps({"Request": {
        "RequestDefaults": [{"XPathRequestDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath-31/"}}],
        "RequestEntity": [{"Category": SUBJ, "Content": {"MediaType": "application/xml",
                                                         "Body": "<r xmlns:q='urn:q'><e/></r>"}}]}})
    xml_out = _step(tmp_path, jacal, "jacal", "xacml", 0)
    assert '<Request xmlns="urn:oasis:names:tc:xacml:4.0:core:schema">' in xml_out
    body = json.loads(_step(tmp_path, xml_out, "xacml", "jacal", 1))["Request"]["RequestEntity"][0][
        "Content"]["Body"]
    assert _scopes(body) == _scopes("<r xmlns:q='urn:q'><e/></r>")
