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
