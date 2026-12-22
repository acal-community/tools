"""Bag versus single value, checked statically over whole documents."""
from __future__ import annotations

import pytest

from acal_rules.expressions import check_expressions
from acal_rules.shortids import ShortIdSets

FN = "urn:oasis:names:tc:acal:1.0:function:"
DESIGNATOR = {"AttributeDesignator": {
    "Category": "urn:oasis:names:tc:acal:1.0:subject-category:access-subject",
    "AttributeId": "urn:example:attribute:role",
}}


def apply(name, *args):
    return {"Apply": {"FunctionId": FN + name, "Argument": list(args)}}


def value(v="x"):
    return {"Value": v}


def function(name):
    return {"Function": {"Id": FN + name}}


def var(name):
    return {"VariableReference": {"VariableId": name}}


def policy(condition=None, *, variables=None, parameters=None, rule_variables=None, **extra):
    rule = {"Id": "r", "Effect": "Permit"}
    if condition is not None:
        rule["Condition"] = condition
    if rule_variables:
        rule["VariableDefinition"] = [
            {"VariableId": k, "Expression": v} for k, v in rule_variables.items()]
    body = {"PolicyId": "urn:example:p", "Version": "1.0",
            "CombiningAlgId": "urn:example:alg", "CombinerInput": [{"Rule": rule}], **extra}
    if variables:
        body["VariableDefinition"] = [
            {"VariableId": k, "Expression": v} for k, v in variables.items()]
    if parameters:
        body["Parameter"] = parameters
    return {"Policy": body}


def findings(doc, sets=None, extra_docs=None):
    out = []
    context = {"extra_docs": extra_docs or []}
    if sets is not None:
        context["shortids"] = sets
    check_expressions(doc, out, context)
    return [(i.rule_id.split(":", 1)[1], i.path) for i in out]


def rules(doc, **kw):
    return [r for r, _ in findings(doc, **kw)]


# -- bag where a single value is required ------------------------------------------------

@pytest.mark.parametrize("name", [
    "string-equal", "string-starts-with", "string-regexp-match", "anyURI-contains",
    "dateTime-add-dayTimeDuration", "string-concatenate", "time-in-range",
])
def test_bag_into_single_value_position(name):
    from acal_rules.functions import SIGNATURES
    args = [value()] * SIGNATURES[FN + name].min_args
    args[0] = DESIGNATOR
    bag_findings = [f for f in findings(policy(apply(name, *args)))
                    if f[0] == "no-bag-in-single-value-function"]
    assert bag_findings == [
        ("no-bag-in-single-value-function", "Policy.CombinerInput[0].Rule.Condition.Apply.Argument[0]")]


def test_first_argument_of_is_in_must_be_single():
    assert rules(policy(apply("string-is-in", DESIGNATOR, DESIGNATOR))) == [
        "no-bag-in-single-value-function"]


def test_bag_returned_by_a_function_is_a_bag():
    inner = apply("string-bag", value("a"), value("b"))
    assert rules(policy(apply("string-equal", inner, value()))) == [
        "no-bag-in-single-value-function"]


def test_select_and_map_are_bags_forany_is_single():
    q = {"VariableId": "v", "Domain": DESIGNATOR, "Iterant": value(True)}
    assert rules(policy(apply("string-equal", {"Select": q}, value()))) == [
        "no-bag-in-single-value-function"]
    assert rules(policy(apply("boolean-equal", {"ForAny": q}, value(True)))) == []


def test_condition_that_is_a_bag():
    assert findings(policy(DESIGNATOR)) == [
        ("no-bag-in-single-value-function", "Policy.CombinerInput[0].Rule.Condition")]


def test_policy_target_that_is_a_bag():
    assert findings(policy(Target=DESIGNATOR)) == [("no-bag-in-single-value-function", "Policy.Target")]


# -- single value where a bag is required ------------------------------------------------

@pytest.mark.parametrize("name,args", [
    ("string-one-and-only", [value()]),
    ("string-bag-size", [value()]),
    ("is-empty", [value()]),
    ("string-subset", [DESIGNATOR, value()]),
    ("integer-sum", [value(1)]),
])
def test_single_value_into_bag_position(name, args):
    assert "bag-argument-is-bag" in rules(policy(apply(name, *args)))


def test_second_argument_of_is_in_must_be_a_bag():
    assert findings(policy(apply("string-is-in", value(), value()))) == [
        ("bag-argument-is-bag", "Policy.CombinerInput[0].Rule.Condition.Apply.Argument[1]")]


