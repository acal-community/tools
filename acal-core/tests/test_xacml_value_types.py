"""The XACML reader keeps every value's type: XML -> document model loses nothing.

Before, every <Value>/<AttributeValue> lost its DataType: a date became a plain string, a
double 1.0 became a JSON number that reads back as an integer, a boolean written 1 stayed a
string, string whitespace was trimmed, and request attribute values were all strings.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from acal_core.readers.xacml import XACMLInvalidValueError, _literal, load as load_xacml

DT = "urn:oasis:names:tc:acal:1.0:data-type:"
XACML4 = "urn:oasis:names:tc:xacml:4.0:core:schema"
XACML3 = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
XSD = "http://www.w3.org/2001/XMLSchema#"


def _arguments(tmp_path: Path, xml: str) -> list:
    path = tmp_path / "p.xml"
    path.write_text(xml, encoding="utf-8")
    doc = load_xacml(str(path))
    return doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"]


def _policy4(values: str) -> str:
    return (
        f'<Policy xmlns="{XACML4}" PolicyId="urn:example:p" Version="1.0" '
        f'CombiningAlgId="{"urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"}">'
        f'<Rule Id="r" Effect="Permit"><Condition>'
        f'<Apply FunctionId="urn:oasis:names:tc:acal:1.0:function:and">{values}</Apply>'
        f'</Condition></Rule></Policy>'
    )


def _value4(dt: str, text: str) -> str:
    return f'<Value DataType="{DT}{dt}">{text}</Value>'


@pytest.mark.parametrize("dt, text, expected", [
    ("string", "  padded ", "  padded "),
    ("boolean", "1", True),
    ("boolean", "false", False),
    # An explicit DataType is kept: the model rules compare it (→ the typed form).
    ("integer", "42", {"DataType": DT + "integer", "Value": "42"}),
    ("integer", "9007199254740993", {"DataType": DT + "integer", "Value": "9007199254740993"}),
    ("double", "1.0", {"DataType": DT + "double", "Value": "1.0"}),
    ("double", "INF", {"DataType": DT + "double", "Value": "INF"}),
    ("date", "2026-01-01", {"DataType": DT + "date", "Value": "2026-01-01"}),
    # anyURI's lexical space is every character sequence (ACAL Annex C.2.6): its text is kept.
    ("anyURI", " https://example.com/x ", {"DataType": DT + "anyURI", "Value": " https://example.com/x "}),
])
def test_xacml4_value_keeps_its_type(tmp_path, dt, text, expected):
    (arg,) = _arguments(tmp_path, _policy4(_value4(dt, text)))
    assert arg == {"Value": expected}


def test_xacml3_value_keeps_its_type(tmp_path):
    xml = (
        f'<Policy xmlns="{XACML3}" PolicyId="urn:example:p" Version="1.0" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">'
        '<Target/><Rule RuleId="r" Effect="Permit"><Condition>'
        '<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:and">'
        f'<AttributeValue DataType="{XSD}date">2026-01-01</AttributeValue>'
        f'<AttributeValue DataType="{XSD}double">1.0</AttributeValue>'
        '</Apply></Condition></Rule></Policy>'
    )
    assert _arguments(tmp_path, xml) == [
        {"Value": {"DataType": DT + "date", "Value": "2026-01-01"}},
        {"Value": {"DataType": DT + "double", "Value": "1.0"}},
    ]


@pytest.mark.parametrize("dt, text", [
    ("boolean", "yes"), ("integer", "1_000"), ("integer", "4.2"), ("double", "infinity"),
    # XACML 4.0 element content is the lexical form itself (ACAL Annex C.2.6 takes the lexical
    # space and mapping only, not XML Schema's whiteSpace facet; XACML 4.0 Section 5.2.3).
    ("integer", " 42 "), ("boolean", " true"), ("double", "1.0 "),
])
def test_text_outside_the_type_is_refused(tmp_path, dt, text):
    with pytest.raises(XACMLInvalidValueError):
        _arguments(tmp_path, _policy4(_value4(dt, text)))


def test_a_short_identifier_datatype_keeps_the_typed_form():
    assert _literal("9", "{integer}", inherited=False) == {"DataType": "{integer}", "Value": "9"}


@pytest.mark.parametrize("dt, texts, expected", [
    ("integer", ["5", "6"], [5, 6]),
    ("boolean", ["1", "false"], [True, False]),
    ("date", ["2026-01-01"], ["2026-01-01"]),
    ("double", ["1.5"], [1.5]),
])
def test_request_attribute_values_take_the_attribute_datatype(tmp_path, dt, texts, expected):
    values = "".join(f"<Value>{t}</Value>" for t in texts)
    xml = (
        f'<Request xmlns="{XACML4}"><RequestEntity Category="urn:oasis:names:tc:acal:1.0:'
        f'subject-category:access-subject"><RequestAttribute AttributeId="urn:example:a" '
        f'DataType="{DT}{dt}">{values}</RequestAttribute></RequestEntity></Request>'
    )
    path = tmp_path / "r.xml"
    path.write_text(xml, encoding="utf-8")
    attr = load_xacml(str(path))["Request"]["RequestEntity"][0]["RequestAttribute"][0]
    assert attr["Value"] == expected


def test_xacml4_request_attribute_value_keeps_its_whitespace_as_a_fault(tmp_path):
    xml = (
        f'<Request xmlns="{XACML4}"><RequestEntity Category="urn:oasis:names:tc:acal:1.0:'
        f'subject-category:access-subject"><RequestAttribute AttributeId="urn:example:a" '
        f'DataType="{DT}integer"><Value> 6 </Value></RequestAttribute></RequestEntity></Request>'
    )
    path = tmp_path / "r.xml"
    path.write_text(xml, encoding="utf-8")
    with pytest.raises(XACMLInvalidValueError):
        load_xacml(str(path))


def test_converted_typed_values_pass_the_jacal_validator(tmp_path):
    """The document model these produce is valid JACAL, data-type agreement included."""
    jacal = pytest.importorskip("jacal_validator.validator")
    import json
    import os

    spec = Path(os.environ.get("ACAL_SPEC_DIR", Path(__file__).resolve().parents[2].parent / "xacml-spec"))
    if not spec.is_dir():
        pytest.skip("spec checkout not found")
    from jacal_validator.schemas import SCHEMA_FILES

    path = tmp_path / "r.xml"
    path.write_text(
        f'<Request xmlns="{XACML4}"><RequestEntity Category="urn:oasis:names:tc:acal:1.0:'
        f'subject-category:access-subject"><RequestAttribute AttributeId="urn:example:age" '
        f'DataType="{DT}integer"><Value>42</Value></RequestAttribute>'
        f'<RequestAttribute AttributeId="urn:example:born" DataType="{DT}date">'
        f'<Value>2000-01-01</Value></RequestAttribute></RequestEntity></Request>',
        encoding="utf-8",
    )
    out = tmp_path / "r.json"
    out.write_text(json.dumps(load_xacml(str(path))), encoding="utf-8")
    result = jacal.validate(
        out,
        core_structure_path=spec / SCHEMA_FILES["core_structure"],
        core_constraints_path=spec / SCHEMA_FILES["core_constraints"],
        xpath_structure_path=spec / SCHEMA_FILES["xpath_structure"],
        jsonpath_structure_path=spec / SCHEMA_FILES["jsonpath_structure"],
    )
    assert result.valid, [i.message for i in result.issues]
