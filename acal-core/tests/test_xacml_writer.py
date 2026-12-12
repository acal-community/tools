"""The XACML 4.0 writer, held to the published schemas and to the reader.

(a) Everything written passes the XACML 4.0 schemas (xacml-validator, schema layer).
(b) An XACML 4.0 document reaches a fixed point: read, write, read, write gives the same XML.
(c) Every valid YACAL and JACAL fixture in this repo, written as XML and read back, is the
    same document. "The same" is the same meaning, so these differences are allowed, and
    only these:
    - a value may come back in another form the document model permits for the same type and
      value (the typed integer form {"DataType": integer, "Value": "5"} reads back as 5);
    - a property set to its schema default may be present on one side and absent on the
      other, since absent means the default;
    - an XPath selector may gain a binding to the profile's own namespace, which the writer
      declares for its own elements. An unused binding is harmless
      (→ xacml-selectors-carry-their-in-scope-namespaces).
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
        return [f"{i.path}: {i.message}" for i in result.issues if i.severity.value == "error"]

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


def _normalize(node, key: str | None = None):
    if isinstance(node, list):
        return [_normalize(item, key) for item in node]
    if not isinstance(node, dict):
        return node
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


# Fixtures whose XML the XACML 4.0 reader cannot yet read back, with the reader gap each one
# hits. The writer's output for every one of them is schema-valid (test (c1) below). The marks
# are strict: when the table-driven reader closes a gap, its fixtures must come off this list.
READER_GAPS = {
    "yacal-validator/ex02-rule-short-identifiers.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex03-policy-website-content-access.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex04-rule-notice-expression.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex06-policy-nested-policies.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex08-rule-quantified-expression.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex09-bundle-shared-variable.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex10-bundle-parameterized-sharedvar.yaml": "refuses <Description>",
    "yacal-validator/ex11-request-multirequests.yaml": "refuses <Content>",
    "yacal-validator/ex12-response-missing-attribute.yaml": "silently drops StatusDetail",
    "yacal-validator/ex13-shortidset-standalone.yaml": "refuses ShortIdSet documents",
    "yacal-validator/ex15-policy-jsonpath-selector.yaml": "refuses <JSONPathAttributeSelector>",
    "yacal-validator/ex16-response-full-result.yaml": "refuses <Notice>",
    "yacal-validator/ex17-request-multirequests-expanded.yaml": "silently drops MultiRequests",
    "yacal-validator/ex18-notice-duplicate-ids-rule.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex19-notice-duplicate-ids-policy.yaml": "refuses <ShortIdSetReference>",
    "yacal-validator/ex20-notice-duplicate-ids-result.yaml": "refuses <Notice>",
    "jacal-validator/ex01-rule-simple-permit.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex02-rule-short-identifiers.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex03-bundle-shared-variable.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex04-bundle-parameterized-sharedvar.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex05-request-multirequests.json": "silently drops IncludeInResult, MultiRequests",
    "jacal-validator/ex06-response-missing-attribute.json": "silently drops StatusDetail",
    "jacal-validator/ex07-policy-notice-expression.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex08-policy-nested-policies.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex10-policy-jsonpath-selector.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex11-request-xpath-defaults.json": "refuses <Content>",
    "jacal-validator/ex12-policy-xpath-entity-attribute-selector.json": "refuses <XPathEntityAttributeSelector>",
    "jacal-validator/ex13-policy-dual-profile.json": "refuses <JSONPathAttributeSelector>",
    "jacal-validator/ex14-policy-issuer.json": "silently drops PolicyIssuer",
    "jacal-validator/ex15-bundle-named-argument.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex16-response-full.json": "refuses <Notice>",
    "jacal-validator/ex17-bundle-user-shortids.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex18-notice-duplicate-ids-rule.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex19-notice-duplicate-ids-policy.json": "refuses <ShortIdSetReference>",
    "jacal-validator/ex20-notice-duplicate-ids-result.json": "refuses <Notice>",
}


def _fixture_id(path: Path) -> str:
    return f"{path.parent.parent.parent.parent.name}/{path.name}"


def _hub_fixtures(*, with_reader_gaps: bool = False):
    fixtures = sorted(YACAL_VALID.glob("*.yaml")) + sorted(JACAL_VALID.glob("*.json"))
    params = []
    for path in fixtures:
        marks = ()
        if with_reader_gaps and _fixture_id(path) in READER_GAPS:
            marks = (pytest.mark.xfail(strict=True, reason=f"reader {READER_GAPS[_fixture_id(path)]}"),)
        params.append(pytest.param(path, id=_fixture_id(path), marks=marks))
    return params


# --- (c) hub fixtures -> XML -> back ----------------------------------------------------------

@pytest.mark.parametrize("fixture", _hub_fixtures())
def test_hub_fixture_written_as_xml_is_schema_valid(fixture, schema_check, tmp_path):
    xml = to_string(_load_hub(fixture))
    assert schema_check(xml, tmp_path) == [], xml


@pytest.mark.parametrize("fixture", _hub_fixtures(with_reader_gaps=True))
def test_hub_fixture_written_as_xml_reads_back_unchanged(fixture, tmp_path):
    document = _load_hub(fixture)
    back = _read_xml(to_string(document), tmp_path)
    original = {k: v for k, v in document.items() if k != "$schema"}
    assert _normalize(back) == _normalize(original)


def test_every_reader_gap_names_a_real_fixture():
    known = {_fixture_id(p) for p in list(YACAL_VALID.glob("*.yaml")) + list(JACAL_VALID.glob("*.json"))}
    assert set(READER_GAPS) <= known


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
    return {"Policy": {
        "PolicyId": "urn:example:p", "Version": "1.0",
        "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides",
        "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit", "Condition": {"Apply": {
            "FunctionId": "urn:oasis:names:tc:acal:1.0:function:and",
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


def test_metadata_has_no_xml_form():
    document = _policy_with_values("x")
    document["Policy"]["Metadata"] = {"x": 1}
    with pytest.raises(XACMLWriterError, match="Metadata"):
        to_string(document)


def test_a_structured_value_is_refused():
    document = _policy_with_values({"DataType": DT + "xpathExpression", "XPath": "a/b"})
    with pytest.raises(XACMLWriterError, match="structured value"):
        to_string(document)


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
