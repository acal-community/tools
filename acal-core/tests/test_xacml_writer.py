"""The XACML 4.0 writer, held to the published schemas and to the reader.

(a) Everything written passes the XACML 4.0 schemas (xacml-validator, schema layer).
(b) An XACML 4.0 document reaches a fixed point: read, write, read, write gives the same XML.
(c) Every valid YACAL and JACAL fixture in this repo, written as XML and read back, is the
    same document. Every one of them; there is no list of exceptions. "The same" is the same meaning, so these differences are allowed, and
    only these:
    - a value may come back in another form the document model permits for the same type and
      value (the typed integer form {"DataType": integer, "Value": "5"} reads back as 5);
    - a property set to its schema default may be present on one side and absent on the
      other, since absent means the default;
    - an XPath selector may gain a binding to the profile's own namespace, which the writer
      declares for its own elements. An unused binding is harmless
      (→ xacml-selectors-carry-their-in-scope-namespaces);
    - a Content Body is compared by content: a JSON body parsed, an XML body in canonical
      form, so formatting and prefix spelling do not count.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import ruamel.yaml

from acal_core.readers.xacml import load as load_xacml
from acal_core.writers.xacml import XACMLWriterError, to_string

REPO = Path(__file__).resolve().parents[2]
SPEC_DIR = Path(os.environ.get("ACAL_SPEC_DIR", REPO.parent / "xacml-spec"))
XACML4_FIXTURES = Path(__file__).parent / "fixtures" / "xacml4"
YACAL_VALID = REPO / "yacal-validator" / "tests" / "fixtures" / "valid"
JACAL_VALID = REPO / "jacal-validator" / "tests" / "fixtures" / "valid"

XPATH_NS = "urn:oasis:names:tc:xacml:4.0:xpath:schema"
JSONPATH_NS = "urn:oasis:names:tc:xacml:4.0:jsonpath:schema"
DT = "urn:oasis:names:tc:acal:1.0:data-type:"


# --- helpers ----------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def schema_check():
    """A function that returns the schema errors for an XML text ([] when valid)."""
    validator = pytest.importorskip("xacml_validator.validator")
    if not SPEC_DIR.is_dir():
        pytest.skip(f"Spec directory not found: {SPEC_DIR}")
    from xacml_validator.schemas import SCHEMA_FILES

    paths = {
        "core_structure_path": SPEC_DIR / SCHEMA_FILES["core_structure"],
        "xpath_structure_path": SPEC_DIR / SCHEMA_FILES["xpath_structure"],
        "jsonpath_structure_path": SPEC_DIR / SCHEMA_FILES["jsonpath_structure"],
        "core_constraints_path": SPEC_DIR / SCHEMA_FILES["core_constraints"],
    }

    def check(xml: str, tmp_path: Path) -> list[str]:
        path = tmp_path / "written.xml"
        path.write_text(xml, encoding="utf-8")
        result = validator.validate(path, **paths)
        # The schema layer: whether the writer produces schema-valid XACML 4.0. Whether the
        # policy also satisfies the model rules is the source document's business.
        return [f"{i.path}: {i.message}" for i in result.issues
                if i.severity.value == "error" and (i.rule_id or "").startswith(("xsd:", "xml:"))]

    return check


def _read_xml(xml: str, tmp_path: Path) -> dict:
    path = tmp_path / "read.xml"
    path.write_text(xml, encoding="utf-8")
    return load_xacml(str(path))


def _load_hub(path: Path) -> dict:
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    return ruamel.yaml.YAML(typ="safe").load(path.read_text(encoding="utf-8"))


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
        return (dt, float(raw) if str(raw) not in ("INF", "-INF", "+INF", "NaN") else str(raw))
    if dt == DT + "integer":
        return (dt, int(raw))
    if dt == DT + "boolean":
        return (dt, raw if isinstance(raw, bool) else str(raw) in ("true", "1"))
    return (dt, str(raw))


def _canonical_body(content: dict):
    """A Content's Body by content: JSON parsed, XML canonical (formatting and prefixes aside)."""
    import xml.etree.ElementTree as ET

    body = content.get("Body")
    media = str(content.get("MediaType", "application/xml")).split(";")[0].strip().lower()
    if "Encoding" in content or body is None:
        return body
    if media == "application/json" or media.endswith("+json"):
        return json.loads(body) if isinstance(body, str) else body
    if isinstance(body, str) and (media in ("application/xml", "text/xml") or media.endswith("+xml")):
        return ET.canonicalize(body.strip(), strip_text=False)
    return body


