"""A Content Body takes its target's form, and keeps its data, in every direction (ACAL Core 7.36).

The 7.36 table: application/json is the JSON object or array in JACAL and its text in YACAL and
XACML 4.0; application/yaml is the YAML mapping or sequence in YACAL and its text in JACAL and
XACML 4.0; application/xml is its text in JACAL and YACAL and the child element of Body in XACML
4.0; with Encoding base64, a string of Base64 data everywhere. "When both forms are text, the
converter keeps the text. When one form is native, the other holds the same data: for JSON ...
numbers with the same exact value; for YAML, the same node graph; for XML, the same infoset."
An omitted MediaType means the source representation's default (JSON, YAML, XML respectively),
and the output states MediaType when the source does, or when that default is not the target's.

Each converted document is validated with acal-validate and read back; its Body is compared with
the source's by these rules, using comparisons independent of the converter: exact decimals for
JSON numbers, the composed node graph for YAML, the canonical form with comments for XML.
"""
from __future__ import annotations

import base64
import io
import json
import os
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

import pytest

from acal_core.readers import load, load_with_report
from acal_core.writers import write_to_string

SUBJ = "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
X4 = "urn:oasis:names:tc:xacml:4.0:core:schema"
EXT = {"jacal": "json", "yacal": "yaml", "xacml": "xml"}
DEFAULT = {"jacal": "application/json", "yacal": "application/yaml", "xacml": "application/xml"}
JSON_MT, YAML_MT, XML_MT = "application/json", "application/yaml", "application/xml"

JSON_TEXT = ('{"role": "auditor", "n": 0.10000000000000000001, "e": 1E400, "z": -0, '
             '"big": 123456789012345678901234567890, "s": "caf\\u00e9 \\"q\\"", "a": [true, null]}')
# Folded scalars: a blank line, two blank lines, and a more-indented line keep their line breaks.
_YAML_LINES = ("role: auditor", "f: 1.10", "big: 1234567890123456789012345678901234567890",
               "levels:", "- 1", "- 0x1f",
               "fold1: >", "  p", "", "  q",
               "fold2: >", "  p", "", "", "  q",
               "fold3: >", "  p", "    indented", "  q")
YAML_TEXT = "".join(f"{line}\n" for line in _YAML_LINES)
YAML_NATIVE = _YAML_LINES
# A child in no namespace below a prefixed root (xmlns="" keeps it out of XACML 4.0's default
# namespace when the document is held as XACML 4.0's child element; elsewhere it is redundant), and
# a line feed, tab and carriage return in an attribute value.
XML_TEXT = ('<p:r xmlns:p="urn:example:p" xmlns="" xmlns:q="urn:example:q"><!-- note -->'
            '<d a="x&#10;y&#9;z&#13;w" ref="q:n">audi&#13;tor</d><t>q:name</t><?p data?></p:r>')
B64_TEXT = base64.b64encode(JSON_TEXT.encode()).decode()


def _spec_dir() -> Path:
    spec = Path(os.environ.get("ACAL_SPEC_DIR", Path(__file__).resolve().parents[2].parent / "acal-spec"))
    if not spec.is_dir():
        pytest.skip("spec checkout not found")
    return spec


