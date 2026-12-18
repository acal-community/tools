"""XACML 2.0 section 5.38: "If the request context contains multiple subjects with the same
SubjectCategory XML attribute, then they SHALL be treated as if they were one categorized
subject." ACAL allows one RequestEntity per category (ACAL Core 7.33), so such subjects become
one entity. Repeated <Resource> elements are left separate: XACML 2.0 leaves them to its Multiple
Resources profile, which ACAL's repeated categories carry.

The request is shaped like the OASIS conformance test IIA013, which gives one subject two ages.
"""
from __future__ import annotations

import warnings

from acal_core.readers import load

NS = "urn:oasis:names:tc:xacml:2.0:context:schema:os"
ACCESS = "urn:oasis:names:tc:xacml:1.0:subject-category:access-subject"
CODEBASE = "urn:oasis:names:tc:xacml:1.0:subject-category:codebase"
INT = "http://www.w3.org/2001/XMLSchema#integer"
AGE = "urn:example:age"


def _subject(category, attribute_id, value, data_type=INT):
    return (f'<Subject SubjectCategory="{category}"><Attribute AttributeId="{attribute_id}" '
            f'DataType="{data_type}"><AttributeValue>{value}</AttributeValue></Attribute></Subject>')


def _resource(value):
    return ('<Resource><Attribute AttributeId="urn:oasis:names:tc:xacml:1.0:resource:resource-id" '
            'DataType="http://www.w3.org/2001/XMLSchema#string">'
            f'<AttributeValue>{value}</AttributeValue></Attribute></Resource>')


def _request(tmp_path, body):
    path = tmp_path / "r.xml"
    path.write_text(f'<Request xmlns="{NS}">{body}<Action/><Environment/></Request>',
                    encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return load(str(path), "xacml")["Request"]["RequestEntity"]


def _by_category(entities, fragment):
    return [e for e in entities if e["Category"].endswith(fragment)]


def test_subjects_of_one_category_become_one_entity(tmp_path):
    entities = _request(tmp_path, _subject(ACCESS, AGE, 45) + _subject(ACCESS, AGE, 46)
                        + _subject(ACCESS, "urn:example:name", "Bart",
                                   "http://www.w3.org/2001/XMLSchema#string")
                        + _resource("record"))
    (subject,) = _by_category(entities, "access-subject")
    attrs = {a["AttributeId"]: a["Value"] for a in subject["RequestAttribute"]}
    assert attrs == {AGE: [45, 46], "urn:example:name": ["Bart"]}
    assert [e["Category"] for e in entities].count(subject["Category"]) == 1


def test_subjects_of_different_categories_stay_apart(tmp_path):
    entities = _request(tmp_path, _subject(ACCESS, AGE, 45) + _subject(CODEBASE, AGE, 46)
                        + _resource("record"))
    assert len(_by_category(entities, "access-subject")) == 1
    assert len(_by_category(entities, "codebase")) == 1


def test_repeated_resources_stay_apart(tmp_path):
    entities = _request(tmp_path, _subject(ACCESS, AGE, 45) + _resource("a") + _resource("b"))
    assert len(_by_category(entities, "resource")) == 2


def test_a_defaulted_subject_category_merges_with_an_explicit_access_subject(tmp_path):
    """SubjectCategory defaults to access-subject, so the two subjects share a category."""
    entities = _request(tmp_path,
                        '<Subject><Attribute AttributeId="urn:example:age" '
                        f'DataType="{INT}"><AttributeValue>45</AttributeValue></Attribute></Subject>'
                        + _subject(ACCESS, AGE, 46) + _resource("record"))
    (subject,) = _by_category(entities, "access-subject")
    assert {a["AttributeId"]: a["Value"] for a in subject["RequestAttribute"]} == {AGE: [45, 46]}


def test_the_same_attribute_from_another_issuer_stays_a_separate_attribute(tmp_path):
    """A designator selects by AttributeId, DataType and Issuer, so values from different
    issuers must not share a bag."""
    issued = ('<Subject SubjectCategory="{c}"><Attribute AttributeId="{a}" DataType="{t}" '
              'Issuer="{i}"><AttributeValue>{v}</AttributeValue></Attribute></Subject>')
    entities = _request(tmp_path,
                        issued.format(c=ACCESS, a=AGE, t=INT, i="ca-one", v=45)
                        + issued.format(c=ACCESS, a=AGE, t=INT, i="ca-two", v=46)
                        + _resource("record"))
    (subject,) = _by_category(entities, "access-subject")
    by_issuer = {a["Issuer"]: a["Value"] for a in subject["RequestAttribute"]}
    assert by_issuer == {"ca-one": [45], "ca-two": [46]}


def test_xacml3_repeated_categories_stay_separate(tmp_path):
    """XACML 3.0, unlike 2.0, allows several <Attributes> of one Category only under its
    Multiple Decision Profile, and calls them a syntax error otherwise (the <Request> element
    section of XACML 3.0 core); ACAL Core 7.33 says the same of RequestEntity. So they are kept
    apart, one RequestEntity each, as the source has them."""
    path = tmp_path / "r.xml"
    attributes = ('<Attributes Category="urn:oasis:names:tc:xacml:1.0:subject-category:'
                  'access-subject"><Attribute AttributeId="{a}" IncludeInResult="false">'
                  '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">{v}'
                  '</AttributeValue></Attribute></Attributes>')
    path.write_text('<Request xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" '
                    'ReturnPolicyIdList="false" CombinedDecision="false">'
                    + attributes.format(a="urn:example:a", v="1")
                    + attributes.format(a="urn:example:b", v="2") + '</Request>', encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        entities = load(str(path), "xacml")["Request"]["RequestEntity"]
    assert len(_by_category(entities, "access-subject")) == 2


def test_the_same_attribute_with_another_datatype_stays_a_separate_attribute(tmp_path):
    """A designator also selects by DataType, so integer and string values of one AttributeId
    must not share a bag."""
    entities = _request(tmp_path, _subject(ACCESS, AGE, 45)
                        + _subject(ACCESS, AGE, "forty-six", "http://www.w3.org/2001/XMLSchema#string")
                        + _resource("record"))
    (subject,) = _by_category(entities, "access-subject")
    by_type = {a.get("DataType", "string"): a["Value"] for a in subject["RequestAttribute"]}
    assert by_type == {"urn:oasis:names:tc:acal:1.0:data-type:integer": [45], "string": ["forty-six"]}