def _normalize(node, key: str | None = None):
    if isinstance(node, dict) and key == "Content":
        node = {**node, "Body": _canonical_body(node)}
    if isinstance(node, list):
        return [_normalize(item, key) for item in node]
    if not isinstance(node, dict):
        return node
    if set(node) == {"Value"} and isinstance(node["Value"], dict) and "XPath" in node["Value"]:
        # An xpathExpression value: its Namespaces normalize like a selector's.
        return {"Value": _normalize(node["Value"], "Value")}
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
        out[k] = _normalize(v, k)
    return out


def _fixture_id(path: Path) -> str:
    return f"{path.parent.parent.parent.parent.name}/{path.name}"


def _hub_fixtures():
    fixtures = sorted(YACAL_VALID.glob("*.yaml")) + sorted(JACAL_VALID.glob("*.json"))
    return [pytest.param(path, id=_fixture_id(path)) for path in fixtures]


# --- (c) hub fixtures -> XML -> back ----------------------------------------------------------

@pytest.mark.parametrize("fixture", _hub_fixtures())
def test_hub_fixture_written_as_xml_is_schema_valid(fixture, schema_check, tmp_path):
    xml = to_string(_load_hub(fixture))
    assert schema_check(xml, tmp_path) == [], xml


@pytest.mark.parametrize("fixture", _hub_fixtures())
def test_hub_fixture_written_as_xml_reads_back_unchanged(fixture, tmp_path):
    document = _load_hub(fixture)
    back = _read_xml(to_string(document), tmp_path)
    original = {k: v for k, v in document.items() if k != "$schema"}
    assert _normalize(back) == _normalize(original)


# --- (b) XACML 4.0 fixtures reach a fixed point -----------------------------------------------

def _xacml4_documents():
    paths = [p for p in sorted(XACML4_FIXTURES.glob("*.xml"))]
    if SPEC_DIR.is_dir():
        paths += [p for p in sorted((SPEC_DIR / "examples").rglob("*.xml"))
                  if "xacml:4.0" in p.read_text(encoding="utf-8")]
    return [pytest.param(p, id=p.name) for p in paths]


@pytest.mark.parametrize("source", _xacml4_documents())
def test_xacml4_document_reaches_a_fixed_point(source, schema_check, tmp_path):
    try:
        first = load_xacml(str(source))
    except ValueError:
        pytest.skip("the reader refuses this document; covered by the reader's tests")
    xml1 = to_string(first)
    assert schema_check(xml1, tmp_path) == [], xml1
    xml2 = to_string(_read_xml(xml1, tmp_path))
    assert xml2 == xml1


# --- values -----------------------------------------------------------------------------------

def _policy_with_values(*values) -> dict:
    # A custom function carries the values: its arguments have no expected type, so each value
    # keeps the type its own form gives it. (Under a standard function such as `and`, an untyped
    # XML <Value> would take that function's argument type, ACAL 7.15.)
    return {"Policy": {
        "PolicyId": "urn:example:p", "Version": "1.0",
        "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides",
        "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit", "Condition": {"Apply": {
            "FunctionId": "urn:example:function:carrier",
            "Argument": [{"Value": v} for v in values],
        }}}}],
    }}


def test_every_value_form_survives_the_round_trip(schema_check, tmp_path):
    values = [
        "  padded ", True, False, 42, 9007199254740991,
        {"DataType": DT + "integer", "Value": "9007199254740993"},
        {"DataType": DT + "double", "Value": "1.0"},
        {"DataType": DT + "double", "Value": "INF"},
        1.5,
        {"DataType": DT + "date", "Value": "2026-01-01"},
        {"DataType": "{integer}", "Value": "9"},
    ]
    document = _policy_with_values(*values)
    xml = to_string(document)
    assert schema_check(xml, tmp_path) == [], xml
    assert _normalize(_read_xml(xml, tmp_path)) == _normalize(document)


def test_a_double_is_never_written_as_an_integer():
    xml = to_string(_policy_with_values(1.0))
    assert f'<Value DataType="{DT}double">1.0</Value>' in xml


# --- refusals ---------------------------------------------------------------------------------

def test_an_unknown_property_raises_rather_than_vanishing():
    document = _policy_with_values("x")
    document["Policy"]["CombinerInput"][0]["Rule"]["Target"] = {"Value": True}
    with pytest.raises(XACMLWriterError, match="has no property 'Target'"):
        to_string(document)