def _validate(path: Path, tmp_path: Path, monkeypatch) -> int:
    pytest.importorskip("acal_validator")
    from click.testing import CliRunner
    from acal_validator.cli import main
    (tmp_path / "acal-validator.toml").write_text(f'[schemas]\nsource = "{_spec_dir()}"\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, [str(path)])
    return result.exit_code, result.output


# --- Source documents, each in its own representation's form ----------------------------------

def source(media: str, fmt: str, stated: bool) -> str:
    """A request carrying the content in *fmt*'s own form, MediaType stated or omitted."""
    mt = {"json": JSON_MT, "yaml": YAML_MT, "xml": XML_MT, "b64": JSON_MT}[media]
    if fmt == "jacal":
        body = {"json": JSON_TEXT, "yaml": json.dumps(YAML_TEXT), "xml": json.dumps(XML_TEXT),
                "b64": json.dumps(B64_TEXT)}[media]
        props = ([f'"MediaType": "{mt}"'] if stated else []) + (['"Encoding": "base64"'] if media == "b64" else [])
        props.append(f'"Body": {body}')
        return ('{"Request": {"RequestEntity": [{"Category": "%s", "Content": {%s}}]}}'
                % (SUBJ, ", ".join(props)))
    if fmt == "yacal":
        lines = ([f"MediaType: {mt}"] if stated else []) + (["Encoding: base64"] if media == "b64" else [])
        if media == "yaml":
            lines += ["Body:"] + [f"  {line}" for line in YAML_NATIVE]
        else:
            lines.append("Body: " + json.dumps({"json": JSON_TEXT, "xml": XML_TEXT, "b64": B64_TEXT}[media]))
        return (f'Request:\n  RequestEntity:\n    - Category: "{SUBJ}"\n      Content:\n'
                + "".join(f"        {line}\n" for line in lines))
    attrs = (f' MediaType="{mt}"' if stated else "") + (' Encoding="base64"' if media == "b64" else "")
    inner = XML_TEXT if media == "xml" else (
        {"json": JSON_TEXT, "yaml": YAML_TEXT, "b64": B64_TEXT}[media]
        .replace("&", "&amp;").replace("<", "&lt;"))
    return (f'<Request xmlns="{X4}"><RequestEntity Category="{SUBJ}"><Content{attrs}><Body>{inner}'
            '</Body></Content></RequestEntity></Request>')


def _content(doc: dict) -> dict:
    return doc["Request"]["RequestEntity"][0]["Content"]


# --- Comparisons independent of the converter --------------------------------------------------

def _json_data(body):
    """JSON data with every number as an exact Decimal."""
    if isinstance(body, str):
        return json.loads(body, parse_float=Decimal, parse_int=Decimal, parse_constant=Decimal)
    def walk(node):
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, (bool, type(None))):
            return node
        if isinstance(node, (int, float)) or type(node).__name__ == "JsonNumber":
            return Decimal(str.__str__(node) if isinstance(node, str) else repr(node))
        return node
    return walk(body)


def _yaml_graph(text: str):
    """The composed node graph of a YAML text: tags and scalar values, never constructed."""
    from ruamel.yaml import YAML
    from ruamel.yaml.nodes import MappingNode, SequenceNode
    def walk(node):
        if isinstance(node, MappingNode):
            return ("map", node.tag, tuple((walk(k), walk(v)) for k, v in node.value))
        if isinstance(node, SequenceNode):
            return ("seq", node.tag, tuple(walk(v) for v in node.value))
        return ("scalar", node.tag, node.value)
    # The pure safe composer: no round-trip fold markers, so a folded scalar's value is its value.
    return walk(YAML(typ="safe", pure=True).compose(io.StringIO(str.__str__(text))))


def _xml_infoset(text: str) -> str:
    return ET.canonicalize(text.strip(), strip_text=False, with_comments=True)


SOURCE_DATA = {
    "json": lambda: _json_data(JSON_TEXT),
    "yaml": lambda: _yaml_graph(YAML_TEXT),
    "xml": lambda: _xml_infoset(XML_TEXT),
    "b64": lambda: B64_TEXT,
}
TEXT_IN = {  # the representations in which a media type's Body is text (the 7.36 table)
    "json": {"yacal", "xacml"}, "yaml": {"jacal", "xacml"}, "xml": {"jacal", "yacal"},
    "b64": {"jacal", "yacal", "xacml"},
}
SOURCE_TEXT = {"json": JSON_TEXT, "yaml": YAML_TEXT, "xml": XML_TEXT, "b64": B64_TEXT}


def _data(media: str, body):
    if media == "json":
        return _json_data(body)
    if media == "yaml":
        return _yaml_graph(body if isinstance(body, str) else _dump_yaml(body))
    if media == "xml":
        return _xml_infoset(body)
    return body


