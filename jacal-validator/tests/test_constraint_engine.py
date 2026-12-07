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

_VAR_RULE = {
    "Id": "policy-variable-id-scoped-unique",
    "Kind": "uniqueByProperty",
    "AppliesTo": {"ObjectLocations": ["$..Policy"], "CollectionPath": "VariableDefinition"},
    "KeyProperties": ["VariableId"],
    "Provenance": {"ACALSection": "9.9"},
}


def _vars(*ids):
    return [{"VariableId": v, "Expression": {"Value": True}} for v in ids]


def test_a_finding_reported_by_both_the_catalog_and_a_supplementary_check_appears_once():
    # The supplementary variable-scope check also reports a duplicate VariableId.
    doc = {"Bundle": {"Policy": [{"PolicyId": "urn:x:p", "VariableDefinition": _vars("a", "a")}]}}

    issues, *_ = evaluate(doc, {"Rule": [_VAR_RULE]})

    dup = [i for i in issues if i.rule_id == "jacal:policy-variable-id-scoped-unique"]
    assert [i.path for i in dup] == ["$.Bundle.Policy[0].VariableDefinition[1]"]


def test_a_supplementary_finding_the_catalog_has_no_rule_for_is_kept_with_the_catalog_provenance():
    # Overriding an enclosing policy's variable: the catalog states it (ScopeModel) but its
    # uniqueness rule cannot check it, so the supplementary finding stands.
    doc = {"Bundle": {"Policy": [{"PolicyId": "urn:x:outer", "VariableDefinition": _vars("a"),
                                  "CombinerInput": [{"Policy": {"PolicyId": "urn:x:inner",
                                                                "VariableDefinition": _vars("a")}}]}]}}

    issues, *_ = evaluate(doc, {"Rule": [_VAR_RULE]})

    found = [i for i in issues if i.rule_id == "jacal:policy-variable-id-scoped-unique"]
    assert [i.path for i in found] == ["Bundle.Policy[0].CombinerInput[0].Policy.VariableDefinition[0]"]
    assert found[0].spec_ref == "ACAL §9.9"


def test_rule_ids_are_checked_inside_bundle_policies():
    rule = {"Rule": {"Id": "r", "Effect": "Permit"}}
    doc = {"Bundle": {"Policy": [{"PolicyId": "urn:x:p", "CombinerInput": [rule, rule]}]}}

    issues, *_ = evaluate(doc, {"Rule": []})

    assert [i.rule_id for i in issues if "rule-id-unique" in i.rule_id] == ["jacal:rule-id-unique-within-policy"]


def test_an_xpath_selector_counts_as_a_bag():
    doc = {"Policy": {"PolicyId": "urn:x:p", "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit",
        "Condition": {"Apply": {"FunctionId": "urn:oasis:names:tc:acal:1.0:function:string-equal",
                                "Argument": [{"Value": "x"},
                                             {"XPathAttributeSelector": {"Category": "urn:x:c", "Path": "/a"}}]}}}}]}}

    issues, *_ = evaluate(doc, {"Rule": []})

    assert any(i.rule_id == "jacal:no-bag-in-single-value-function" for i in issues)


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


# ---------------------------------------------------------------------------
# propertyFixedValue
# ---------------------------------------------------------------------------

_BOOLEAN = "urn:oasis:names:tc:acal:1.0:data-type:boolean"
_ITERANT_RULE = {
    "Id": "iterant-boolean",
    "Kind": "propertyFixedValue",
    "AppliesTo": {
        "ContainerLocations": ["$..ForAny", "$..ForAll", "$..Select"],
        "ChildExpressionPath": "Iterant.Value",
        "ChildProperty": "DataType",
        "ExpectedValue": _BOOLEAN,
    },
}


def _for_all(iterant):
    return {"Policy": {"CombinerInput": [{"Rule": {"Condition": {"ForAll": {
        "VariableId": "v", "Domain": {}, "Iterant": iterant}}}}]}}