def test_metadata_takes_the_proposal_xml_form(tmp_path):
    """The unadopted Metadata proposal's XML form: after Description, Attribute children."""
    document = _policy_with_values("x")
    document["Policy"]["Description"] = "d"
    document["Policy"]["Metadata"] = {"Attribute": [{
        "AttributeId": "urn:oasis:names:tc:acal:1.0:provenance:source-language", "Value": ["alfa"],
    }]}
    xml = to_string(document)
    assert xml.index("<Description>") < xml.index("<Metadata>") < xml.index("<Rule ")
    assert _normalize(_read_xml(xml, tmp_path)) == _normalize(document)


def test_metadata_content_is_refused():
    document = _policy_with_values("x")
    document["Policy"]["Metadata"] = {"Content": {"Body": "x"}, "Attribute": []}
    with pytest.raises(XACMLWriterError, match="Content"):
        to_string(document)


def test_a_required_property_is_enforced():
    document = _policy_with_values("x")
    del document["Policy"]["Version"]
    with pytest.raises(XACMLWriterError, match="requires Version"):
        to_string(document)


def test_an_unknown_structured_value_is_refused():
    document = _policy_with_values({"DataType": DT + "date", "Value": "2026-01-01", "Extra": 1})
    with pytest.raises(XACMLWriterError, match="structured value"):
        to_string(document)


def test_an_xpath_expression_value_round_trips(schema_check, tmp_path):
    """The XPath profile's structured value: attributes of <Value>, bindings as xmlns."""
    value = {
        "XPathCategory": "urn:oasis:names:tc:acal:1.0:attribute-category:resource",
        "XPath": "md:record/md:patient",
        "XPathVersion": "https://www.w3.org/TR/xpath-31/",
        "Namespaces": {"md": "urn:example:med"},
    }
    document = _policy_with_values(value)
    xml = to_string(document)
    assert 'XPath="md:record/md:patient"' in xml and 'xmlns:md="urn:example:med"' in xml
    assert "DataType" not in xml.split("XPath=")[0].rsplit("<Value", 1)[1]
    assert schema_check(xml, tmp_path) == [], xml
    assert _normalize(_read_xml(xml, tmp_path)) == _normalize(document)


def test_a_document_needs_exactly_one_root():
    with pytest.raises(XACMLWriterError, match="exactly one"):
        to_string({"Rule": {"Id": "r", "Effect": "Permit"}})


def test_profile_prefix_avoids_a_prefix_the_document_binds_elsewhere(schema_check, tmp_path):
    document = {"Policy": {
        "PolicyId": "urn:example:p", "Version": "1.0",
        "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides",
        "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit", "Condition": {"Apply": {
            "FunctionId": "urn:oasis:names:tc:acal:1.0:function:string-is-in",
            "Argument": [
                {"Value": "a"},
                {"XPathAttributeSelector": {
                    "Category": "urn:oasis:names:tc:acal:1.0:attribute-category:resource",
                    "Path": "xp:record/xp:role/text()",
                    "ContextSelectorId": "urn:oasis:names:tc:acal:1.0:content-selector",
                    "Namespaces": {"xp": "urn:example:not-the-profile"},
                }},
            ],
        }}}}],
    }}
    xml = to_string(document)
    assert 'xmlns:xp1="urn:oasis:names:tc:xacml:4.0:xpath:schema"' in xml
    assert '<xp1:XPathAttributeSelector' in xml
    assert schema_check(xml, tmp_path) == [], xml


# --- an untyped <Value> takes its argument's type, so the writer says when it differs ---------

def _apply_policy(function, *values) -> dict:
    return {"Policy": {
        "PolicyId": "urn:example:p", "Version": "1.0",
        "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides",
        "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit", "Condition": {"Apply": {
            "FunctionId": "urn:oasis:names:tc:acal:1.0:function:" + function,
            "Argument": [{"Value": v} for v in values],
        }}}}],
    }}


def test_a_string_where_an_integer_is_expected_keeps_its_string_type(tmp_path):
    document = _apply_policy("integer-equal", "5", 7)
    xml = to_string(document)
    assert f'<Value DataType="{DT}string">5</Value>' in xml
    back = _read_xml(xml, tmp_path)["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert back["Argument"][0] == {"Value": "5"}


def test_a_string_that_its_argument_types_stays_untyped(tmp_path):
    document = _apply_policy("date-equal", "2026-01-01", "2026-01-02")
    xml = to_string(document)
    assert "<Value>2026-01-01</Value>" in xml
    back = _read_xml(xml, tmp_path)["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert back["Argument"][0] == {"Value": "2026-01-01"}