def _scopes(text: str):
    """Each element's in-scope namespaces, from the xmlns attributes minidom reports."""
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
        return (node.tagName, frozenset((p, u) for p, u in here.items() if u), children)
    return walk(document.documentElement, {})


def _dump_yaml(data) -> str:
    from ruamel.yaml import YAML
    out = io.StringIO()
    YAML().dump(data, out)
    return out.getvalue()


CASES = [(media, src, dst, stated)
         for media in ("json", "yaml", "xml", "b64")
         for src in ("jacal", "yacal", "xacml")
         for dst in ("jacal", "yacal", "xacml")
         for stated in ((True, False) if media != "b64" and DEFAULT[src] == {"json": JSON_MT, "yaml": YAML_MT, "xml": XML_MT}[media]
                        else (True,))]


@pytest.mark.parametrize("media, src, dst, stated", CASES,
                         ids=[f"{m}-{s}-to-{d}-{'stated' if st else 'omitted'}" for m, s, d, st in CASES])
def test_a_body_takes_the_targets_form_and_keeps_its_data(tmp_path, monkeypatch, media, src, dst, stated):
    path = tmp_path / f"in.{EXT[src]}"
    path.write_text(source(media, src, stated), encoding="utf-8")
    doc, _ = load_with_report(str(path), src)
    out = tmp_path / f"out.{EXT[dst]}"
    out.write_text(write_to_string(doc, dst, source=src), encoding="utf-8")

    code, output = _validate(out, tmp_path, monkeypatch)
    assert code == 0, output

    back = _content(load(str(out), dst))
    mt = {"json": JSON_MT, "yaml": YAML_MT, "xml": XML_MT, "b64": JSON_MT}[media]
    # MediaType: kept when stated; otherwise stated exactly when the defaults differ.
    if stated or DEFAULT[src] != DEFAULT[dst]:
        assert back.get("MediaType") == mt
    else:
        assert "MediaType" not in back
    assert ("Encoding" in back) == (media == "b64")

    raw = out.read_text(encoding="utf-8")
    body = back["Body"]
    if dst in TEXT_IN[media]:
        assert isinstance(body, str)
        if src in TEXT_IN[media]:
            # Both forms are text: the text is kept.
            assert str.__str__(body) == SOURCE_TEXT[media]
    elif dst == "xacml":
        assert "<Body><p:r " in raw  # XML content: the child element
    elif dst == "jacal":
        assert isinstance(body, (dict, list))
    else:  # YACAL native YAML: a mapping in the file itself
        from ruamel.yaml import YAML
        assert isinstance(_content(YAML(typ="safe").load(raw))["Body"], dict)
    assert _data(media, body) == SOURCE_DATA[media]()
    if media == "xml":
        # Every element keeps its in-scope namespaces: q is used only in a value and in text.
        assert _scopes(body) == _scopes(XML_TEXT)


# --- Base64 where the target's form cannot hold the document ----------------------------------

def _convert(tmp_path, text, src, dst):
    path = tmp_path / f"in.{EXT[src]}"
    path.write_text(text, encoding="utf-8")
    doc, _ = load_with_report(str(path), src)
    return write_to_string(doc, dst, source=src)


def _jacal_request(content_props: str) -> str:
    return '{"Request": {"RequestEntity": [{"Category": "%s", "Content": {%s}}]}}' % (SUBJ, content_props)


