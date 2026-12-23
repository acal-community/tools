"""Strings keep every character through XACML 4.0 (ACAL Core 7.36: "A character that the carrier
would alter is written with the carrier's escape (for example `&#13;` for a carriage return in XML
character content)"). An XML processor reads a raw carriage return as a line feed (XML 1.0 2.11),
so the writer escapes it, in every element whose content is text; a character XML cannot carry at
all has no XACML 4.0 form and is refused by name."""
from __future__ import annotations

import json

import pytest

from acal_core.readers import load
from acal_core.writers import write_to_string
from acal_core.writers.xacml import XACMLWriterError

SUBJ = "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
CR = "a\r\nb\rc"  # a carriage return before a line feed, and one alone

POLICY = {"Policy": {
    "PolicyId": "urn:example:p", "Version": "1", "Description": f"policy {CR}",
    "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-unless-permit",
    "NoticeExpression": [{"Id": "urn:example:notice", "AppliesTo": "Permit",
                          "AttributeAssignmentExpression": [
                              {"AttributeId": "urn:example:a", "Expression": {"Value": f"notice {CR}"}}]}],
    "CombinerInput": [{"Rule": {
        "Id": "r", "Effect": "Permit", "Description": f"rule {CR}",
        "Condition": {"Apply": {"FunctionId": "urn:oasis:names:tc:acal:1.0:function:string-equal",
                                "Argument": [{"Value": f"literal {CR}"}, {"Value": f"literal {CR}"}]}}}}],
}}
REQUEST = {"Request": {"RequestEntity": [{
    "Category": SUBJ,
    "RequestAttribute": [{"AttributeId": "urn:example:a", "Value": [f"value {CR}"]}],
    "Content": {"MediaType": "application/yaml", "Body": f"text: \"{json.dumps(CR)[1:-1]}\"\r\nk: v\r\n"},
}]}}
RESPONSE = {"Response": {"Result": [{
    "Decision": "Indeterminate",
    "Status": {"StatusCode": {"Value": "urn:oasis:names:tc:acal:1.0:status:processing-error"},
               "StatusMessage": f"message {CR}"},
}]}}


@pytest.mark.parametrize("document", [POLICY, REQUEST, RESPONSE], ids=["policy", "request", "response"])
def test_a_carriage_return_survives_xacml_and_back(tmp_path, document):
    xml = write_to_string(document, "xacml", source="jacal")
    assert "\r" not in xml and "&#13;" in xml
    path = tmp_path / "out.xml"
    path.write_text(xml, encoding="utf-8", newline="")
    back = load(str(path), "xacml")
    jacal = tmp_path / "back.json"
    jacal.write_text(write_to_string(back, "jacal", source="xacml"), encoding="utf-8")
    assert load(str(jacal), "jacal") == load_document(tmp_path, document)


def load_document(tmp_path, document):
    path = tmp_path / "in.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return load(str(path), "jacal")


@pytest.mark.parametrize("char", ["\x01", "\x1f", "\ufffe", "\ud800"])
def test_a_character_xml_cannot_carry_is_refused_by_name(char):
    doc = json.loads(json.dumps(POLICY))
    doc["Policy"]["Description"] = f"x{char}y"
    with pytest.raises(XACMLWriterError, match=f"U\\+{ord(char):04X}.*XML cannot carry"):
        write_to_string(doc, "xacml", source="jacal")
    # JSON and YAML can escape it.
    write_to_string(doc, "jacal", source="jacal")
