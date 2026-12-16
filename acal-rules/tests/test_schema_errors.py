"""Schema errors are explained at the failing place, without quoting the document."""
from __future__ import annotations

import pytest

from acal_rules.schema_errors import excerpt, explain

jsonschema = pytest.importorskip("jsonschema")

SCHEMA = {
    "$defs": {
        "PolicyDocument": {"type": "object", "required": ["Policy"], "additionalProperties": False,
                           "properties": {"Policy": {"$ref": "#/$defs/PolicyType"}}},
        "BundleDocument": {"type": "object", "required": ["Bundle"], "additionalProperties": False,
                           "properties": {"Bundle": {"type": "object"}}},
        "PolicyType": {"type": "object", "required": ["PolicyId", "Version"],
                       "additionalProperties": False,
                       "properties": {"PolicyId": {"type": "string"}, "Version": {"type": "string"},
                                      "Tags": {"type": "array", "uniqueItems": True}}},
    },
    "oneOf": [{"$ref": "#/$defs/PolicyDocument"}, {"$ref": "#/$defs/BundleDocument"}],
}


def _explain(doc):
    validator = jsonschema.Draft202012Validator(SCHEMA)
    return [c for e in validator.iter_errors(doc) for c in explain(e)]


def test_the_meant_alternative_is_followed_to_the_cause():
    causes = _explain({"Policy": {"PolicyId": "urn:x", "Version": "1", "Bogus": 1}})
    assert [(c.path, c.message) for c in causes] == [("$.Policy", "unexpected property 'Bogus'")]


def test_missing_required_property_is_reported_where_it_is_missing():
    causes = _explain({"Policy": {"PolicyId": "urn:x"}})
    assert [(c.path, c.message) for c in causes] == [("$.Policy", "'Version' is a required property")]


def test_an_unknown_root_names_the_allowed_forms():
    (cause,) = _explain({"PolicySet": {"PolicySetId": "x" * 500}})
    assert cause.path == "$"
    assert cause.message.endswith("matches none of the forms allowed here: Policy, Bundle")
    assert "x" * 100 not in cause.message


def test_repeated_items_are_named():
    (cause,) = _explain({"Policy": {"PolicyId": "urn:x", "Version": "1", "Tags": ["a", "b", "a"]}})
    assert cause.path == "$.Policy.Tags" and cause.message.startswith("repeats 'a'")


def test_excerpt_never_quotes_a_large_value():
    assert len(excerpt({"k": "v" * 1000})) < 80
    assert excerpt("short") == "'short'"
