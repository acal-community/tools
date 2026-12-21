"""Fixture tests for xacml-validator.

VALID fixtures pass the schemas and every constraint: PASS (exit 0), with every catalog rule
and supplementary check evaluated.
INCOMPLETE fixtures pass what could be evaluated but leave a constraint unevaluated (exit 2),
for example a reference to a definition in another file; --include completes them.

INVALID fixtures name the exact set of rule ids their errors must carry. An exact set, not
"some error", so that a fixture written for one assertion cannot pass by tripping another.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from xacml_validator.base import Severity
from xacml_validator.validator import validate

FIXTURES = Path(__file__).parent / "fixtures"

VALID: dict[str, str] = {
    "policy-simple.xml": "Policy with one Rule",
    "policy-xpath-defaults.xml": "Policy with one XPathPolicyDefaults",
    "policy-issuer.xml": "Policy with a PolicyIssuer carrying one Attribute",
    "request-xpath-defaults.xml": "Request with one XPathRequestDefaults",
    "request-attributes-differ-by-issuer.xml": "same AttributeId and DataType, different Issuer",
    "request-multirequests.xml": "MultiRequests whose references name different entity sets",
    "response-result-entity.xml": "Response with a ResultEntity",
    "bundle.xml": "Bundle with a Policy and a PolicyReference",
    "shortidset.xml": "ShortIdSet document",
    "policy-jsonpath-selector.xml": "Policy with a JSONPath profile selector",
    "shared-variable-definition.xml": "SharedVariableDefinition document",
    "untyped-values-take-their-argument-type.xml": "untyped Values typed by their function argument",
    "request-entity-value.xml": "Request attribute whose value is an entity",
    "bundle-untyped-parameter-argument.xml": "untyped PolicyReference argument typed by its Parameter",
}

# One fixture per xs:assert in the core schema, then identity constraints, structure, and
# documents that are not XACML 4.0 at all.
INVALID: dict[str, set[str]] = {
    "assert-policy-defaults-duplicate.xml": {"xsd:assert:PolicyType"},
    "assert-request-defaults-duplicate.xml": {"xsd:assert:RequestType"},
    # The xs:unique beside the assertion fires too: both see the same DataType once the
    # schema's default applies. The assertion is the check that also holds without Issuer.
    "assert-request-attribute-duplicate-default-datatype.xml": {
        "xsd:assert:RequestEntityType",
        "xsd:unique:RequestEntity_RequestAttribute_AttributeId-DataType-Issuer",
    },
    "assert-result-entity-attribute-duplicate.xml": {
        "xsd:assert:ResultEntityType",
        "xsd:unique:ResultEntity_Attribute_AttributeId-DataType-Issuer",
    },
    "assert-policy-issuer-attribute-duplicate.xml": {
        "xsd:assert:EntityType",
        "xsd:unique:PolicyIssuer_Attribute_AttributeId-DataType-Issuer",
    },
    "assert-policy-issuer-empty.xml": {"xsd:assert:EntityType"},
    "assert-multirequests-same-entity-set.xml": {"xsd:assert:MultiRequestsType"},
    "assert-status-detail-empty.xml": {"xsd:assert:StatusDetailType"},
    "assert-bundle-policyreference-without-policy.xml": {"xsd:assert:BundleType"},
    "key-duplicate-rule-id.xml": {"xsd:key:Policy_Rule_Id"},
    "keyref-unknown-request-entity.xml": {"xsd:keyref:Request_RequestEntityReference"},
    "structure-rule-with-target.xml": {"xsd:group"},
    "structure-missing-version.xml": {"xsd:attributegroup"},
    "structure-xsi-type-unknown.xml": {"xsd:xsi-type"},
    "xacml3-policy.xml": {"xml:not-xacml-4.0"},
    "no-namespace.xml": {"xml:not-xacml-4.0"},
    "dtd-entity.xml": {"xml:forbidden-construct"},
    "malformed.xml": {"xml:parse"},
    # Schema-valid XML, but not an ACAL document.
    "rule-fragment.xml": {"xml:fragment-root"},
    # Schema-valid, caught only by the model rules (comparison after short-identifier expansion).
    "catalog-duplicate-attribute-after-expansion.xml": {"xacml:request-attribute-id-unique-within-entity"},
    "catalog-short-identifier-unresolved.xml": {"xacml:short-identifier-resolves"},
    "catalog-policyid-not-an-absolute-uri.xml": {"xacml:uri-values-are-valid"},
    "catalog-bag-in-single-value-function.xml": {"xacml:no-bag-in-single-value-function"},
    "catalog-single-value-in-bag-argument.xml": {"xacml:bag-argument-is-bag"},
    "catalog-untyped-value-not-its-argument-type.xml": {"xacml:value-representation-matches-datatype"},
    "catalog-explicit-datatype-not-its-argument-type.xml": {"xacml:function-argument-datatype"},
    "catalog-identifier-collapses-to-a-duplicate.xml": {"xacml:request-attribute-id-unique-within-entity"},
    "catalog-integer-text-with-whitespace.xml": {"xacml:value-representation-matches-datatype"},
    "catalog-entity-value-empty.xml": {"xacml:value-representation-matches-datatype"},
    "catalog-content-json-duplicate-names.xml": {"xacml:content-body"},
    "catalog-body-form-for-media-type.xml": {"xacml:document-form"},
}

INCOMPLETE: dict[str, tuple[str, str]] = {
    # fixture -> (the rule left unevaluated, the --include file that completes it)
    "external-shared-variable.xml": (
        "xacml-skip:sharedvariablereference-argument-datatype-agreement", "shared-variable.xml",
    ),
}


def _errors(result) -> set[str]:
    return {i.rule_id for i in result.issues if i.severity == Severity.ERROR}


@pytest.mark.parametrize("name", sorted(VALID))
def test_valid_fixture_passes_every_constraint(name, schema_paths):
    result = validate(FIXTURES / "valid" / name, **schema_paths)
    assert result.valid, [i.message for i in result.issues]
    assert not result.incomplete, [i.message for i in result.issues]
    assert result.constraints_evaluated == result.constraints_total > 0


@pytest.mark.parametrize("name", sorted(INCOMPLETE))
def test_incomplete_fixture_names_what_include_would_complete(name, schema_paths):
    rule, include = INCOMPLETE[name]
    result = validate(FIXTURES / "incomplete" / name, **schema_paths)
    assert result.valid and result.incomplete
    assert rule in {i.rule_id for i in result.issues}
    completed = validate(FIXTURES / "incomplete" / name,
                         include_paths=[FIXTURES / "include" / include], **schema_paths)
    assert completed.valid and not completed.incomplete, [i.message for i in completed.issues]


@pytest.mark.parametrize("name", sorted(INVALID))
def test_invalid_fixture_fails_with_exactly_its_rules(name, schema_paths):
    result = validate(FIXTURES / "invalid" / name, **schema_paths)
    assert not result.valid
    assert _errors(result) == INVALID[name]
    # The model rules run only on a document that passed the schemas.
    if not any(r.startswith("xacml:") for r in INVALID[name]):
        assert result.constraints_total == 0


def test_every_fixture_file_is_listed():
    on_disk = {p.name for p in (FIXTURES / "valid").glob("*.xml")}
    assert on_disk == set(VALID)
    on_disk = {p.name for p in (FIXTURES / "invalid").glob("*.xml")}
    assert on_disk == set(INVALID)
    on_disk = {p.name for p in (FIXTURES / "incomplete").glob("*.xml")}
    assert on_disk == set(INCOMPLETE)


def test_document_root_is_not_a_fragment(schema_paths):
    result = validate(FIXTURES / "valid" / "policy-simple.xml", **schema_paths)
    assert "xml:fragment-root" not in {i.rule_id for i in result.issues}


def test_foreign_xacml_gets_a_conversion_hint(schema_paths):
    result = validate(FIXTURES / "invalid" / "xacml3-policy.xml", **schema_paths)
    (issue,) = result.issues
    assert "earlier XACML version" in issue.message
    assert issue.hint and "acal-convert" in issue.hint


def test_profiles_are_detected(schema_paths):
    xpath = validate(FIXTURES / "valid" / "policy-xpath-defaults.xml", **schema_paths)
    plain = validate(FIXTURES / "valid" / "policy-simple.xml", **schema_paths)
    jsonpath = validate(FIXTURES / "valid" / "policy-jsonpath-selector.xml", **schema_paths)
    assert xpath.profiles == ["xpath"]
    assert jsonpath.profiles == ["jsonpath"]
    assert plain.profiles == []


def test_spec_examples_pass_the_schemas(spec_dir, schema_paths):
    """The specification's own XML examples are positives. Non-ACAL sample data is skipped."""
    examples = [
        p for p in sorted((spec_dir / "examples").rglob("*.xml"))
        if "xacml:4.0" in p.read_text(encoding="utf-8")
    ]
    assert examples, "no XACML 4.0 examples found in the spec checkout"
    for path in examples:
        result = validate(path, **schema_paths)
        assert result.valid, (path.name, [i.message for i in result.issues])


def test_an_unusable_catalog_is_a_tool_error_even_for_an_invalid_document(schema_paths, tmp_path):
    from xacml_validator.validator import SchemaLoadError

    broken = tmp_path / "catalog.yaml"
    broken.write_text("Rule: []\n", encoding="utf-8")
    paths = dict(schema_paths, core_constraints_path=broken)
    with pytest.raises(SchemaLoadError, match="lists no rules"):
        validate(FIXTURES / "invalid" / "key-duplicate-rule-id.xml", **paths)


def test_body_content_with_the_xml_prefix_is_read(tmp_path, schema_paths):
    # The xml: prefix is bound in every document and is never declared (XML Namespaces 1.0, 3).
    doc = tmp_path / "r.xml"
    doc.write_text(
        '<Request xmlns="urn:oasis:names:tc:xacml:4.0:core:schema"><RequestEntity '
        'Category="urn:oasis:names:tc:acal:1.0:attribute-category:resource"><Content>'
        '<Body><record xmlns="urn:example:r" xml:lang="en"/></Body></Content>'
        '</RequestEntity></Request>', encoding="utf-8")
    result = validate(doc, **schema_paths)
    assert result.valid and not result.incomplete, [i.message for i in result.issues]
