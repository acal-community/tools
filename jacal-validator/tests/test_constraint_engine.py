"""Unit tests for the constraint-catalog evaluator itself, using synthetic catalogs.

These pin how the evaluator reads the catalog notation, independent of whichever spec
version the fixture suite runs against. The same tests exist, word for word, in both
validators: the evaluator constrains the ACAL model, not one serialization of it.
"""
from __future__ import annotations

from jacal_validator.constraints import evaluate


def _rule_ids(issues):
    return [i.rule_id for i in issues]


# ---------------------------------------------------------------------------
# Coverage: a rule that was not evaluated is never reported as evaluated
# ---------------------------------------------------------------------------

def test_unknown_rule_kind_is_reported_and_counted_as_skipped():
    catalog = {"Rule": [{"Id": "future-rule", "Kind": "someKindFromALaterCatalog"}]}

    issues, total, evaluated, skipped = evaluate({}, catalog)

    assert (total, evaluated, skipped) == (1 + _supplementary_count(), _supplementary_count(), 1)
    assert "jacal-skip:future-rule" in _rule_ids(issues)
    assert any("someKindFromALaterCatalog" in i.message for i in issues)


def test_rule_that_raises_is_counted_as_skipped_not_evaluated():
    # A path without '$' and without ObjectLocations is malformed: evaluating it raises.
    catalog = {"Rule": [{
        "Id": "broken-rule",
        "Kind": "uniqueByProperty",
        "AppliesTo": {"CollectionPath": "Policy.Parameter"},
        "KeyProperties": ["Name"],
    }]}

    issues, total, evaluated, skipped = evaluate({"Policy": {"Parameter": []}}, catalog)

    assert skipped == 1
    assert evaluated == total - 1
    assert "jacal-eval-error:broken-rule" in _rule_ids(issues)


def test_empty_catalog_evaluates_only_supplementary_checks():
    issues, total, evaluated, skipped = evaluate({}, {"Rule": []})

    assert (total, evaluated, skipped) == (_supplementary_count(),) * 2 + (0,)
    assert issues == []


def _supplementary_count() -> int:
    from jacal_validator.constraints import _SUPPLEMENTARY_CHECKS
    return len(_SUPPLEMENTARY_CHECKS)


# ---------------------------------------------------------------------------
# Path notation
# ---------------------------------------------------------------------------

from jacal_validator.constraints import eval_path  # noqa: E402

_NESTED = {
    "Policy": {
        "PolicyId": "outer",
        "PolicyIssuer": {"Attribute": [{"AttributeId": "a"}]},
        "CombinerInput": [
            {"Policy": {"PolicyId": "inner", "PolicyIssuer": {"Attribute": [{"AttributeId": "b"}]}}},
            {"Rule": {"Id": "r1"}},
        ],
    }
}


def test_descent_reaches_every_depth_including_inside_a_match():
    ids = [p["PolicyId"] for _, p in eval_path(_NESTED, "$..Policy")]
    assert ids == ["outer", "inner"]


def test_descent_selects_the_items_of_a_sequence_value():
    bundle = {"Bundle": {"Policy": [{"PolicyId": "p1"}, {"PolicyId": "p2"}]}}
    assert eval_path(bundle, "$..Policy") == [
        ("$.Bundle.Policy[0]", {"PolicyId": "p1"}),
        ("$.Bundle.Policy[1]", {"PolicyId": "p2"}),
    ]


def test_descent_may_be_followed_by_further_steps():
    found = eval_path(_NESTED, "$..Policy.PolicyIssuer.Attribute[]")
    assert [a["AttributeId"] for _, a in found] == ["a", "b"]
    assert found[1][0] == "$.Policy.CombinerInput[0].Policy.PolicyIssuer.Attribute[0]"


# ---------------------------------------------------------------------------
# ObjectLocations scoping
# ---------------------------------------------------------------------------

_PARAM_RULE = {
    "Id": "policy-parameter-name-unique",
    "Kind": "uniqueByProperty",
    "AppliesTo": {"ObjectLocations": ["$..Policy"], "CollectionPath": "Parameter"},
    "KeyProperties": ["Name"],
}


