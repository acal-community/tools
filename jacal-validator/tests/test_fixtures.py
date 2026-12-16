"""Parametrized fixture tests for jacal-validator.

Three categories:
  VALID   — expect PASS   (exit 0: valid=True, incomplete=False)
  INVALID — expect FAIL   (exit 1: valid=False)
  INCOMPLETE — expect INCOMPLETE (exit 2: valid=True, incomplete=True)

Invalid fixtures are sub-divided by where the error is caught:
  STRUCTURAL: rejected by the JSON Schema (rule_id starts with 'jsonschema:')
  CONSTRAINT: rejected by the constraint catalog (rule_id starts with 'jacal:')
  JSON:       rejected by the JSON conformance linter (rule_id starts with 'json:')

DataType agreement constraints that are structurally prevented in JACAL
(never fire for valid documents due to schema dependentSchemas):
  - attribute-valuetype-datatype-agreement
  - requestattribute-valuetype-datatype-agreement
  - attributeassignment-valuetype-datatype-agreement
  - parameter-valuetype-datatype-agreement
  - sharedvariablereference-argument-datatype-agreement
  - policyreference-argument-datatype-agreement (produces skip warning for external refs)
"""
from __future__ import annotations

from pathlib import Path

import pytest

from jacal_validator.base import Severity
from jacal_validator.schemas import SCHEMA_FILES
from jacal_validator.validator import validate

FIXTURE_DIR = Path(__file__).parent / "fixtures"

# ---------------------------------------------------------------------------
# Valid fixtures — must PASS with ≥38 constraints evaluated, 0 skipped
# ---------------------------------------------------------------------------
VALID_FIXTURES: dict[str, str] = {
    "ex01-rule-simple-permit.json": "simple Rule with Permit effect",
    "ex02-rule-short-identifiers.json": "Rule using short identifiers",
    "ex03-bundle-shared-variable.json": "Bundle with SharedVariableDefinition",
    "ex04-bundle-parameterized-sharedvar.json": "Bundle with parameterised shared variable",
    "ex05-request-multirequests.json": "Request with MultiRequests",
    "ex06-response-missing-attribute.json": "Response with missing-attribute status",
    "ex07-policy-notice-expression.json": "Policy with NoticeExpression",
    "ex08-policy-nested-policies.json": "Policy with nested Policy in CombinerInput",
    "ex09-policy-xpath-defaults.json": "Policy with XPath profile",
    "ex10-policy-jsonpath-selector.json": "Policy with JSONPath profile",
    "ex11-request-xpath-defaults.json": "Request with XPathRequestDefaults and Content",
    "ex12-policy-xpath-entity-attribute-selector.json": "Policy with XPathEntityAttributeSelector",
    "ex13-policy-dual-profile.json": "Policy with XPath and JSONPath profiles active simultaneously",
    "ex14-policy-issuer.json": "Policy with PolicyIssuer",
    "ex15-bundle-named-argument.json": "Bundle with NamedArgument in SharedVariableReference",
    "ex16-response-full.json": "Response with Status, Notice, ResultEntity, and ApplicablePolicyReference",
    "ex17-bundle-user-shortids.json": "Bundle with user-defined ShortIds and multi-set reference chain",
    # Duplicate notice Ids are permitted after an upstream spec change.
    "ex18-notice-duplicate-ids-rule.json": "duplicate NoticeExpression Ids in a Rule (permitted)",
    "ex19-notice-duplicate-ids-policy.json": "duplicate NoticeExpression Ids in a Policy (permitted)",
    "ex20-notice-duplicate-ids-result.json": "duplicate Notice Ids in a Result (permitted)",
}

