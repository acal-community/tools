"""Bag versus single value, checked statically over whole documents."""
from __future__ import annotations

import pytest

from acal_rules.cardinality import check_cardinality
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
    check_cardinality(doc, out, context)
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
    assert findings(policy(apply(name, *args))) == [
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
    assert rules(cyclic) == []  # a cycle is another rule's finding, not a crash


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
    structured = {"Value": {"Apply": {"FunctionId": FN + "string-equal", "Argument": [DESIGNATOR]}}}
    assert rules(policy(apply("boolean-equal", structured, value(True)))) == []


def test_short_names_resolve_through_the_sets_and_only_through_them():
    sets = ShortIdSets()
    sets.add_document({"ShortIdSet": {"Id": "urn:example:set", "ShortId": [
        {"Name": "string-equal", "Value": FN + "string-equal"}]}})
    doc = policy({"Apply": {"FunctionId": "{string-equal}", "Argument": [DESIGNATOR, value()]}},
                 ShortIdSetReference=["urn:example:set"])
    assert rules(doc, sets=sets) == ["no-bag-in-single-value-function"]
    # without the set the name means nothing here: short-identifier-resolves reports it
    assert rules(doc) == []
