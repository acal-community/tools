"""Annex C.3.12 higher-order bag functions, and the Section 7.16 rule that the arguments after the
function take their data types from that function's parameters.

The examples of C.3.12 are run verbatim, in their JSON form and with the core short identifier
set they assume, through the command; the all-of example also in its XML form."""
from __future__ import annotations

import pytest

from acal_pdp.errors import Indeterminate
from acal_pdp.functions import IMPLEMENTATIONS
from acal_pdp.values import Bag
from helpers import PROCESSING, SYNTAX, apply, ev, fn, policy, rule, val
from test_cli import decision_of, run, write

CORE_SET = "urn:oasis:names:tc:acal:1.0:core:identifiers"


def function(name: str) -> dict:
    return {"Function": {"Id": fn(name)}}


def result(expr: dict):
    out = ev(expr)
    return [v.v for v in out.items] if isinstance(out, Bag) else out.v


def status_of(expr: dict) -> str:
    with pytest.raises(Indeterminate) as exc:
        ev(expr)
    return exc.value.status.code


def bag(type_name: str, *values) -> dict:
    return apply(f"{type_name}-bag", *[val(v) for v in values])


# --- The examples of C.3.12, verbatim, through the command ------------------------------------

def _bag_json(function_id: str, *values) -> dict:
    return {"Apply": {"FunctionId": function_id, "Argument": [{"Value": v} for v in values]}}


EXAMPLES = {
    "any-of": {"Apply": {"FunctionId": "any-of", "Argument": [
        {"Function": {"Id": "string-equal"}}, {"Value": "Paul"},
        _bag_json("string-bag", "John", "Paul", "George", "Ringo")]}},
    "all-of": {"Apply": {"FunctionId": "all-of", "Argument": [
        {"Function": {"Id": "integer-greater-than"}}, {"Value": 10},
        _bag_json("integer-bag", 9, 3, 4, 2)]}},
    "any-of-any": {"Apply": {"FunctionId": "any-of-any", "Argument": [
        {"Function": {"Id": "string-equal"}}, _bag_json("string-bag", "Ringo", "Mary"),
        _bag_json("string-bag", "John", "Paul", "George", "Ringo")]}},
    "all-of-any": {"Apply": {"FunctionId": "all-of-any", "Argument": [
        {"Function": {"Id": "integer-greater-than"}}, _bag_json("integer-bag", 10, 20),
        _bag_json("integer-bag", 1, 3, 5, 19)]}},
    "any-of-all": {"Apply": {"FunctionId": "any-of-all", "Argument": [
        {"Function": {"Id": "integer-greater-than"}}, _bag_json("integer-bag", 3, 5),
        _bag_json("integer-bag", 1, 2, 3, 4)]}},
    "all-of-all": {"Apply": {"FunctionId": "all-of-all", "Argument": [
        {"Function": {"Id": "integer-greater-than"}}, _bag_json("integer-bag", 6, 5),
        _bag_json("integer-bag", 1, 2, 3, 4)]}},
}


def _example_policy(condition: dict) -> dict:
    return {"PolicyId": "urn:example:p", "Version": "1", "ShortIdSetReference": [CORE_SET],
            "CombiningAlgId": "deny-overrides",
            "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit", "Condition": condition}}]}


_REQUEST = {"Request": {"ShortIdSetReference": [CORE_SET], "RequestEntity": [
    {"Category": "access-subject", "RequestAttribute": [
        {"AttributeId": "urn:example:unused", "Value": ["x"]}]}]}}


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_the_texts_example_evaluates_to_true(spec_dir, tmp_path, name):
    pol = write(tmp_path, "pol.json", {"Policy": _example_policy(EXAMPLES[name])})
    req = write(tmp_path, "req.json", _REQUEST)
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 0, out
    assert decision_of(out) == "Permit"


def test_the_map_example_gives_hello_and_world():
    expr = apply("map", function("string-normalize-to-lower-case"),
                 bag("string", "Hello", "World!"))
    assert result(expr) == ["hello", "world!"]


_ALL_OF_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema" PolicyId="urn:example:p" Version="1"
        CombiningAlgId="deny-overrides">
  <ShortIdSetReference>urn:oasis:names:tc:acal:1.0:core:identifiers</ShortIdSetReference>
  <Rule Id="r" Effect="Permit">
    <Condition>
      <Apply FunctionId="all-of">
        <Function Id="integer-greater-than"/>
        <Value>10</Value>
        <Apply FunctionId="integer-bag">
          <Value>9</Value>
          <Value>3</Value>
          <Value>4</Value>
          <Value>2</Value>
        </Apply>
      </Apply>
    </Condition>
  </Rule>