def test_relative_collection_is_checked_once_per_located_object():
    doc = {"Bundle": {"Policy": [
        {"PolicyId": "p1", "Parameter": [{"Name": "x"}, {"Name": "x"}]},
        {"PolicyId": "p2", "Parameter": [{"Name": "x"}]},  # same name, different policy: fine
    ]}}

    issues, *_ = evaluate(doc, {"Rule": [_PARAM_RULE]})

    hits = [i for i in issues if i.rule_id == "jacal:policy-parameter-name-unique"]
    assert [i.path for i in hits] == ["$.Bundle.Policy[0].Parameter[1]"]


def test_relative_collection_reaches_a_nested_policy():
    doc = {"Policy": {"PolicyId": "outer", "CombinerInput": [
        {"Policy": {"PolicyId": "inner", "Parameter": [{"Name": "y"}, {"Name": "y"}]}},
    ]}}

    issues, *_ = evaluate(doc, {"Rule": [_PARAM_RULE]})

    assert [i.path for i in issues if i.rule_id == "jacal:policy-parameter-name-unique"] == [
        "$.Policy.CombinerInput[0].Policy.Parameter[1]"
    ]


def test_relative_expression_path_is_scoped_by_object_locations():
    rule = {
        "Id": "no-nested",
        "Kind": "noNestedExpressionKind",
        "AppliesTo": {
            "ObjectLocations": ["$.SharedVariableDefinition", "$.Bundle.SharedVariableDefinition[]"],
            "ExpressionPath": "Expression",
        },
        "ProhibitedWrapperKey": "Forbidden",
    }
    doc = {"SharedVariableDefinition": {"Id": "s", "Expression": {"Apply": {"Argument": [{"Forbidden": {}}]}}}}

    issues, *_ = evaluate(doc, {"Rule": [rule]})

    assert [i.path for i in issues if i.rule_id == "jacal:no-nested"] == [
        "$.SharedVariableDefinition.Expression.Apply.Argument[0].Forbidden"
    ]


# ---------------------------------------------------------------------------
# Supplementary checks and the catalog rules they back up
# ---------------------------------------------------------------------------

def test_a_finding_reported_by_both_the_catalog_and_a_supplementary_check_appears_once():
    rule = {
        "Id": "shortidset-shortid-name-unique",
        "Kind": "uniqueByProperty",
        "AppliesTo": {"CollectionPath": "$.ShortIdSet.ShortId"},
        "KeyProperties": ["Name"],
        "Provenance": {"ACALSection": "9.9"},
    }
    doc = {"ShortIdSet": {"Id": "s", "ShortId": [{"Name": "a", "Value": "x"}, {"Name": "a", "Value": "y"}]}}

    issues, *_ = evaluate(doc, {"Rule": [rule]})

    dup = [i for i in issues if i.rule_id == "jacal:shortidset-shortid-name-unique"]
    assert len(dup) == 1


def test_a_supplementary_finding_the_catalog_missed_is_kept_with_the_catalog_provenance():
    rule = {
        "Id": "shortidset-shortid-name-unique",
        "Kind": "uniqueByProperty",
        # An old-catalog path that reaches no real document form.
        "AppliesTo": {"CollectionPath": "$.ShortIdSet[].ShortId"},
        "KeyProperties": ["Name"],
        "Provenance": {"ACALSection": "9.9"},
    }
    doc = {"ShortIdSet": {"Id": "s", "ShortId": [{"Name": "a", "Value": "x"}, {"Name": "a", "Value": "y"}]}}

    issues, *_ = evaluate(doc, {"Rule": [rule]})

    dup = [i for i in issues if i.rule_id == "jacal:shortidset-shortid-name-unique"]
    assert len(dup) == 1
    assert dup[0].spec_ref == "ACAL §9.9"


def test_graph_findings_carry_the_node_path():
    rule = {
        "Id": "shortidset-reference-acyclic",
        "Kind": "graphMustBeAcyclic",
        "AppliesTo": {
            "NodeIdentityProperty": "Id",
            "ReferencePath": "ShortIdSetReference",
            "ObjectLocations": ["$.ShortIdSet", "$.Bundle.ShortIdSet[]"],
        },
    }
    doc = {"Bundle": {"ShortIdSet": [
        {"Id": "a", "ShortIdSetReference": ["b"]},
        {"Id": "b", "ShortIdSetReference": ["a"]},
    ]}}

    issues, *_ = evaluate(doc, {"Rule": [rule]})

    cyc = [i for i in issues if i.rule_id == "jacal:shortidset-reference-acyclic"]
    assert cyc and cyc[0].path == "$.Bundle.ShortIdSet[0]"