@pytest.mark.parametrize("yaml_text, feature", [
    ("a: &x 1\nb: *x\n", "an anchor and an alias"),
    ("a: !!str 1\n", "an explicit tag"),
])
def test_yaml_text_that_a_native_yacal_body_cannot_hold_goes_to_base64(tmp_path, yaml_text, feature):
    out = _convert(tmp_path, _jacal_request('"MediaType": "application/yaml", "Body": %s' % json.dumps(yaml_text)),
                   "jacal", "yacal")
    from ruamel.yaml import YAML
    content = YAML(typ="safe").load(out)["Request"]["RequestEntity"][0]["Content"]
    assert content["Encoding"] == "base64"
    assert base64.b64decode(content["Body"]).decode() == yaml_text
    # In XACML 4.0 the same text is character content, kept.
    xml_out = _convert(tmp_path, _jacal_request('"MediaType": "application/yaml", "Body": %s'
                                                % json.dumps(yaml_text)), "jacal", "xacml")
    assert "Encoding" not in xml_out


@pytest.mark.parametrize("media, text, src", [
    # JSON text may hold U+FFFF itself. (YAML text cannot: every character YAML allows is one
    # XML can carry, so YAML text never needs base64 on this account.)
    ("application/json", '{"s": "a\uffffb"}', "yacal"),
    ("application/json", '{"s": "a\ufffeb"}', "yacal"),
])
def test_text_with_a_character_xml_cannot_carry_goes_to_base64(tmp_path, media, text, src):
    if src == "yacal":
        doc_text = (f'Request:\n  RequestEntity:\n    - Category: "{SUBJ}"\n      Content:\n'
                    f'        MediaType: {media}\n        Body: {json.dumps(text)}\n')
    else:
        doc_text = _jacal_request(f'"MediaType": "{media}", "Body": {json.dumps(text)}')
    out = _convert(tmp_path, doc_text, src, "xacml")
    assert 'Encoding="base64"' in out
    encoded = out.split("<Body>")[1].split("</Body>")[0]
    assert base64.b64decode(encoded).decode() == text


def test_native_json_with_such_a_character_is_written_with_its_escape_instead(tmp_path):
    out = _convert(tmp_path, _jacal_request('"Body": {"s": "a\\uffffb"}'), "jacal", "xacml")
    assert "Encoding" not in out and "\\uffff" in out
    path = tmp_path / "back.xml"
    path.write_text(out, encoding="utf-8")
    assert _json_data(_content(load(str(path), "xacml"))["Body"]) == {"s": "a\uffffb"}


@pytest.mark.parametrize("xml_text, what", [
    ("<!-- before --><r/>", "a comment before"),
    ("<r/><?after data?>", "a processing instruction after"),
    ('<!DOCTYPE r [<!ENTITY e "x">]><r>&e;</r>', "a document type declaration"),
])
@pytest.mark.parametrize("src", ["jacal", "yacal"])
def test_xml_outside_its_element_goes_to_base64_in_xacml(tmp_path, xml_text, what, src):
    if src == "jacal":
        text = _jacal_request('"MediaType": "application/xml", "Body": %s' % json.dumps(xml_text))
    else:
        text = (f'Request:\n  RequestEntity:\n    - Category: "{SUBJ}"\n      Content:\n'
                f'        MediaType: application/xml\n        Body: {json.dumps(xml_text)}\n')
    out = _convert(tmp_path, text, src, "xacml")
    assert 'Encoding="base64"' in out
    assert base64.b64decode(out.split("<Body>")[1].split("</Body>")[0]).decode() == xml_text
    # Between JACAL and YACAL both forms are text: kept as it is.
    other = "yacal" if src == "jacal" else "jacal"
    assert "base64" not in _convert(tmp_path, text, src, other)


# --- Media types a profile defines ---------------------------------------------------------------

@pytest.mark.parametrize("media", ["application/vnd.example+json", "text/plain"])
@pytest.mark.parametrize("src, dst", [(s, d) for s in EXT for d in EXT])
def test_a_string_body_of_another_media_type_is_carried_as_it_is(tmp_path, media, src, dst):
    text = '{"a": 1}'
    if src == "jacal":
        doc_text = _jacal_request(f'"MediaType": "{media}", "Body": {json.dumps(text)}')
    elif src == "yacal":
        doc_text = (f'Request:\n  RequestEntity:\n    - Category: "{SUBJ}"\n      Content:\n'
                    f'        MediaType: {media}\n        Body: {json.dumps(text)}\n')
    else:
        doc_text = (f'<Request xmlns="{X4}"><RequestEntity Category="{SUBJ}"><Content MediaType="{media}">'
                    f'<Body>{text}</Body></Content></RequestEntity></Request>')
    out = tmp_path / f"out.{EXT[dst]}"
    out.write_text(_convert(tmp_path, doc_text, src, dst), encoding="utf-8")
    content = _content(load(str(out), dst))
    assert content["MediaType"] == media and content["Body"] == text


