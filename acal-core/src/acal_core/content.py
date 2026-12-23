"""A Content Body in the form its target representation takes (ACAL Core 7.36).

For the three media types ACAL defines, each representation has one form of a Body:

| Media type | JACAL | YACAL | XACML 4.0 |
| --- | --- | --- | --- |
| application/json | the JSON object or array | its JSON text | its JSON text |
| application/yaml | its YAML text | the YAML mapping or sequence | its YAML text |
| application/xml | its XML text | its XML text | the child element of Body |

and with ``Encoding`` ``base64`` a string of Base64 data in every one. "A converter that moves a
Body to another representation SHALL keep base64 as base64, and otherwise SHALL write the
target's form from the table above, or base64 where that form cannot hold the document ... When
both forms are text, the converter keeps the text. When one form is native, the other holds the
same data: for JSON, objects with the same names and the same values in any order, arrays with the
same items in order, strings with the same code points, numbers with the same exact value; for
YAML, the same node graph; for XML, the same infoset."

In the document model a Body keeps its source form: a dict or list for native JSON (numbers as
:class:`JsonNumber`, their exact text), :class:`NativeYaml` for a native YAML Body (its node graph
as YAML text, never constructed, so no scalar changes), and a plain str for every text form.
:func:`prepare` gives each Body its target's form:

- text to text keeps the text;
- native JSON written as text keeps every number's exact text; JSON text read as native keeps it;
- YAML is moved as its node graph (composed and serialized, never constructed); YAML text whose
  document has an explicit tag, an anchor or an alias becomes base64 in YACAL, whose native Body
  cannot hold them;
- JSON or YAML text holding a character XML cannot carry (U+FFFE, U+FFFF, a surrogate, a control
  character other than tab, line feed and carriage return) becomes base64 in XACML 4.0; native
  JSON is written with those characters escaped instead;
- XML text with a document type declaration, or a comment or processing instruction outside its
  document element, becomes base64 in XACML 4.0, whose Body holds only the one child element;
- base64 stays base64.

The effective media type is the stated ``MediaType``, or the source representation's default:
application/json in JACAL, application/yaml in YACAL, application/xml in XACML 4.0. A stated
``MediaType`` is always kept; an omitted one is stated when the source's default is not the
target's. A media type other than these three is a profile's to define: a string Body is carried
as it is, a native one as the same data between JACAL and YACAL, and refused for XACML 4.0, whose
Body holds only an element or text.
"""
from __future__ import annotations

import base64
import io
import re
import xml.etree.ElementTree as ET
from typing import Any

from acal_rules.json_text import JsonNumber, dumps as json_dumps, loads as json_loads

DEFAULT_MEDIA = {"jacal": "application/json", "yacal": "application/yaml",
                 "xacml": "application/xml"}
JSON, YAML, XML = "application/json", "application/yaml", "application/xml"


class NativeYaml(str):
    """A native YAML Body (YACAL), held as the YAML text of its node graph: composed and
    serialized, never constructed, so every scalar keeps its text."""

    __slots__ = ()


class ContentFormError(ValueError):
    """A Body that the target representation cannot hold in any form."""


def media_of(content: dict, representation: str | None) -> str | None:
    """The effective media type of *content*: its MediaType, else *representation*'s default;
    lower case, without parameters."""
    raw = content.get("MediaType")
    if raw is None:
        return DEFAULT_MEDIA.get(representation or "")
    return str(raw).split(";", 1)[0].strip().lower()


# --- JSON ----------------------------------------------------------------------------------------

def json_native(text: str) -> Any:
    """JSON text as native data, every number kept as its exact text."""
    return json_loads(text, parse_float=JsonNumber, parse_int=JsonNumber)


def json_text(data: Any) -> str:
    """Native JSON data as JSON text: exact numbers, and nothing XML cannot carry."""
    return json_dumps(data, ensure_ascii=False)


# --- YAML ----------------------------------------------------------------------------------------

def _yaml():
    from ruamel.yaml import YAML
    yaml = YAML()
    yaml.width = 2 ** 31 - 1  # never fold: a folded line can change a scalar
    return yaml