# -- arity -------------------------------------------------------------------------------

@pytest.mark.parametrize("name,count,ok", [
    ("string-equal", 1, False), ("string-equal", 3, False), ("string-equal", 2, True),
    ("integer-add", 5, True), ("integer-add", 1, False), ("and", 0, True),
    ("integer-maximum", 2, True), ("integer-maximum", 3, False),
])
def test_arity(name, count, ok):
    from acal_rules.functions import SIGNATURES
    sig = SIGNATURES[FN + name]
    args = [DESIGNATOR if sig.kind_at(i) == "bag" else value(1) for i in range(count)]
    assert ("function-arity" in rules(policy(apply(name, *args)))) is not ok


# -- higher-order functions --------------------------------------------------------------

def test_bridged_forms_are_silent():
    assert rules(policy(apply("any-of", function("string-equal"), value(), DESIGNATOR))) == []
    assert rules(policy(apply("any-of-any", function("string-equal"), DESIGNATOR, DESIGNATOR))) == []
    assert rules(policy(apply("all-of-any", function("integer-less-than"), DESIGNATOR, DESIGNATOR))) == []
    assert rules(policy(apply("string-equal", apply("string-one-and-only", DESIGNATOR), value()))) == []


def test_any_of_needs_exactly_one_bag():
    assert rules(policy(apply("any-of", function("string-equal"), DESIGNATOR, DESIGNATOR))) == [
        "higher-order-function-one-bag"]
    assert rules(policy(apply("any-of", function("string-equal"), value(), value()))) == [
        "higher-order-function-one-bag"]


def test_function_object_out_of_place():
    assert rules(policy(apply("string-equal", function("string-equal"), value()))) == [
        "function-argument-kind"]
    assert rules(policy(apply("any-of", value(), value(), DESIGNATOR))) == [
        "function-argument-kind"]
    assert rules(policy(function("string-equal"))) == ["function-argument-kind"]


def test_function_a_higher_order_function_cannot_apply():
    # string-equal takes two values; any-of with three further arguments calls it with three
    assert rules(policy(apply("any-of", function("string-equal"), value(), value(), DESIGNATOR))) == [
        "function-argument-kind"]
    # string-is-in takes a bag argument
    assert rules(policy(apply("any-of", function("string-is-in"), value(), DESIGNATOR))) == [
        "function-argument-kind"]
    # map needs a single value back; string-bag returns a bag
    assert rules(policy(apply("is-empty", apply("map", function("string-bag"), DESIGNATOR)))) == [
        "function-argument-kind"]


# -- quantified expressions --------------------------------------------------------------

def test_quantified_domain_and_iterant():
    good = {"ForAny": {"VariableId": "v", "Domain": DESIGNATOR,
                       "Iterant": apply("string-equal", var("v"), value())}}
    assert rules(policy(good)) == []
    single_domain = {"ForAll": {"VariableId": "v", "Domain": apply("string-one-and-only", DESIGNATOR),
                                "Iterant": value(True)}}
    assert findings(policy(single_domain)) == [
        ("bag-argument-is-bag", "Policy.CombinerInput[0].Rule.Condition.ForAll.Domain")]
    bag_iterant = {"ForAny": {"VariableId": "v", "Domain": DESIGNATOR, "Iterant": DESIGNATOR}}
    assert findings(policy(bag_iterant)) == [
        ("no-bag-in-single-value-function", "Policy.CombinerInput[0].Rule.Condition.ForAny.Iterant")]


def test_quantified_variable_is_single_only_inside_its_iterant():
    nested = {"ForAny": {"VariableId": "v", "Domain": DESIGNATOR,
                         "Iterant": apply("string-is-in", var("v"), DESIGNATOR)}}
    assert rules(policy(nested)) == []


# -- variables and parameters ------------------------------------------------------------

def test_variable_reference_takes_the_kind_of_its_definition():
    doc = policy(apply("string-equal", var("roles"), value()), variables={"roles": DESIGNATOR})
    assert rules(doc) == ["no-bag-in-single-value-function"]
    doc = policy(apply("string-equal", var("role"), value()),
                 rule_variables={"role": apply("string-one-and-only", DESIGNATOR)})
    assert rules(doc) == []