def test_fixed_value_flags_a_different_identifier():
    doc = _for_all({"Value": {"DataType": "urn:example:integer", "Value": "1"}})
    issues, *_ = evaluate(doc, {"Rule": [_ITERANT_RULE]})
    assert [i.path for i in issues if i.rule_id == "jacal:iterant-boolean"] == [
        "$.Policy.CombinerInput[0].Rule.Condition.ForAll.Iterant.Value.DataType"
    ]


def test_fixed_value_accepts_the_constant_and_an_absent_property():
    for iterant in (
        {"Value": {"DataType": _BOOLEAN, "Value": True}},
        {"Value": True},
        {"Apply": {"FunctionId": "{string-equal}"}},
    ):
        issues, *_ = evaluate(_for_all(iterant), {"Rule": [_ITERANT_RULE]})
        assert not [i for i in issues if i.rule_id == "jacal:iterant-boolean"], iterant


_TYPES = {"Id": "urn:x:types", "ShortId": [
    {"Name": "boolean", "Value": _BOOLEAN},
    {"Name": "integer", "Value": "urn:oasis:names:tc:acal:1.0:data-type:integer"},
]}


def _for_all_in_bundle(datatype, refs=("urn:x:types",)):
    policy = _for_all({"Value": {"DataType": datatype, "Value": "1"}})["Policy"]
    policy["ShortIdSetReference"] = list(refs)
    return {"Bundle": {"ShortIdSet": [_TYPES], "Policy": [policy]}}


def _iterant_findings(doc):
    issues, total, evaluated, skipped = evaluate(doc, {"Rule": [_ITERANT_RULE]})
    return [i.rule_id for i in issues if i.rule_id.endswith("iterant-boolean")], skipped


def test_fixed_value_compares_a_short_identifier_by_what_it_evaluates_to():
    assert _iterant_findings(_for_all_in_bundle("{boolean}")) == ([], 0)
    assert _iterant_findings(_for_all_in_bundle("integer")) == (["jacal:iterant-boolean"], 0)


def test_fixed_value_leaves_an_undefined_name_to_short_identifier_resolves():
    found, _ = _iterant_findings(_for_all_in_bundle("{no-such-type}"))
    assert found == []


def test_fixed_value_against_an_unavailable_set_is_incomplete():
    found, skipped = _iterant_findings(_for_all_in_bundle("{boolean}", refs=["urn:x:elsewhere"]))
    assert "jacal-skip:iterant-boolean" in found and skipped >= 1


# ---------------------------------------------------------------------------
# uniqueByProperty key normalization (ACAL Core 7.1.2.3.4, 8.18)
# ---------------------------------------------------------------------------

_ISSUER_ATTR_RULE = {
    "Id": "issuer-attr-unique",
    "Kind": "uniqueByProperty",
    "AppliesTo": {"ObjectLocations": ["$..Policy"], "CollectionPath": "PolicyIssuer.Attribute"},
    "KeyProperties": ["AttributeId", "DataType", "Issuer"],
}
_ROLE = "urn:x:attr:role"
_IDS = {"Id": "urn:x:ids", "ShortId": [
    {"Name": "role", "Value": _ROLE},
    {"Name": "string", "Value": "urn:oasis:names:tc:acal:1.0:data-type:string"},
]}


def _issuer_attrs(*attrs):
    policy = {"PolicyId": "urn:x:p", "Version": "1.0", "CombiningAlgId": "urn:x:alg",
              "ShortIdSetReference": ["urn:x:ids"], "PolicyIssuer": {"Attribute": list(attrs)}}
    return {"Bundle": {"ShortIdSet": [_IDS], "Policy": [policy]}}


def _dups(doc, rule):
    issues, *_ = evaluate(doc, {"Rule": [rule]})
    return [i.path for i in issues if i.rule_id == f"jacal:{rule['Id']}"]


