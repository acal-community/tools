"""Model rules that enforce sentences of the CSD-02 text the published schemas cannot express.

Each test names the sentence it rests on. The documents are the document model (JACAL shape).
"""
from __future__ import annotations

import pytest

from acal_rules import content_rules, forms, shortid_rules
from acal_rules.constraints import _check_value_representation
from acal_rules.ecma_regex import translate
from acal_rules.expressions import check_expressions
from acal_rules.lexical import lexical_problem
from acal_rules.shortids import ShortIdSets
from acal_rules.values import bare_value_contradiction

DT = "urn:oasis:names:tc:acal:1.0:data-type:"
FN = "urn:oasis:names:tc:acal:1.0:function:"
RESOURCE = "urn:oasis:names:tc:acal:1.0:attribute-category:resource"


def _run(check, doc, serialization="jacal", sets=None, **extra):
    out: list = []
    context = {"serialization": serialization, "shortids": sets or ShortIdSets(), **extra}
    check(doc, out, context)
    return [i.rule_id.split(":", 1)[1] for i in out if i.severity.value == "error"]


def _request(*values, data_type=None, content=None):
    attr = {"AttributeId": "urn:example:a", "Value": list(values)}
    if data_type:
        attr["DataType"] = data_type
    entity = {"Category": RESOURCE, "RequestAttribute": [attr]}
    if content is not None:
        entity["Content"] = content
    return {"Request": {"RequestEntity": [entity]}}


def _policy(rule_extra=None, **extra):
    rule = {"Id": "r", "Effect": "Permit", **(rule_extra or {})}
    return {"Policy": {"PolicyId": "urn:example:p", "Version": "1.0",
                       "CombiningAlgId": "urn:example:alg",
                       "CombinerInput": [{"Rule": rule}], **extra}}


# --- Annex C.2.6: lexical spaces, without XML Schema's whiteSpace facet ---------------------

@pytest.mark.parametrize("text, dt, bad", [
    ("42", "integer", False), (" 42", "integer", True), ("4.2", "integer", True),
    ("INF", "double", False), (".inf", "double", True), ("2026-02-30", "date", True),
    ("2024-02-29", "date", False), ("25:00:00", "time", True), ("P1Y", "dayTimeDuration", True),
    ("P1DT2H", "dayTimeDuration", False), ("TRUE", "boolean", True),
    # Annex C.2.1 to C.2.4: the types with their own syntax (names.py, shared with acal-pdp).
    ("cn=John Smith,o=Medico Corp,c=US", "x500Name", False), ("", "x500Name", False),
    ("OU=Sales+CN=J. Smith,DC=example", "x500Name", False), ("cn=a\\, b", "x500Name", False),
    ("1.3.6.1.4.1.1466.0=#04024869", "x500Name", False),
    ("  cn=Anne,OU=Sun Labs, o=Sun, c=US", "x500Name", True), ("cn=a, o=b", "x500Name", True),
    ("cn=x ", "x500Name", True), ("cn", "x500Name", True), ("cn=#0", "x500Name", True),
    ("Anne@example.com", "rfc822Name", False), ('"a b"@example.com', "rfc822Name", False),
    ("anne@[IPv6:2001:db8::1]", "rfc822Name", False), ("anne", "rfc822Name", True),
    ("an ne@example.com", "rfc822Name", True), ("anne@-x.com", "rfc822Name", True),
    ("10.0.0.1/255.0.0.0:80-90", "ipAddress", False), ("[::1]:", "ipAddress", False),
    ("01.0.0.1", "ipAddress", True), ("::1", "ipAddress", True),
    ("10.0.0.1:70000", "ipAddress", True), ("10.0.0.1/[::]", "ipAddress", True),
    ("*.example.com:443", "dnsName", False), ("example.com.", "dnsName", False),
    ("*", "dnsName", True), ("a.*.example.com", "dnsName", True), ("a_b.com", "dnsName", True),
])
def test_lexical_spaces(text, dt, bad):
    assert bool(lexical_problem(text, DT + dt)) is bad


# --- bare values against their data type (7.15, 7.29; JACAL 5.2.2.1; YACAL 5.4.4) -----------

