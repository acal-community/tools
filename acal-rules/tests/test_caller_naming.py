"""evaluate() names its findings for the caller, and the engine itself is serialization-neutral."""
from __future__ import annotations

from acal_rules.constraints import evaluate

# Two rules with the same Id in one policy: a supplementary check reports it.
DOCUMENT = {"Policy": {
    "PolicyId": "urn:example:p", "Version": "1.0",
    "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides",
    "CombinerInput": [
        {"Rule": {"Id": "r", "Effect": "Permit"}},
        {"Rule": {"Id": "r", "Effect": "Deny"}},
    ],
}}


def _rule_ids(prefix=None, serialization=None):
    kwargs = {}
    if prefix:
        kwargs["prefix"] = prefix
    if serialization:
        kwargs["serialization"] = serialization
    issues, *_ = evaluate(DOCUMENT, {"Rule": []}, **kwargs)
    return issues


def test_rule_ids_take_the_caller_prefix():
    issues = _rule_ids(prefix="xacml", serialization="XACML 4.0")
    assert "xacml:rule-id-unique-within-policy" in [i.rule_id for i in issues]


def test_spec_references_name_the_caller_serialization():
    issues = _rule_ids(prefix="yacal", serialization="YACAL")
    refs = [i.spec_ref for i in issues if i.spec_ref]
    assert refs and all("<SERIALIZATION>" not in r for r in refs)
    assert any(r.startswith("YACAL §") for r in refs)


def test_the_default_names_are_neutral():
    issues = _rule_ids()
    assert all((i.rule_id or "").startswith("acal") for i in issues)