def test_keys_compare_identifiers_after_evaluation():
    doc = _issuer_attrs({"AttributeId": _ROLE, "DataType": "{string}"},
                        {"AttributeId": "{role}", "DataType": "string"})
    assert _dups(doc, _ISSUER_ATTR_RULE) == ["$.Bundle.Policy[0].PolicyIssuer.Attribute[1]"]


def test_an_absent_datatype_equals_the_default_string():
    doc = _issuer_attrs({"AttributeId": _ROLE},
                        {"AttributeId": _ROLE, "DataType": "urn:oasis:names:tc:acal:1.0:data-type:string"})
    assert len(_dups(doc, _ISSUER_ATTR_RULE)) == 1


def test_an_absent_issuer_equals_an_absent_issuer_but_not_a_present_one():
    same = _issuer_attrs({"AttributeId": _ROLE}, {"AttributeId": _ROLE})
    differ = _issuer_attrs({"AttributeId": _ROLE}, {"AttributeId": _ROLE, "Issuer": "someone"})
    assert len(_dups(same, _ISSUER_ATTR_RULE)) == 1
    assert _dups(differ, _ISSUER_ATTR_RULE) == []


_POLICY_ID_RULE = {
    "Id": "bundle-policy-unique",
    "Kind": "uniqueByProperty",
    "AppliesTo": {"CollectionPath": "$.Bundle.Policy"},
    "KeyProperties": ["PolicyId", "Version"],
}


def test_equivalent_versions_are_duplicates_and_different_versions_are_not():
    def bundle(*versions):
        return {"Bundle": {"Policy": [{"PolicyId": "urn:x:p", "Version": v} for v in versions]}}
    assert len(_dups(bundle("1", "1.0"), _POLICY_ID_RULE)) == 1
    assert len(_dups(bundle("1.2", "1.2.0.0"), _POLICY_ID_RULE)) == 1
    assert _dups(bundle("1.0", "1.0.1"), _POLICY_ID_RULE) == []
    assert _dups(bundle("1.10", "1.1"), _POLICY_ID_RULE) == []


# ---------------------------------------------------------------------------
# conditionalPresence compares StatusCode.Value after evaluation
# ---------------------------------------------------------------------------

_OK = "urn:oasis:names:tc:acal:1.0:status:ok"
_FORBID_OK = {
    "Id": "statusdetail-forbidden-for-ok",
    "Kind": "conditionalPresence",
    "AppliesTo": {"ContainerPath": "$.Response.Result[].Status"},
    "WhenPropertyEquals": {"PropertyPath": "StatusCode.Value", "Value": _OK},
    "ForbiddenProperty": "StatusDetail",
}


def test_a_status_code_written_as_a_short_identifier_still_triggers_the_rule():
    doc = {"Response": {
        "ShortIdSetReference": ["urn:x:status"],
        "Result": [{"Decision": "Permit", "Status": {
            "StatusCode": {"Value": "{ok}"}, "StatusDetail": {"Content": [{}]}}}],
    }}
    doc["ShortIdSet"] = {"Id": "urn:x:status", "ShortId": [{"Name": "ok", "Value": _OK}]}
    issues, *_ = evaluate(doc, {"Rule": [_FORBID_OK]})
    assert [i.rule_id for i in issues if i.rule_id.endswith("forbidden-for-ok")] == [
        "jacal:statusdetail-forbidden-for-ok"]


# ---------------------------------------------------------------------------
# noNestedExpressionKind with ExceptReferenceTargets
# ---------------------------------------------------------------------------

_NO_VARREF = {
    "Id": "svd-no-varref",
    "Kind": "noNestedExpressionKind",
    "AppliesTo": {
        "ObjectLocations": ["$.SharedVariableDefinition", "$.Bundle.SharedVariableDefinition[]"],
        "ExpressionPath": "Expression",
    },
    "ProhibitedWrapperKey": "VariableReference",
    "ExceptReferenceTargets": "A Parameter of the same SharedVariableDefinitionType, or the "
                              "quantified variable of an enclosing quantified expression",
}