# ---------------------------------------------------------------------------
# Invalid fixtures — must FAIL (at least one ERROR issue)
#
# Structural: JSON Schema rejects the document before constraint evaluation
# ---------------------------------------------------------------------------
STRUCTURAL_INVALID_FIXTURES: dict[str, str] = {
    "err01-unknown-toplevel-key.json": "unknown top-level key (PolicySet not a valid form)",
    "err02-missing-required-fields.json": "missing required fields in Policy",
    "err03-rule-with-target.json": "Rule.Target is forbidden (additionalProperties)",
    "err17-bundle-policyreference-without-policy.json": "dependentRequired: Policy required when PolicyReference present",
    "err25-shortidset-reference-repeated-node.json": "uniqueItems: ShortIdSetReference must not repeat entries",
    # An upstream spec change flattened RequestEntityReference to a bare LocalIdentifier
    # list with "uniqueItems": true, so duplicates are rejected structurally, before the
    # constraint layer runs. Since CSD-02 the YAML schema does the same (see YACAL err13).
    "err10-duplicate-requestentityreference-ids.json": "uniqueItems: RequestEntityReference must not repeat ids",
    # BundleType is closed (since CSD-02; it was open in the JSON schema before). Paired
    # with YACAL err58.
    "err49-bundle-unknown-property.json": "additionalProperties: BundleType is closed",
}

# Constraint: semantic rule from the catalog or supplementary checker
CONSTRAINT_INVALID_FIXTURES: dict[str, str] = {
    "err48-policyid-not-an-absolute-uri.json": "jacal:uri-values-are-valid",
    "err46-requestattribute-string-under-integer.json": "jacal:value-representation-matches-datatype",
    "err47-policyissuer-boolean-under-string.json": "jacal:value-representation-matches-datatype",
    # NOTE: notice-Id uniqueness constraints were removed upstream. The former
    # err04 / err28 / err29 fixtures are now valid (see VALID_FIXTURES, ex18–ex20).
    "err05-bundle-duplicate-policy-ids.json": "jacal:bundle-policy-policyid-unique",
    "err06-duplicate-rule-ids.json": "jacal:rule-id-unique-within-policy",
    "err07-duplicate-shortid-names.json": "jacal:bundle-shortidset-shortid-name-unique",
    "err08-request-duplicate-entity-ids.json": "jacal:request-entity-id-unique",
    "err38-bag-in-single-value-function.json": "jacal:no-bag-in-single-value-function",
    "err50-bag-in-string-starts-with.json": "jacal:no-bag-in-single-value-function",
    "err51-function-arity.json": "jacal:function-arity",
    "err09-request-duplicate-attribute-ids.json": "jacal:request-attribute-id-unique-within-entity",
    # err10 moved to STRUCTURAL_INVALID_FIXTURES — see the note there.
    "err11-requestentityreference-unresolved.json": "jacal:requestreference-requestentityreference-resolves",
    "err12-requestreference-duplicate-entity-id-set.json": "jacal:multirequests-requestreference-unique-by-entity-id-set",
    "err13-statusdetail-forbidden-for-ok.json": "jacal:statusdetail-forbidden-for-ok",
    "err14-statusdetail-forbidden-for-syntax-error.json": "jacal:statusdetail-forbidden-for-syntax-error",
    "err15-statusdetail-forbidden-for-processing-error.json": "jacal:statusdetail-forbidden-for-processing-error",
    # CSD-02 closed StatusDetail, so an unknown key is now rejected by the schema; the
    # constraint's remaining job is the required MissingAttributeDetail.
    "err16-statusdetail-missing-attribute-without-detail.json": "jacal:statusdetail-missing-attribute-shape",
    "err18-bundle-duplicate-shortidset-ids.json": "jacal:bundle-shortidset-id-unique",
    "err19-bundle-duplicate-sharedvariable-ids.json": "jacal:bundle-sharedvariabledefinition-id-unique",
    "err20-policy-duplicate-parameter-names.json": "jacal:policy-parameter-name-unique",
    "err21-sharedvariable-duplicate-parameter-names.json": "jacal:shared-variable-parameter-name-unique",
    "err22-policy-duplicate-variable-ids.json": "jacal:policy-variable-id-scoped-unique",
    "err23-rule-duplicate-variable-ids.json": "jacal:rule-variable-id-scoped-unique",
    "err24-shortidset-reference-cycle.json": "jacal:shortidset-reference-acyclic",
    "err26-sharedvariable-reference-cycle.json": "jacal:shared-variable-reference-acyclic",
    "err27-sharedvariable-contains-variablereference.json": "jacal:shared-variable-definition-no-variable-reference",
    "err30-result-duplicate-resultentity-categories.json": "jacal:result-resultentity-category-unique",
    "err31-result-duplicate-applicablepolicyreference-ids.json": "jacal:result-applicablepolicyreference-id-unique",
    "err32-resultentity-duplicate-attribute-ids.json": "jacal:resultentity-attribute-attributeid-unique",
    "err37-shortidset-indirect-revisit.json": "jacal:shortidset-reference-no-repeat",
    "err39-missingattributedetail-datatype-mismatch.json": "jacal:missingattributedetail-valuetype-datatype-agreement",
    "err40-quantified-iterant-not-boolean.json": "jacal:quantified-iterant-valuetype-datatype-boolean",
    "err41-xpath-version-unsupported.json": "jacal:xpath-version-supported",
    # CSD-02 dropped the schema's ban on a DataType here, so a mismatch is now caught by the
    # catalog's agreement rule rather than structurally.
    "err33-parameter-expression-valuetype-datatype-mismatch.json": "jacal:parameter-valuetype-datatype-agreement",
    # Since CSD-02 the JACAL schema admits a typed value in each of these positions, so the
    # catalog's DataType-agreement rules are reachable and need their own error fixtures.
    "err42-policyissuer-attribute-valuetype-datatype-mismatch.json": "jacal:attribute-valuetype-datatype-agreement",
    "err43-requestattribute-valuetype-datatype-mismatch.json": "jacal:requestattribute-valuetype-datatype-agreement",
    "err44-attributeassignment-valuetype-datatype-mismatch.json": "jacal:attributeassignment-valuetype-datatype-agreement",
    "err45-sharedvariablereference-argument-datatype-mismatch.json": "jacal:sharedvariablereference-argument-datatype-agreement",
}