def test_native_data_of_another_media_type(tmp_path):
    media = "application/vnd.example+json"
    text = _jacal_request(f'"MediaType": "{media}", "Body": {{"a": 1, "n": 0.10000000000000000001}}')
    # Between JACAL and YACAL: the same data.
    out = tmp_path / "out.yaml"
    out.write_text(_convert(tmp_path, text, "jacal", "yacal"), encoding="utf-8")
    assert "0.10000000000000000001" in out.read_text(encoding="utf-8")
    # XACML 4.0 cannot hold native data: refused, naming the media type, never written silently.
    from acal_core.content import ContentFormError
    with pytest.raises(ContentFormError, match=r"vnd\.example\+json"):
        _convert(tmp_path, text, "jacal", "xacml")


# --- Numbers and scalars too large to construct ------------------------------------------------

def test_a_yaml_integer_too_long_to_construct_is_carried_as_its_text(tmp_path):
    big = "9" * 6000
    yacal = (f'Request:\n  RequestEntity:\n    - Category: "{SUBJ}"\n      Content:\n'
             f'        Body:\n          n: {big}\n          h: 0x{"f" * 6000}\n')
    for dst in ("jacal", "xacml", "yacal"):
        out = _convert(tmp_path, yacal, "yacal", dst)
        assert big in out and "f" * 6000 in out


def test_a_json_integer_too_long_to_construct_keeps_its_exact_text(tmp_path):
    big = "1" + "0" * 5000
    jacal = _jacal_request('"Body": {"n": %s}' % big)
    for dst in ("yacal", "xacml"):
        out = _convert(tmp_path, jacal, "jacal", dst)
        assert big in out
    path = tmp_path / "in.json"
    path.write_text(jacal, encoding="utf-8")
    doc, _ = load_with_report(str(path), "jacal")
    assert big in write_to_string(doc, "jacal", source="jacal")


def test_a_stated_default_media_type_is_kept_in_the_same_format(tmp_path):
    jacal = _jacal_request('"MediaType": "application/json", "Body": {"a": 1}')
    out = json.loads(_convert(tmp_path, jacal, "jacal", "jacal"))
    assert _content(out) == {"MediaType": "application/json", "Body": {"a": 1}}


def test_the_comparison_helper_compares_bodies_by_value():
    from acal_core.compare import normalize
    from acal_core.content import NativeYaml
    from acal_rules.json_text import JsonNumber
    json_native = {"MediaType": "application/json", "Body": {"n": JsonNumber("1.0"), "m": JsonNumber("1E400")}}
    json_text = {"MediaType": "application/json", "Body": '{"n": 1, "m": 1e+400}'}
    assert normalize(json_native, "Content") == normalize(json_text, "Content")
    assert normalize({"MediaType": "application/json", "Body": '{"n": 2}'}, "Content") != \
        normalize(json_text, "Content")
    yaml_native = {"MediaType": "application/yaml", "Body": NativeYaml("a: 1\nb:\n- x\n")}
    yaml_text = {"MediaType": "application/yaml", "Body": "a: 1\nb: [x]\n"}
    assert normalize(yaml_native, "Content") == normalize(yaml_text, "Content")



# --- Review cases ---------------------------------------------------------------------------------