def _ref(name):
    return {"VariableReference": {"VariableId": name}}


def _svd(expression, params=("p",)):
    return {"SharedVariableDefinition": {
        "Id": "s", "Parameter": [{"Name": n} for n in params], "Expression": expression}}


def _flagged(doc, rule=_NO_VARREF):
    issues, *_ = evaluate(doc, {"Rule": [rule]})
    return [i.path for i in issues if i.rule_id == f"jacal:{rule['Id']}"]


def test_a_reference_to_the_definitions_own_parameter_is_allowed():
    assert _flagged(_svd({"Apply": {"Argument": [_ref("p")]}})) == []


def test_a_reference_to_an_enclosing_quantified_variable_is_allowed():
    expr = {"ForAny": {"VariableId": "x", "Domain": {}, "Iterant": {"Apply": {"Argument": [_ref("x")]}}}}
    assert _flagged(_svd(expr)) == []


def test_a_reference_to_anything_else_is_still_prohibited():
    expr = {"Apply": {"Argument": [
        _ref("policy-variable"),
        {"ForAny": {"VariableId": "x", "Domain": {}, "Iterant": _ref("x")}},
        _ref("x"),  # outside the ForAny that binds it
    ]}}
    assert _flagged(_svd(expr)) == [
        "$.SharedVariableDefinition.Expression.Apply.Argument[0].VariableReference",
        "$.SharedVariableDefinition.Expression.Apply.Argument[2].VariableReference",
    ]


def test_without_the_exception_every_reference_is_prohibited():
    rule = {k: v for k, v in _NO_VARREF.items() if k != "ExceptReferenceTargets"}
    assert len(_flagged(_svd({"Apply": {"Argument": [_ref("p")]}}), rule)) == 1


def test_an_exception_for_another_wrapper_key_is_not_guessed_at():
    rule = dict(_NO_VARREF, ProhibitedWrapperKey="SomethingElse")
    issues, total, evaluated, skipped = evaluate(_svd({}), {"Rule": [rule]})
    assert skipped == 1
    assert "jacal-skip:svd-no-varref" in _rule_ids(issues)


# ---------------------------------------------------------------------------
# conditionalPresence: required StatusDetail keys
# ---------------------------------------------------------------------------

_MISSING_ATTR = "urn:oasis:names:tc:acal:1.0:status:missing-attribute"
_SHAPE_RULE = {
    "Id": "statusdetail-shape",
    "Kind": "conditionalPresence",
    "AppliesTo": {"ContainerPath": "$.Response.Result[].Status"},
    "WhenPropertyEquals": {"PropertyPath": "StatusCode.Value", "Value": _MISSING_ATTR},
    "AllowedStatusDetailKeys": ["MissingAttributeDetail", "Content"],
    "RequiredStatusDetailKeys": ["MissingAttributeDetail"],
}


def _status(detail):
    status = {"StatusCode": {"Value": _MISSING_ATTR}}
    if detail is not None:
        status["StatusDetail"] = detail
    return {"Response": {"Result": [{"Decision": "Indeterminate", "Status": status}]}}


def test_status_detail_without_a_required_key_is_flagged():
    issues, *_ = evaluate(_status({"Content": [{}]}), {"Rule": [_SHAPE_RULE]})
    assert any("lacks ['MissingAttributeDetail']" in i.message for i in issues)


def test_status_detail_with_required_and_allowed_keys_or_absent_passes():
    for detail in ({"MissingAttributeDetail": [{}], "Content": [{}]}, None):
        issues, *_ = evaluate(_status(detail), {"Rule": [_SHAPE_RULE]})
        assert not [i for i in issues if i.rule_id == "jacal:statusdetail-shape"], detail