def test_omitted_attribute_datatype_is_string_so_a_number_disagrees():
    # 7.29: an omitted DataType "is treated as being set to" string.
    catalog = load_catalog_for_tests()
    assert _run(_check_value_representation, _request(42), catalog=catalog) == [
        "value-representation-matches-datatype"]
    assert _run(_check_value_representation, _request("x"), catalog=catalog) == []


def test_yaml_float_never_represents_an_integer_but_json_zero_fraction_does():
    assert bare_value_contradiction(3.0, DT + "integer", "yacal")  # YACAL 5.4.4.5
    assert bare_value_contradiction(3.0, DT + "integer", "jacal") is None  # JACAL 5.2.2.1 item 2
    assert bare_value_contradiction(1.5, DT + "integer", "jacal")


def test_structured_value_under_a_lexical_type_and_a_string_xpath_expression():
    assert bare_value_contradiction({"XPath": "/a"}, DT + "string")
    assert bare_value_contradiction("md:record", DT + "xpathExpression")  # XPath Profile 5.3.5
    assert bare_value_contradiction("", DT + "entity")  # C.2.5: values are EntityType objects


# --- typed {DataType, Value} form (JACAL 5.2.2.1; YACAL 5.4.4) -----------------------------

def test_boolean_and_string_are_never_typed_objects():
    doc = _policy(
        VariableDefinition=[{"VariableId": "v", "Expression": {
            "Value": {"DataType": DT + "boolean", "Value": "true"}}}])
    assert _run(forms.check_typed_value_forms, doc, "yacal") == ["typed-value-form"]


def test_typed_value_string_must_be_in_the_lexical_space():
    doc = _request({"DataType": DT + "date", "Value": "2026-13-01"}, data_type=DT + "date")
    assert _run(forms.check_typed_value_forms, doc) == ["typed-value-form"]


def test_yacal_typed_double_must_be_finite_but_jacal_requires_it_for_infinity():
    doc = _request({"DataType": DT + "double", "Value": "INF"}, data_type=DT + "double")
    assert _run(forms.check_typed_value_forms, doc, "yacal") == ["typed-value-form"]
    assert _run(forms.check_typed_value_forms, doc, "jacal") == []


# --- 7.1.2.3.8 IdentifierType forms --------------------------------------------------------

@pytest.mark.parametrize("value, bad", [
    ("urn:example:a", False), ("string-equal", False), ("{acal}data-type:string", False),
    ("not a uri", True), ("1abc", True), ("  urn:example:a", True),
])
def test_identifier_forms(value, bad):
    doc = {"Request": {"RequestEntity": [{"Category": RESOURCE, "RequestAttribute": [
        {"AttributeId": value, "Value": ["x"]}]}]}}
    assert (_run(forms.check_identifier_forms, doc) == ["identifier-form"]) is bad


# --- 7.11, 7.26 reference arguments; 7.16 named arguments; 7.27 quantified variables ------

def _bundle(arguments, params=None):
    params = params or [{"Name": "role"}, {"Name": "level", "DataType": DT + "integer"}]
    target = {"PolicyId": "urn:example:q", "Version": "1.0", "CombiningAlgId": "urn:example:alg",
              "Parameter": params, "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit"}}]}
    entry = {"PolicyId": "urn:example:p", "Version": "1.0", "CombiningAlgId": "urn:example:alg",
             "CombinerInput": [{"PolicyReference": {"Id": "urn:example:q",
                                                    "Argument": arguments}}]}
    return {"Bundle": {"Policy": [target, entry]}}


def _expr_rules(doc):
    out: list = []
    check_expressions(doc, out, {"shortids": ShortIdSets(), "serialization": "jacal"})
    return [i.rule_id.split(":", 1)[1] for i in out if i.severity.value == "error"]


@pytest.mark.parametrize("arguments", [
    [{"Value": "doctor"}, {"NamedArgument": {"Name": "level", "Expression": {"Value": 3}}}],
    [{"Value": "doctor"}, {"Value": 3}, {"Value": 4}],
    [{"NamedArgument": {"Name": "role", "Expression": {"Value": "a"}}},
     {"NamedArgument": {"Name": "rank", "Expression": {"Value": 3}}}],
    [{"Value": "doctor"}],
])
def test_reference_arguments_must_match_the_parameters(arguments):
    assert "reference-argument-matching" in _expr_rules(_bundle(arguments))