</Policy>
"""


def test_the_all_of_example_in_xml_types_its_untyped_value_from_the_function(spec_dir, tmp_path):
    # Section 7.16: "a Value argument without a DataType identifier has the data type integer".
    pol = tmp_path / "pol.xml"
    pol.write_text(_ALL_OF_XML, encoding="utf-8")
    req = write(tmp_path, "req.json", _REQUEST)
    code, out = run(spec_dir, str(req), str(pol))
    assert out["evaluator"]["inputs"]["policy"]["validation"]["state"] == "valid", out["evaluator"]
    assert code == 0, out
    assert decision_of(out) == "Permit"


# --- Section 7.16: the expected data type comes from the applied function -----------------------

def test_an_untyped_string_literal_takes_the_applied_functions_parameter_type():
    # "2026-12-21" is a date here, not a string: date-equal's parameter type.
    expr = apply("any-of", function("date-equal"), val("2026-12-21"),
                 apply("date-bag", val("2026-12-20"), val("2026-12-21")))
    assert result(expr) is True


def test_a_value_of_another_type_is_a_static_type_error():
    expr = apply("any-of", function("integer-equal"), val("x", "string"), bag("integer", 1))
    assert status_of(expr) == PROCESSING


# --- Empty bags, and the combination of the applications ---------------------------------------

@pytest.mark.parametrize("name,first,second,expected", [
    ("any-of", None, (), False),          # or of nothing
    ("all-of", None, (), True),           # and of nothing
    ("any-of-any", (), (1,), False),
    ("all-of-any", (), (1,), True),       # no value of the first bag to fail
    ("all-of-any", (5,), (), False),      # any-of over an empty second bag is false
    ("any-of-all", (5,), (), True),       # no value of the second bag to fail
    ("any-of-all", (), (1,), False),
    ("all-of-all", (), (1,), True),
    ("all-of-all", (5,), (), True),
    ("all-of-all", (5, 6), (1, 5), False),
])
def test_empty_bags(name, first, second, expected):
    if first is None:
        expr = apply(name, function("integer-greater-than"), val(3), bag("integer", *second))
    else:
        expr = apply(name, function("integer-greater-than"), bag("integer", *first),
                     bag("integer", *second))
    assert result(expr) is expected


def test_the_bag_may_be_in_any_position_and_supplies_each_value_there():
    # Each value of the bag argument is supplied at the position of the bag argument.
    expr = apply("all-of", function("integer-greater-than"), bag("integer", 11, 12), val(10))
    assert result(expr) is True
    expr = apply("all-of", function("integer-greater-than"), bag("integer", 9, 12), val(10))
    assert result(expr) is False


def test_one_indeterminate_application_does_not_decide_a_settled_result():
    # string-regexp-match is Indeterminate for the invalid expression "(" ; the other value
    # settles or and and as C.3.5 does.
    patterns = bag("string", "(", "b")
    assert result(apply("any-of", function("string-regexp-match"), val("abc"), patterns)) is True
    assert result(apply("all-of", function("string-regexp-match"), val("abc"),
                        bag("string", "(", "z"))) is False
    assert status_of(apply("all-of", function("string-regexp-match"), val("abc"), patterns)) == PROCESSING


def test_any_of_any_takes_single_values_and_bags_alike():
    expr = apply("any-of-any", function("string-equal"), val("a"), bag("string", "b", "a"))
    assert result(expr) is True


def test_a_lazy_function_is_applied_too():
    expr = apply("any-of", function("and"), val(True), apply("boolean-bag", val(False), val(True)))
    assert result(expr) is True


def test_map_of_an_empty_bag_is_an_empty_bag_of_the_functions_type():
    out = ev(apply("map", function("integer-from-string"), apply("string-bag")))
    assert isinstance(out, Bag) and out.items == () and out.dt == "integer"


def test_map_is_indeterminate_when_an_application_is():
    assert status_of(apply("map", function("integer-from-string"), bag("string", "1", "x"))) == SYNTAX


def test_map_with_more_arguments():
    expr = apply("map", function("string-concatenate"), val("id:"), bag("string", "a", "b"))
    assert result(expr) == ["id:a", "id:b"]


# --- Static type errors (Section 8.17.2: processing-error) -------------------------------------

@pytest.mark.parametrize("expr", [
    # any-of, all-of and map take exactly one bag after the function
    apply("any-of", function("string-equal"), bag("string", "a"), bag("string", "b")),
    apply("all-of", function("string-equal"), val("a"), val("b")),
    apply("map", function("string-normalize-to-lower-case"), val("A")),
    # the applied function of a predicate must be Boolean
    apply("any-of", function("string-concatenate"), val("a"), bag("string", "b")),
    # the first argument must be a Function
    apply("any-of", val("x"), val("a"), bag("string", "b")),
    # the function must take that many single values
    apply("any-of", function("not"), val(True), apply("boolean-bag", val(True))),
    apply("any-of", function("string-is-in"), val("a"), bag("string", "a")),
    # the function cannot itself be higher-order
    apply("any-of", function("any-of"), val("a"), bag("string", "a")),
    # the two-bag functions take two bags
    apply("all-of-any", function("integer-equal"), val(1), bag("integer", 1)),
])
def test_static_type_errors_are_processing_errors(expr):
    assert status_of(expr) == PROCESSING


def test_an_applied_function_that_is_a_gap_is_reported(monkeypatch):
    from helpers import EMPTY_REQUEST, decide, result_of
    monkeypatch.delitem(IMPLEMENTATIONS, "string-equal")
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "any-of", function("string-equal"), val("a"), bag("string", "a"))))
    out = decide(EMPTY_REQUEST, p)
    assert result_of(out)["Decision"] == "Indeterminate"
    assert out.findings.gaps == [fn("string-equal")]