def scalar_value(node: Any) -> str:
    """A scalar node's value. ruamel's round-trip scanner marks the fold points of a folded
    scalar with "\\a" in the node's value; its constructor removes them, and so does this."""
    return node.value.replace("\a", "") if node.style == ">" else node.value


def yaml_text_of_node(node: Any) -> str:
    """The YAML text of a composed node graph, without constructing it. A folded scalar is written
    double-quoted: the same value, where writing it back folded can lose a line break or fail."""
    from ruamel.yaml.nodes import MappingNode, ScalarNode, SequenceNode
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, ScalarNode):
            if current.style == ">":
                current.value = scalar_value(current)
                current.style = '"'
        elif isinstance(current, MappingNode):
            stack.extend(n for pair in current.value for n in pair)
        elif isinstance(current, SequenceNode):
            stack.extend(current.value)
    out = io.StringIO()
    _yaml().serialize(node, out)
    text = out.getvalue()
    return text[:-4] if text.endswith("...\n") else text


def compose_yaml(text: str) -> Any:
    return _yaml().compose(io.StringIO(text))


def yaml_graph(text: str) -> Any:
    """The node graph of a YAML text, for comparison: each node's kind, tag and (for a scalar)
    value, never constructed; styles and comments are not part of it."""
    from ruamel.yaml.nodes import MappingNode, SequenceNode

    def walk(node: Any) -> Any:
        if isinstance(node, MappingNode):
            return ("map", node.tag, tuple((walk(k), walk(v)) for k, v in node.value))
        if isinstance(node, SequenceNode):
            return ("seq", node.tag, tuple(walk(v) for v in node.value))
        return ("scalar", node.tag, scalar_value(node))

    root = compose_yaml(text)
    return None if root is None else walk(root)


def yaml_presentation(text: str) -> str | None:
    """What a YAML text has that a native YACAL Body cannot hold (an explicit tag, an anchor,
    an alias), or None."""
    from ruamel.yaml import events as ev
    for event in _yaml().parse(io.StringIO(text)):
        if isinstance(event, ev.AliasEvent):
            return "an alias"
        if getattr(event, "anchor", None):
            return "an anchor"
        if isinstance(event, (ev.ScalarEvent, ev.MappingStartEvent, ev.SequenceStartEvent)):
            if event.tag is not None:
                return "an explicit tag"
    return None


# --- XML -----------------------------------------------------------------------------------------

# XML 1.0's Char production: what XML text can carry.
_NOT_XML_CHAR = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _has_doctype(text: str) -> bool:
    """Whether the XML text's prolog holds a document type declaration: one pass over the
    prolog's comments, processing instructions and white space, never backtracking."""
    i, n = 0, len(text)
    while i < n:
        if text[i].isspace():
            i += 1
        elif text.startswith("<!--", i):
            end = text.find("-->", i + 4)
            if end == -1:
                return False
            i = end + 3
        elif text.startswith("<?", i):
            end = text.find("?>", i + 2)
            if end == -1:
                return False
            i = end + 2
        else:
            return text.startswith("<!DOCTYPE", i)
    return False


def xml_cannot_carry(text: str) -> bool:
    return _NOT_XML_CHAR.search(text) is not None


def xml_outside_element(text: str) -> str | None:
    """What an XML document has outside its document element that a Body's single child element
    cannot hold (a document type declaration, a comment, a processing instruction), or None."""
    if _has_doctype(text):
        return "a document type declaration"
    declared = re.match(r"\A\s*<\?xml\s.*?\?>", text, re.S)
    body = text[declared.end():] if declared else text
    parser = ET.XMLPullParser(events=("start", "end", "comment", "pi"),
                              _parser=ET.XMLParser(target=ET.TreeBuilder(
                                  insert_comments=True, insert_pis=True)))
    parser.feed(body)
    parser.close()
    depth = 0
    for event, _ in parser.read_events():
        if event == "start":
            depth += 1
        elif event == "end":
            depth -= 1
        elif depth == 0:
            return "a comment" if event == "comment" else "a processing instruction"
    return None