def test_matching_reference_arguments_pass():
    assert "reference-argument-matching" not in _expr_rules(_bundle([{"Value": "doctor"}, {"Value": 3}]))


def test_named_arguments_to_a_standard_function_are_refused():
    doc = _policy({"Condition": {"Apply": {"FunctionId": FN + "string-equal", "Argument": [
        {"NamedArgument": {"Name": "x", "Expression": {"Value": "a"}}},
        {"NamedArgument": {"Name": "y", "Expression": {"Value": "b"}}}]}}})
    assert "function-named-arguments" in _expr_rules(doc)


def test_quantified_variable_may_not_reuse_an_enclosing_name():
    designator = {"AttributeDesignator": {"Category": RESOURCE, "AttributeId": "urn:example:a"}}
    inner = {"ForAll": {"VariableId": "q", "Domain": designator, "Iterant": {"Apply": {
        "FunctionId": FN + "string-equal",
        "Argument": [{"VariableReference": {"VariableId": "q"}}, {"Value": "a"}]}}}}
    doc = _policy({"Condition": {"ForAny": {"VariableId": "q", "Domain": designator,
                                            "Iterant": inner}}})
    assert "quantified-variable-id-distinct" in _expr_rules(doc)


# --- 7.2, 7.3 short identifier definitions; 7.4 sets reached once -------------------------

def _sets(*sets):
    reg = ShortIdSets()
    reg.add_document({"Bundle": {"ShortIdSet": list(sets)}})
    return reg


@pytest.mark.parametrize("short_ids", [
    [{"Name": "a", "Value": "{a}x"}],                              # references itself
    [{"Name": "a", "Value": "{b}x"}, {"Name": "b", "Value": "urn:y:"}],  # forward reference
    [{"Name": "a", "Value": "{zz}x"}],                             # undefined
])
def test_short_identifier_values(short_ids):
    s = {"Id": "urn:example:s", "ShortId": short_ids}
    doc = {"Bundle": {"ShortIdSet": [s]}}
    assert _run(shortid_rules.check_short_identifier_definitions, doc, sets=_sets(s)) == [
        "short-identifier-definitions"]


def test_a_policy_reaches_each_set_once():
    s2 = {"Id": "urn:example:s2"}
    s1 = {"Id": "urn:example:s1", "ShortIdSetReference": ["urn:example:s2"]}
    doc = {"Bundle": {"ShortIdSet": [s1, s2], "Policy": [{
        "PolicyId": "urn:example:p", "Version": "1.0", "CombiningAlgId": "urn:example:alg",
        "ShortIdSetReference": ["urn:example:s1", "urn:example:s2"]}]}}
    assert _run(shortid_rules.check_short_identifier_definitions, doc,
                sets=_sets(s1, s2)) == ["short-identifier-set-reached-once"]


# --- 7.36 Content -------------------------------------------------------------------------

@pytest.mark.parametrize("content, serialization", [
    ({"MediaType": "application/json", "Encoding": "base64", "Body": "/w=="}, "jacal"),
    ({"MediaType": "application/json", "Encoding": "gzip", "Body": "abc"}, "jacal"),
    ({"MediaType": "application/json", "Body": '{"a":1,"a":2}'}, "yacal"),
    ({"MediaType": "application/yaml", "Body": "just a scalar"}, "xacml"),
    ({"MediaType": "application/xml", "Body": '<?xml version="1.0" encoding="ISO-8859-1"?><a/>'}, "jacal"),
    ({"Body": "<a/>"}, "jacal"),  # default application/json: the object or array itself
    ({"MediaType": "application/json", "Body": {"a": 1}}, "yacal"),  # YACAL: the JSON text
    # A JSON document, in any form, with an object that repeats a name (7.36).
    ({"MediaType": "application/json", "Body": '{"a":{"b":1,"b\\u0020":2,"b":3}}'}, "xacml"),
    ({"MediaType": "application/json", "Encoding": "base64",
      "Body": "eyJyb2xlIjogImFkbWluIiwgInJvbGUiOiAiZ3Vlc3QifQ=="}, "jacal"),
    # A YAML document whose mapping repeats a key (YAML 1.2.2 3.2.1.1), as text and in base64.
    ({"MediaType": "application/yaml", "Body": "role: admin\nrole: guest\n"}, "jacal"),
    ({"MediaType": "application/yaml", "Body": "role: admin\n'role': guest\n"}, "xacml"),
    ({"MediaType": "application/yaml", "Encoding": "base64",
      "Body": "cm9sZTogYWRtaW4Kcm9sZTogZ3Vlc3QK"}, "yacal"),
])
def test_content_bodies(content, serialization):
    doc = _request("x", content=content)
    assert _run(content_rules.check_content_bodies, doc, serialization) == ["content-body"]