def test_variable_chains_and_cycles():
    doc = policy(apply("string-equal", var("a"), value()),
                 variables={"a": var("b"), "b": DESIGNATOR})
    assert rules(doc) == ["no-bag-in-single-value-function"]
    cyclic = policy(apply("string-equal", var("a"), value()),
                    variables={"a": var("b"), "b": var("a")})
    # the kind is unknowable (nothing about bags is concluded), and the cycle is reported
    assert findings(cyclic) == [
        ("variable-reference-acyclic", "Policy.VariableDefinition[0]"),
        ("variable-reference-acyclic", "Policy.VariableDefinition[1]"),
    ]


def test_self_reference_is_a_cycle_and_a_chain_is_not():
    assert rules(policy(value(True), variables={"a": apply("not", var("a"))})) == [
        "variable-reference-acyclic"]
    assert rules(policy(apply("not", var("a")),
                        variables={"a": var("b"), "b": value(True)})) == []


def test_rule_variable_cycle_through_a_policy_variable():
    doc = policy(apply("not", var("r")), variables={"p": var("r")},
                 rule_variables={"r": var("p")})
    # The policy's p cannot see the rule's r: a policy variable is resolved in the policy's
    # scope, so p's reference is unresolved there, and there is no cycle.
    assert "variable-reference-resolves" in rules(doc)


def test_variable_reference_must_resolve():
    assert findings(policy(apply("not", var("nowhere")))) == [
        ("variable-reference-resolves",
         "Policy.CombinerInput[0].Rule.Condition.Apply.Argument[0].VariableReference")]


def test_quantified_variable_is_not_visible_in_its_own_domain():
    q = {"ForAny": {"VariableId": "v", "Domain": var("v"), "Iterant": value(True)}}
    assert "variable-reference-resolves" in rules(policy(q))


def test_shared_variable_references_to_non_parameters_are_left_to_the_catalog():
    doc = {"SharedVariableDefinition": {"Id": "urn:example:sv", "Version": "1.0",
                                        "Expression": var("elsewhere")}}
    assert rules(doc) == []


def _policy_with_reference(policy_id, target):
    return {"PolicyId": policy_id, "Version": "1.0", "CombiningAlgId": "urn:example:alg",
            "CombinerInput": [{"PolicyReference": {"Id": target}}]}


def test_policy_reference_cycle_across_documents():
    a = {"Policy": _policy_with_reference("urn:example:a", "urn:example:b")}
    b = {"Policy": _policy_with_reference("urn:example:b", "urn:example:a")}
    assert findings(a, extra_docs=[b]) == [
        ("policy-reference-acyclic", "Policy.CombinerInput[0].PolicyReference")]
    assert rules(a) == []  # without b, nothing is known
    c = {"Policy": _policy_with_reference("urn:example:b", "urn:example:c")}
    assert rules(a, extra_docs=[c]) == []


def test_policy_reference_cycle_inside_a_bundle():
    doc = {"Bundle": {"Policy": [
        _policy_with_reference("urn:example:a", "urn:example:b"),
        _policy_with_reference("urn:example:b", "urn:example:a"),
    ], "PolicyReference": {"Id": "urn:example:a"}}}
    # both policies' references, and the bundle's entry point, which leads into the cycle
    assert sorted(rules(doc)) == ["policy-reference-acyclic"] * 3


def test_parameter_kind_comes_from_is_bag():
    params = [{"Name": "many", "IsBag": True}, {"Name": "one"}]
    assert rules(policy(apply("string-equal", var("many"), value()), parameters=params)) == [
        "no-bag-in-single-value-function"]
    assert rules(policy(apply("string-is-in", var("one"), var("many")), parameters=params)) == []


def test_parameter_default_must_agree_with_is_bag():
    params = [{"Name": "many", "IsBag": True, "Expression": value()},
              {"Name": "one", "Expression": DESIGNATOR}]
    assert rules(policy(parameters=params)) == ["parameter-bag-agreement"] * 2


def _bundle_with_shared(argument):
    return {"Bundle": {
        "SharedVariableDefinition": [{
            "Id": "urn:example:sv", "Version": "1.0",
            "Parameter": [{"Name": "role"}],
            "Expression": apply("string-is-in", var("role"), DESIGNATOR),
        }],
        "Policy": [policy({"SharedVariableReference": {
            "Id": "urn:example:sv", "Argument": [argument]}})["Policy"]],
    }}


def test_shared_variable_arguments_agree_with_is_bag():
    assert rules(_bundle_with_shared(value("admin"))) == []
    assert rules(_bundle_with_shared(DESIGNATOR)) == ["parameter-bag-agreement"]
    named = {"NamedArgument": {"Name": "role", "Expression": DESIGNATOR}}
    assert rules(_bundle_with_shared(named)) == ["parameter-bag-agreement"]