def test_comments_before_the_document_element_are_found_in_linear_time():
    import time
    from acal_core.content import xml_outside_element
    start = time.perf_counter()
    assert xml_outside_element("<!--a-->" * 5000 + "<r/>") == "a comment"
    assert xml_outside_element("<!--a-->" * 5000 + "<!DOCTYPE r><r/>") == "a document type declaration"
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize("xml_text", [
    "<p:r xmlns:p='urn:p'><d/></p:r>",                      # no default namespace declared at all
    "<r a='x&#10;y'/>", "<r a='x&#9;y&#13;z'/>",            # white space in an attribute value
    "<r>x&#13;y</r>", "<r>x&#13;&#10;y<c>&#13;</c></r>",    # a carriage return in element text
])
def test_xml_content_keeps_its_infoset_through_xacml_and_back(tmp_path, xml_text):
    jacal = _jacal_request('"MediaType": "application/xml", "Body": %s' % json.dumps(xml_text))
    xml_path = tmp_path / "out.xml"
    xml_path.write_text(_convert(tmp_path, jacal, "jacal", "xacml"), encoding="utf-8")
    back = _content(load(str(xml_path), "xacml"))["Body"]
    assert _xml_infoset(back) == _xml_infoset(xml_text)


@pytest.mark.parametrize("src, dst", [("jacal", "yacal"), ("yacal", "jacal"), ("xacml", "jacal"),
                                      ("jacal", "xacml"), ("yacal", "xacml"), ("xacml", "yacal")])
def test_the_library_convert_keeps_an_omitted_media_types_meaning(tmp_path, src, dst):
    import acal_core
    media = DEFAULT[src]
    kind = {"application/json": "json", "application/yaml": "yaml", "application/xml": "xml"}[media]
    path = tmp_path / f"in.{EXT[src]}"
    path.write_text(source(kind, src, stated=False), encoding="utf-8")
    out = tmp_path / f"out.{EXT[dst]}"
    out.write_text(acal_core.convert(str(path), from_fmt=src, to_fmt=dst), encoding="utf-8")
    assert _content(load(str(out), dst))["MediaType"] == media


def test_writing_content_with_no_media_type_and_no_known_source_is_refused():
    from acal_core.content import ContentFormError
    doc = {"Request": {"RequestEntity": [{"Category": SUBJ, "Content": {"Body": {"a": 1}}}]}}
    with pytest.raises(ContentFormError, match="source="):
        write_to_string(doc, "yacal")
    # Stated, or with its source given, it is written.
    write_to_string(doc, "yacal", source="jacal")


@pytest.mark.parametrize("src", ["jacal", "yacal", "xacml"])
def test_a_carriage_return_in_xml_content_survives_xacml_from_every_source(tmp_path, src):
    xml_text = "<r>x&#13;y</r>"
    if src == "jacal":
        text = _jacal_request('"MediaType": "application/xml", "Body": %s' % json.dumps(xml_text))
    elif src == "yacal":
        text = (f'Request:\n  RequestEntity:\n    - Category: "{SUBJ}"\n      Content:\n'
                f'        MediaType: application/xml\n        Body: {json.dumps(xml_text)}\n')
    else:
        text = (f'<Request xmlns="{X4}"><RequestEntity Category="{SUBJ}"><Content><Body>'
                f'<r xmlns="">x&#13;y</r></Body></Content></RequestEntity></Request>')
    xml_path = tmp_path / "out.xml"
    written = _convert(tmp_path, text, src, "xacml")
    # The reference, never a raw one (canonical XML spells it &#xD;).
    assert "\r" not in written and ("&#13;" in written or "&#xD;" in written)
    xml_path.write_text(written, encoding="utf-8")
    for dst in ("jacal", "yacal", "xacml"):
        out = tmp_path / f"again.{EXT[dst]}"
        out.write_text(_convert(tmp_path, xml_path.read_text(encoding="utf-8"), "xacml", dst),
                       encoding="utf-8")
        back = _content(load(str(out), dst))["Body"]
        assert _xml_infoset(back) == _xml_infoset(xml_text), (dst, back)