def test_valid_content_bodies_pass():
    for content, serialization in [
        ({"MediaType": "application/json", "Body": {"a": 1}}, "jacal"),
        ({"MediaType": "application/json", "Body": '{"a":1}'}, "yacal"),
        ({"MediaType": "application/json", "Encoding": "base64", "Body": "eyJhIjoxfQ=="}, "xacml"),
        ({"Body": {"a": [1, None]}}, "yacal"),
        # Distinct keys that only look alike: an integer and a string.
        ({"MediaType": "application/yaml", "Body": "1: a\n'1': b\n"}, "jacal"),
        # A key of 6000 hexadecimal digits: a valid document, read without decimal text.
        ({"MediaType": "application/yaml", "Body": "? 0x" + "f" * 6000 + "\n: v\n"}, "jacal"),
    ]:
        assert _run(content_rules.check_content_bodies, _request("x", content=content),
                    serialization) == []


# --- JSON Schema patterns are ECMA-262 (ACAL 7.1.2.2) --------------------------------------

def test_ecma_dot_excludes_line_terminators_and_digit_is_ascii():
    import re
    assert not re.search(translate(r"^\S(.*\S)?$"), "a\u2028b")
    assert not re.search(translate(r"^\d+$"), "\u0661")


# --- helpers ------------------------------------------------------------------------------

def load_catalog_for_tests():
    """The value-representation rule runs over the catalog's propertyAgreement locations."""
    return {"Rule": [{
        "Id": "requestattribute-valuetype-datatype-agreement", "Kind": "propertyAgreement",
        "AppliesTo": {"ParentProperty": "DataType", "ChildCollectionPath": "Value",
                      "ContainerLocations": ["$.Request.RequestEntity[].RequestAttribute[]"]}}]}



def test_typed_integer_holds_a_string_but_a_typed_double_may_hold_a_number():
    # JACAL 5.2.2.1 item 2 / YACAL 5.4.4.2 item 2; JACAL item 3 allows {DataType double, Value 1}.
    integer = _request({"DataType": DT + "integer", "Value": 9}, data_type=DT + "integer")
    double = _request({"DataType": DT + "double", "Value": 1}, data_type=DT + "double")
    assert _run(forms.check_typed_value_forms, integer) == ["typed-value-form"]
    assert _run(forms.check_typed_value_forms, double) == []


def test_xpath_value_in_a_response_list_needs_its_version():
    doc = {"Response": {"Result": [{"Decision": "Permit", "Notice": [{"Id": "urn:example:n",
           "AttributeAssignment": [{"AttributeId": "urn:example:a",
           "DataType": DT + "xpathExpression",
           "Value": [{"XPathCategory": RESOURCE, "XPath": "/a"}]}]}]}]}}
    assert _run(forms.check_xpath_versions_determined, doc) == ["xpath-version-determined"]


def test_entity_value_attributes_are_unique():
    entity = {"Attribute": [{"AttributeId": "urn:example:n", "Value": ["a"]},
                            {"AttributeId": "urn:example:n", "Value": ["b"]}]}
    doc = _request(entity, data_type=DT + "entity")
    assert _run(forms.check_entity_value_attributes, doc) == ["entity-attribute-unique"]