def test_shared_variable_reference_has_the_kind_of_its_definition():
    doc = _bundle_with_shared(value("admin"))
    doc["Bundle"]["Policy"][0]["CombinerInput"][0]["Rule"]["Condition"] = apply(
        "boolean-equal", {"SharedVariableReference": {"Id": "urn:example:sv",
                                                      "Argument": [value("a")]}}, value(True))
    assert rules(doc) == []


def test_shared_variable_found_in_an_included_document():
    definition = {"SharedVariableDefinition": {
        "Id": "urn:example:roles", "Version": "1.0", "Expression": DESIGNATOR}}
    doc = policy(apply("string-equal", {"SharedVariableReference": {"Id": "urn:example:roles"}},
                       value()))
    assert rules(doc) == []
    assert rules(doc, extra_docs=[definition]) == ["no-bag-in-single-value-function"]


# -- what is left alone ------------------------------------------------------------------

def test_custom_functions_are_not_second_guessed():
    doc = policy({"Apply": {"FunctionId": "urn:example:fn", "Argument": [DESIGNATOR]}})
    assert rules(doc) == []


def test_values_and_content_are_data_not_expressions():
    # The mapping inside Value is never read as an Apply: no arity or bag rule looks into it.
    # As a value it is a structured object with no DataType at a Boolean position, which no
    # structured value can denote (JACAL 5.2.2.2, YACAL 5.4.5), and only that is reported.
    structured = {"Value": {"Apply": {"FunctionId": FN + "string-equal", "Argument": [DESIGNATOR]}}}
    assert rules(policy(apply("boolean-equal", structured, value(True)))) == [
        "value-representation-matches-datatype"]


def test_short_names_resolve_through_the_sets_and_only_through_them():
    sets = ShortIdSets()
    sets.add_document({"ShortIdSet": {"Id": "urn:example:set", "ShortId": [
        {"Name": "string-equal", "Value": FN + "string-equal"}]}})
    doc = policy({"Apply": {"FunctionId": "{string-equal}", "Argument": [DESIGNATOR, value()]}},
                 ShortIdSetReference=["urn:example:set"])
    assert rules(doc, sets=sets) == ["no-bag-in-single-value-function"]
    # without the set the name means nothing here: short-identifier-resolves reports it
    assert rules(doc) == []


# -- data types --------------------------------------------------------------------------

DT = "urn:oasis:names:tc:acal:1.0:data-type:"


def typed(v, t):
    return {"Value": {"DataType": DT + t, "Value": v}}


def typed_designator(t):
    return {"AttributeDesignator": {**DESIGNATOR["AttributeDesignator"], "DataType": DT + t}}


def test_condition_that_is_not_boolean():
    """XACML 3.0 conformance IIC012's shape: an integer-subtract as the whole Condition."""
    doc = policy(apply("integer-subtract", typed("5", "integer"), typed("3", "integer")))
    assert findings(doc) == [("boolean-expression-datatype", "Policy.CombinerInput[0].Rule.Condition")]


def test_value_of_the_wrong_type_into_a_function():
    """IIC014's shape: a string-typed value passed to integer-add."""
    doc = policy(apply("integer-equal", typed("1", "integer"),
                       apply("integer-add", typed("2", "integer"), typed("5", "string"))))
    assert findings(doc) == [("function-argument-datatype",
                              "Policy.CombinerInput[0].Rule.Condition.Apply.Argument[1].Apply.Argument[1]")]


def test_untyped_values_and_designators_take_the_expected_type():
    doc = policy(apply("integer-is-in", value(5), DESIGNATOR))
    assert rules(doc) == []


def test_designator_of_the_wrong_type():
    doc = policy(apply("integer-is-in", typed("5", "integer"), typed_designator("string")))
    assert rules(doc) == ["function-argument-datatype"]


def test_function_results_carry_their_return_type():
    # string-from-integer returns a string, not an integer
    inner = apply("string-from-integer", typed("5", "integer"))
    assert rules(policy(apply("integer-equal", inner, typed("5", "integer")))) == [
        "function-argument-datatype"]
    # integer-average returns a double
    avg = apply("integer-average", typed_designator("integer"))
    assert rules(policy(apply("double-equal", avg, typed("1.5", "double")))) == []