# JSON conformance: caught before schema or constraint evaluation
JSON_INVALID_FIXTURES: dict[str, str] = {
    "err34-json-duplicate-key.json": "json:duplicate-key",
    "err35-json-comment.json": "json:comment",
    "err36-json-trailing-comma.json": "json:trailing-comma",
}

# ---------------------------------------------------------------------------
# Incomplete fixtures — must return valid=True but incomplete=True (rc=2)
# ---------------------------------------------------------------------------
INCOMPLETE_FIXTURES: dict[str, str] = {
    "inc01-policyreference-external-policy.json": "jacal-skip:policyreference-argument-datatype-agreement",
    "inc02-sharedvariablereference-external.json": "jacal-skip:sharedvariablereference-argument-datatype-agreement",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run(fixture_dir: str, filename: str, store) -> "ValidationResult":  # noqa: F821
    path = FIXTURE_DIR / fixture_dir / filename
    return validate(
        json_path=path,
        core_structure_path=store.resolve(SCHEMA_FILES["core_structure"]),
        core_constraints_path=store.resolve(SCHEMA_FILES["core_constraints"]),
        xpath_structure_path=store.resolve(SCHEMA_FILES["xpath_structure"]),
        jsonpath_structure_path=store.resolve(SCHEMA_FILES["jsonpath_structure"]),
    )


def _error_rule_ids(result) -> list[str]:
    return [i.rule_id for i in result.issues if i.severity == Severity.ERROR]


def _skip_rule_ids(result) -> list[str]:
    return [
        i.rule_id for i in result.issues
        if (i.rule_id or "").startswith("jacal-skip:")
    ]


# ---------------------------------------------------------------------------
# Test: valid fixtures
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("filename,description", VALID_FIXTURES.items(), ids=list(VALID_FIXTURES))
def test_valid_fixture_passes(filename: str, description: str, store) -> None:
    result = _run("valid", filename, store)
    assert result.valid, (
        f"{filename} ({description}) should be valid but got errors:\n"
        + "\n".join(f"  {i.rule_id}: {i.message}" for i in result.issues if i.severity == Severity.ERROR)
    )
    assert not result.incomplete, f"{filename} should be complete (no cross-document refs)"
    assert result.constraints_evaluated >= 38, (
        f"{filename}: expected ≥38 constraints evaluated, got {result.constraints_evaluated}"
    )
    assert result.constraints_skipped == 0, f"{filename}: expected 0 skipped, got {result.constraints_skipped}"


# ---------------------------------------------------------------------------
# Test: structural invalid fixtures
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("filename,description", STRUCTURAL_INVALID_FIXTURES.items(), ids=list(STRUCTURAL_INVALID_FIXTURES))
def test_structural_invalid_fixture_fails(filename: str, description: str, store) -> None:
    result = _run("invalid", filename, store)
    assert not result.valid, f"{filename} ({description}) should be INVALID but passed"
    error_rules = _error_rule_ids(result)
    assert any(r and r.startswith("jsonschema:") for r in error_rules), (
        f"{filename}: expected a jsonschema: rule_id but got {error_rules}"
    )


# ---------------------------------------------------------------------------
# Test: constraint invalid fixtures
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("filename,expected_rule", CONSTRAINT_INVALID_FIXTURES.items(), ids=list(CONSTRAINT_INVALID_FIXTURES))
def test_constraint_invalid_fixture_fails(filename: str, expected_rule: str, store) -> None:
    result = _run("invalid", filename, store)
    assert not result.valid, f"{filename} should be INVALID but passed"
    error_rules = _error_rule_ids(result)
    assert expected_rule in error_rules, (
        f"{filename}: expected rule_id {expected_rule!r} but got {error_rules}"
    )


# ---------------------------------------------------------------------------
# Test: JSON conformance invalid fixtures
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("filename,expected_rule", JSON_INVALID_FIXTURES.items(), ids=list(JSON_INVALID_FIXTURES))
def test_json_invalid_fixture_fails(filename: str, expected_rule: str, store) -> None:
    result = _run("invalid", filename, store)
    assert not result.valid, f"{filename} should be INVALID but passed"
    error_rules = _error_rule_ids(result)
    assert expected_rule in error_rules, (
        f"{filename}: expected rule_id {expected_rule!r} but got {error_rules}"
    )
    # JSON conformance errors prevent schema/constraint evaluation
    assert result.constraints_total == 0, (
        f"{filename}: constraints should not run after JSON conformance failure"
    )


# ---------------------------------------------------------------------------
# Test: incomplete fixtures
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("filename,expected_skip_rule", INCOMPLETE_FIXTURES.items(), ids=list(INCOMPLETE_FIXTURES))
def test_incomplete_fixture_is_incomplete(filename: str, expected_skip_rule: str, store) -> None:
    result = _run("incomplete", filename, store)
    assert result.valid, (
        f"{filename} should be structurally valid but got errors:\n"
        + "\n".join(f"  {i.rule_id}: {i.message}" for i in result.issues if i.severity == Severity.ERROR)
    )
    assert result.incomplete, f"{filename}: expected incomplete=True (cross-document refs not checked)"
    skip_rules = _skip_rule_ids(result)
    assert expected_skip_rule in skip_rules, (
        f"{filename}: expected skip rule_id {expected_skip_rule!r} but got {skip_rules}"
    )


@pytest.mark.parametrize("filename", sorted(STRUCTURAL_INVALID_FIXTURES))
def test_structural_errors_name_the_place_not_the_document(filename, store):
    """A schema failure is reported where it is, in a message that does not quote the document."""
    result = _run("invalid", filename, store)
    for issue in result.issues:
        if (issue.rule_id or "").startswith("jsonschema:"):
            assert len(issue.message) < 300, issue.message