# --- One Body ------------------------------------------------------------------------------------

def _base64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _to_base64(out: dict, text: str) -> dict:
    out["Encoding"] = "base64"
    out["Body"] = _base64(text)
    return out


def _body_text(body: Any) -> str:
    """The document text of a text-form or native-YAML Body."""
    return str.__str__(body)


def convert(content: dict, target: str, source: str | None = None, where: str = "Content") -> dict:
    """*content* in *target*'s form (see the module docstring). *source* is the representation
    the document was read from, or None when it is not known (an omitted MediaType then keeps
    the target's default, as before)."""
    out = dict(content)
    stated = "MediaType" in content
    if not stated and source not in DEFAULT_MEDIA and "Body" in content:
        raise ContentFormError(
            f"{where}: the Content states no MediaType, and the representation it was read from is "
            "not known, so neither is what it holds (each representation has its own default, "
            "ACAL Core 7.36). Pass the source representation (source=) or state the MediaType.")
    media = media_of(content, source if source in DEFAULT_MEDIA else target)
    if not stated and source in DEFAULT_MEDIA and media != DEFAULT_MEDIA[target]:
        out["MediaType"] = media
    if "Body" not in content or content.get("Encoding") is not None:
        return out  # base64 stays base64
    body = content["Body"]
    if media == JSON:
        if target == "jacal":
            if isinstance(body, str) and not isinstance(body, NativeYaml):
                out["Body"] = json_native(body)
            return out
        text = json_text(body) if isinstance(body, (dict, list)) else _body_text(body)
        if target == "xacml" and xml_cannot_carry(text):
            return _to_base64(out, text)
        out["Body"] = text
        return out
    if media == YAML:
        if isinstance(body, (dict, list)):
            # Native data under a YAML media type (a JACAL Body the validators refuse): its YAML
            # text is the same data.
            out["Body"] = body = _yaml_text_of_data(body)
        text = _body_text(body)
        if target == "yacal":
            if isinstance(body, NativeYaml):
                return out
            if yaml_presentation(text):
                return _to_base64(out, text)
            out["Body"] = NativeYaml(yaml_text_of_node(compose_yaml(text)))
            return out
        if target == "xacml" and xml_cannot_carry(text):
            return _to_base64(out, text)
        out["Body"] = text
        return out
    if media == XML:
        if isinstance(body, str) and target == "xacml" and xml_outside_element(body):
            return _to_base64(out, body)
        return out
    # A media type a profile defines: a string is carried as it is, native data as the same data
    # between JACAL and YACAL; XACML 4.0's Body holds only an element or text.
    if isinstance(body, (dict, list)) and target == "xacml":
        raise ContentFormError(
            f"{where}: the Body of {media} content is native data, which XACML 4.0 cannot hold: "
            "its Body holds an element or text, and no profile in use defines this media type's "
            "forms.")
    return out


def _yaml_text_of_data(data: Any) -> str:
    out = io.StringIO()
    yaml = _yaml()
    yaml.default_flow_style = False
    yaml.dump(_plain_numbers(data), out)
    return out.getvalue()


def _plain_numbers(node: Any) -> Any:
    from acal_rules.json_text import exact_numbers
    return exact_numbers(node)


def prepare(doc: Any, target: str, source: str | None = None) -> Any:
    """*doc* with every Content's Body in *target*'s form; the document itself is not changed."""
    if isinstance(doc, dict):
        out = {}
        for key, value in doc.items():
            if key == "Content" and isinstance(value, dict):
                out[key] = convert(value, target, source)
            elif key == "Content" and isinstance(value, list):
                out[key] = [convert(v, target, source) if isinstance(v, dict) else v for v in value]
            else:
                out[key] = prepare(value, target, source)
        return out
    if isinstance(doc, list):
        return [prepare(v, target, source) for v in doc]
    return doc


__all__ = ["ContentFormError", "DEFAULT_MEDIA", "NativeYaml", "convert", "media_of", "prepare",
           "json_native", "json_text", "yaml_text_of_node", "compose_yaml", "xml_outside_element"]