def test_variable_and_parameter_types():
    doc = policy(apply("integer-equal", var("x"), typed("1", "integer")),
                 variables={"x": typed("a", "string")})
    assert rules(doc) == ["function-argument-datatype"]
    # a parameter without a DataType is a string
    doc = policy(apply("integer-equal", var("p"), typed("1", "integer")),
                 parameters=[{"Name": "p"}])
    assert rules(doc) == ["function-argument-datatype"]
    doc = policy(apply("integer-equal", var("p"), typed("1", "integer")),
                 parameters=[{"Name": "p", "DataType": DT + "integer"}])
    assert rules(doc) == []


def test_quantified_variable_takes_the_domain_type():
    q = {"ForAny": {"VariableId": "v", "Domain": typed_designator("string"),
                    "Iterant": apply("integer-greater-than", var("v"), typed("1", "integer"))}}
    assert rules(policy(q)) == ["function-argument-datatype"]


def test_quantified_iterant_must_be_boolean():
    q = {"ForAll": {"VariableId": "v", "Domain": typed_designator("integer"),
                    "Iterant": apply("integer-add", var("v"), typed("1", "integer"))}}
    assert rules(policy(q)) == ["boolean-expression-datatype"]


def test_higher_order_values_follow_the_applied_function():
    ok = apply("any-of", function("integer-greater-than"), typed("5", "integer"),
               typed_designator("integer"))
    assert rules(policy(ok)) == []
    wrong = apply("any-of", function("integer-greater-than"), typed("5", "integer"),
                  typed_designator("string"))
    assert rules(policy(wrong)) == ["function-argument-datatype"]
    not_boolean = apply("any-of", function("integer-add"), typed("5", "integer"),
                        typed_designator("integer"))
    assert rules(policy(not_boolean)) == ["function-argument-datatype"]


def test_map_returns_the_applied_function_type():
    mapped = apply("map", function("string-from-integer"), typed_designator("integer"))
    assert rules(policy(apply("string-is-in", typed("1", "string"), mapped))) == []
    assert rules(policy(apply("integer-is-in", typed("1", "integer"), mapped))) == [
        "function-argument-datatype"]


def test_parameter_argument_expression_types():
    def bundle(argument):
        return {"Bundle": {
            "SharedVariableDefinition": [{
                "Id": "urn:example:sv", "Version": "1.0",
                "Parameter": [{"Name": "n", "DataType": DT + "integer"}],
                "Expression": apply("integer-greater-than", var("n"), typed("1", "integer")),
            }],
            "Policy": [policy({"SharedVariableReference": {
                "Id": "urn:example:sv", "Argument": [argument]}})["Policy"]],
        }}
    assert rules(bundle(apply("integer-one-and-only", typed_designator("integer")))) == []
    assert rules(bundle(apply("string-one-and-only", typed_designator("string")))) == [
        "parameter-datatype-agreement"]
    # a Value argument's DataType is the catalog's rule, not reported here
    assert rules(bundle(typed("a", "string"))) == []


def test_short_identifier_data_types_resolve():
    sets = ShortIdSets()
    sets.add_document({"ShortIdSet": {"Id": "urn:example:set", "ShortId": [
        {"Name": "integer-add", "Value": FN + "integer-add"},
        {"Name": "integer-equal", "Value": FN + "integer-equal"},
        {"Name": "string", "Value": DT + "string"},
        {"Name": "integer", "Value": DT + "integer"}]}})
    doc = policy({"Apply": {"FunctionId": "{integer-equal}", "Argument": [
        {"Value": {"DataType": "{integer}", "Value": "1"}},
        {"Value": {"DataType": "{string}", "Value": "1"}}]}},
        ShortIdSetReference=["urn:example:set"])
    assert rules(doc, sets=sets) == ["function-argument-datatype"]


# -- bare values take the type of their context -------------------------------------------

def test_bare_string_cannot_be_an_integer_argument():
    """IIC014 as converted: XACML's string "5" stays a string, which integer-add refuses."""
    doc = policy(apply("integer-equal", typed("1", "integer"),
                       apply("integer-add", apply("integer-one-and-only", typed_designator("integer")),
                             value("5"))))
    assert findings(doc) == [("value-representation-matches-datatype",
                              "Policy.CombinerInput[0].Rule.Condition.Apply.Argument[1].Apply.Argument[1]")]


@pytest.mark.parametrize("bare, fn, rule", [
    (5, "integer-is-in", None), (5.5, "double-equal", None), ("5", "string-equal", None),
    ("2026-01-01", "date-equal", None), (True, "boolean-equal", None),
    # A string where the type has a native form is a fault of the representation.
    ("true", "boolean-equal", "value-representation-matches-datatype"),
    # A native literal keeps its fixed data type (Core 7.15 rule 2(b), 7.16): a static type error.
    (5, "string-equal", "function-argument-datatype"),
    (True, "integer-equal", "function-argument-datatype"),
])
def test_bare_value_forms(bare, fn, rule):
    from acal_rules.functions import SIGNATURES
    sig = SIGNATURES[FN + fn]
    other = DESIGNATOR if sig.kind_at(1) == "bag" else {"Value": bare}
    found = set(rules(policy(apply(fn, {"Value": bare}, other))))
    assert found == ({rule} if rule else set())


def test_bare_value_into_a_higher_order_function_takes_the_applied_type():
    doc = policy(apply("any-of", function("integer-greater-than"), value("5"),
                       typed_designator("integer")))
    assert rules(doc) == ["value-representation-matches-datatype"]


def test_policy_reference_into_a_cycle_among_referenced_policies():
    """The cycle need not pass back through the referencing policy (AuthzForce's
    PolicyReference.Circular): root -> b, and b <-> c."""
    root = {"Policy": _policy_with_reference("urn:example:root", "urn:example:b")}
    b = {"Policy": _policy_with_reference("urn:example:b", "urn:example:c")}
    c = {"Policy": _policy_with_reference("urn:example:c", "urn:example:b")}
    found = check_findings_messages(root, extra_docs=[b, c])
    assert [r for r, _ in found] == ["policy-reference-acyclic"]
    assert "urn:example:b -> urn:example:c -> urn:example:b" in found[0][1]


def check_findings_messages(doc, extra_docs):
    out = []
    check_expressions(doc, out, {"extra_docs": extra_docs})
    return [(i.rule_id.split(":", 1)[1], i.message) for i in out]


# -- red-team regressions -------------------------------------------------------------------

def rule_ids(doc, **kw):
    out = []
    check_expressions(doc, out, {"extra_docs": kw.get("extra_docs") or []})
    return [i.rule_id for i in out]


def _versioned(pid, version, *targets):
    return {"Policy": {"PolicyId": pid, "Version": version, "CombiningAlgId": "urn:example:alg",
                       "CombinerInput": [{"PolicyReference": dict(t)} for t in targets]}}


def test_reference_to_another_version_of_itself_is_not_a_cycle():
    p = _versioned("urn:example:p", "1", {"Id": "urn:example:p", "Version": "2"})
    p2 = _versioned("urn:example:p", "2")
    assert rule_ids(p, extra_docs=[p2]) == []
    p["Policy"]["CombinerInput"][0]["PolicyReference"]["Version"] = "1"
    assert rule_ids(p, extra_docs=[p2]) == ["acal:policy-reference-acyclic"]


def test_reference_to_a_version_not_here_is_incomplete_not_a_pass():
    """No definition here has an acceptable version: the policy may be retrieved from the
    reference's URL (§8.13), so whether it closes a cycle is not known."""
    a = _versioned("urn:example:a", "1", {"Id": "urn:example:b", "Version": "2.0"})
    b = _versioned("urn:example:b", "1.0", {"Id": "urn:example:a"})
    assert rule_ids(a, extra_docs=[b]) == ["acal-skip:policy-reference-acyclic"]


def test_unversioned_reference_follows_the_most_recent_version():
    """§7.10: where several versions are acceptable the most recent SHOULD be used."""
    root = _versioned("urn:example:root", "1", {"Id": "urn:example:b"})
    b1 = _versioned("urn:example:b", "1", {"Id": "urn:example:root"})
    b2 = _versioned("urn:example:b", "1.10")
    assert rule_ids(root, extra_docs=[b1, b2]) == []
    b2["Policy"]["CombinerInput"] = [{"PolicyReference": {"Id": "urn:example:root"}}]
    b1["Policy"]["CombinerInput"] = []
    assert rule_ids(root, extra_docs=[b1, b2]) == ["acal:policy-reference-acyclic"]


def test_version_pattern_selects_the_definition_followed():
    root = _versioned("urn:example:root", "1", {"Id": "urn:example:b", "Version": "1.*"})
    b1 = _versioned("urn:example:b", "1.4", {"Id": "urn:example:root"})
    b2 = _versioned("urn:example:b", "2.0")
    assert rule_ids(root, extra_docs=[b1, b2]) == ["acal:policy-reference-acyclic"]
    root["Policy"]["CombinerInput"][0]["PolicyReference"]["Version"] = "2.+"
    assert rule_ids(root, extra_docs=[b1, b2]) == []


def test_equal_versions_defined_twice_are_incomplete():
    root = _versioned("urn:example:root", "1", {"Id": "urn:example:b"})
    b1 = _versioned("urn:example:b", "1", {"Id": "urn:example:root"})
    b2 = _versioned("urn:example:b", "1.0")
    assert rule_ids(root, extra_docs=[b1, b2]) == ["acal-skip:policy-reference-acyclic"]


@pytest.mark.parametrize("match,version,ok", [
    ("1.2.3", "1.2.3", True), ("1.*.3", "1.2.3", True), ("1.2.*", "1.2.3", True),
    ("1.+", "1.2.3", True), ("1", "1", True), ("1", "1.0", True), ("1", "1.0.0.0", True),
    ("1", "1.1", False), ("1.2.+", "1", False), ("*", "7", True), ("*", "7.1", False),
    ("1.+", "2", False), ("1.0.+", "1", True),
])
def test_version_matches_the_spec_examples(match, version, ok):
    from acal_rules.expressions import version_matches
    assert version_matches(match, version) is ok


def test_reference_arguments_unchecked_where_the_definition_is_ambiguous():
    def ref_policy(version):
        return {"Policy": {"PolicyId": "urn:example:callee", "Version": version,
                           "CombiningAlgId": "urn:example:alg",
                           "Parameter": [{"Name": "x", "DataType": "urn:example:t", "IsBag": True}]}}
    caller = _versioned("urn:example:caller", "1")
    caller["Policy"]["CombinerInput"] = [{"PolicyReference": {
        "Id": "urn:example:callee", "Argument": [{"Value": {"DataType": "urn:example:t", "Value": "v"}}]}}]
    assert "acal:parameter-bag-agreement" in rule_ids(caller, extra_docs=[ref_policy("1")])
    assert sorted(rule_ids(caller, extra_docs=[ref_policy("1"), ref_policy("1.0")])) == [
        "acal-skip:parameter-bag-agreement", "acal-skip:policy-reference-acyclic"]


def test_structured_values_are_not_searched_for_references():
    """A Value or Content may hold any keys; a PolicyReference inside one is data."""
    data = {"Value": {"DataType": "urn:example:t", "PolicyReference": {"Id": "urn:example:a"}}}
    doc = policy(apply("boolean-equal", data, value(True)))
    doc["Policy"]["PolicyId"] = "urn:example:a"
    assert "policy-reference-acyclic" not in rules(doc)


def test_parameter_types_resolve_in_the_callee_scope():
    """Caller and callee bind the same short name to different types: the parameter's DataType
    is the callee's."""
    sets = ShortIdSets()
    sets.add_document({"ShortIdSet": {"Id": "urn:example:caller", "ShortId": [
        {"Name": "t", "Value": DT + "string"},
        {"Name": "string-one-and-only", "Value": FN + "string-one-and-only"}]}})
    sets.add_document({"ShortIdSet": {"Id": "urn:example:callee", "ShortId": [
        {"Name": "t", "Value": DT + "integer"}]}})
    doc = {"Bundle": {
        "SharedVariableDefinition": [{
            "Id": "urn:example:sv", "Version": "1.0", "ShortIdSetReference": ["urn:example:callee"],
            "Parameter": [{"Name": "n", "DataType": "{t}"}],
            "Expression": value(True)}],
        "Policy": [{**policy({"SharedVariableReference": {"Id": "urn:example:sv", "Argument": [
            {"Apply": {"FunctionId": "{string-one-and-only}",
                       "Argument": [typed_designator("string")]}}]}})["Policy"],
            "ShortIdSetReference": ["urn:example:caller"]}],
    }}
    # a string passed where the callee's {t} is integer
    assert rules(doc, sets=sets) == ["parameter-datatype-agreement"]


def test_bare_value_reached_through_a_variable_is_checked():
    doc = policy(apply("integer-equal", var("x"), typed("1", "integer")),
                 variables={"x": {"Value": False}})
    assert rules(doc) == ["function-argument-datatype"]
    doc = policy(apply("integer-equal", var("y"), typed("1", "integer")),
                 variables={"y": var("x"), "x": {"Value": 5}})
    assert rules(doc) == []


def _shared(version, expression, sid="urn:example:sv"):
    return {"SharedVariableDefinition": {"Id": sid, "Version": version, "Expression": expression}}


def test_shared_variable_reference_takes_the_selected_versions_kind():
    """Not the union of every version: a reference selects one definition (§7.26, §7.10)."""
    use = policy(apply("string-equal", {"SharedVariableReference": {"Id": "urn:example:sv",
                                                                    "Version": "1"}}, value()))
    bag_v1, single_v2 = _shared("1", DESIGNATOR), _shared("2", value("x"))
    assert rules(use, extra_docs=[bag_v1, single_v2]) == ["no-bag-in-single-value-function"]
    use["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][0][
        "SharedVariableReference"]["Version"] = "2"
    assert rules(use, extra_docs=[bag_v1, single_v2]) == []


def test_bare_value_through_a_shared_variable_takes_its_use_type():
    use = policy(apply("integer-equal", {"SharedVariableReference": {"Id": "urn:example:sv"}},
                       {"Value": 1}))
    assert rules(use, extra_docs=[_shared("1", {"Value": False})]) == [
        "function-argument-datatype"]
    assert rules(use, extra_docs=[_shared("1", {"Value": 1})]) == []


def test_unresolvable_shared_reference_without_arguments_is_incomplete():
    use = policy(apply("string-equal", {"SharedVariableReference": {"Id": "urn:example:sv"}},
                       value()))
    assert rule_ids(use, extra_docs=[_shared("1", DESIGNATOR), _shared("1.0", DESIGNATOR)]) == [
        "acal-skip:parameter-bag-agreement"]


# -- a native literal keeps its fixed data type: a static type error, not a representation one --

@pytest.mark.parametrize("condition, path", [
    # A JSON integer as the second argument of a string comparison.
    (apply("string-equal", value("a"), {"Value": 5}), "Apply.Argument[1]"),
    # A JSON boolean as the first argument of n-of (Integer).
    (apply("n-of", {"Value": True}, value(True)), "Apply.Argument[0]"),
    # A float as an argument of integer-greater-than.
    (apply("integer-greater-than", {"Value": 1.5}, {"Value": 1}), "Apply.Argument[0]"),
    # Integers as the second and third arguments of ternary-if (Boolean).
    (apply("ternary-if", value(True), {"Value": 1}, value(False)), "Apply.Argument[1]"),
    # A JSON integer as a member of a string-bag, inside a nested Apply.
    (apply("string-is-in", value("a"), apply("string-bag", value("a"), {"Value": 7})),
     "Apply.Argument[1].Apply.Argument[1]"),
    # Through a higher-order function: the applied function's parameter type.
    (apply("any-of", function("string-equal"), {"Value": 5}, apply("string-bag", value("a"))),
     "Apply.Argument[1]"),
])
def test_a_native_literal_of_another_fixed_type_is_a_function_argument_type_error(condition, path):
    assert findings(policy(condition)) == [
        ("function-argument-datatype", f"Policy.CombinerInput[0].Rule.Condition.{path}")]


def test_both_integers_of_ternary_if_are_reported():
    doc = policy(apply("ternary-if", value(True), {"Value": 1}, {"Value": 0}))
    assert rules(doc) == ["function-argument-datatype"] * 2


def test_a_native_literal_for_a_parameter_of_another_type_is_a_parameter_type_error():
    assert rules(_bundle_with_shared({"Value": 5})) == ["parameter-datatype-agreement"]


def test_a_native_literal_iterant_of_another_type_is_a_boolean_expression_type_error():
    q = {"ForAny": {"VariableId": "v", "Domain": DESIGNATOR, "Iterant": {"Value": 5}}}
    assert "boolean-expression-datatype" in rules(policy(apply("boolean-equal", {"ForAny": q}, value(True))))
    assert "value-representation-matches-datatype" not in rules(
        policy(apply("boolean-equal", {"ForAny": q}, value(True))))


@pytest.mark.parametrize("bare, fn", [
    ("5", "integer-equal"), ("1.5", "double-equal"), ("true", "boolean-equal")])
def test_a_string_where_the_type_has_a_native_form_stays_a_representation_error(bare, fn):
    assert rules(policy(apply(fn, {"Value": bare}, {"Value": bare}))) == [
        "value-representation-matches-datatype"] * 2


def test_an_integer_for_a_double_is_a_double():
    # JACAL 5.2.2.1 item 2: an integer whose inherited type is Double is a Double.
    assert rules(policy(apply("double-equal", {"Value": 5}, {"Value": 5.5}))) == []
