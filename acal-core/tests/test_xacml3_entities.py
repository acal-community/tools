"""The XACML 3.0 Related and Nested Entities Profile (CS02), which ACAL Core incorporates: its
quantified expressions are ACAL's (Core 7.27), its attribute-designator and attribute-selector
functions became EntityAttributeDesignator (Core 7.20) and the XPath profile's
XPathEntityAttributeSelector (5.3.4). Also PolicyIssuer (XACML 3.0 core, interpreted by the
Administration and Delegation Profile) and a PolicySet's MaxDelegationDepth, which ACAL keeps.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from acal_core.readers import load, load_with_report
from acal_core.readers.xacml import XACMLUnsupportedFeatureError

FIXTURE = Path(__file__).parent / "fixtures" / "xacml3" / "entities-profile.xml"
FN = "urn:oasis:names:tc:acal:1.0:function:"
X = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
SUBJECT = "urn:oasis:names:tc:xacml:1.0:subject-category:access-subject"
ENTITY = "urn:oasis:names:tc:xacml:3.0:data-type:entity"
XS = "http://www.w3.org/2001/XMLSchema#"


def _load(path, **kw):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return load(str(path), "xacml", **kw)


def _policy(tmp_path, condition, defaults=""):
    path = tmp_path / "p.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">{defaults}'
        f'<Target/><Rule RuleId="r" Effect="Permit"><Condition>{condition}</Condition></Rule>'
        f'</Policy>', encoding="utf-8")
    return path


def _condition(doc):
    return doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]


def _orgs(var="org"):
    return (f'<AttributeDesignator Category="{SUBJECT}" AttributeId="urn:example:organization" '
            f'DataType="{ENTITY}" MustBePresent="false"/>')


def _entity_designator(var, attribute, data_type="string", extra=""):
    return (f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:attribute-designator">'
            f'<VariableReference VariableId="{var}"/>'
            f'<AttributeValue DataType="{XS}anyURI">{attribute}</AttributeValue>'
            f'<AttributeValue DataType="{XS}anyURI">{XS}{data_type}</AttributeValue>{extra}</Apply>')


def _type_is(value, var="org"):
    return (f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-is-in">'
            f'<AttributeValue DataType="{XS}string">{value}</AttributeValue>'
            f'{_entity_designator(var, "urn:example:organization-type")}</Apply>')


# --- Quantified expressions --------------------------------------------------------------------

@pytest.mark.parametrize("name", ["ForAny", "ForAll", "Select"])
def test_a_quantified_expression_becomes_acal_s(tmp_path, name):
    doc = _load(_policy(tmp_path, f'<{name} VariableId="org">{_orgs()}{_type_is("commercial")}</{name}>'))
    q = _condition(doc)[name]
    assert q["VariableId"] == "org"
    assert q["Domain"]["AttributeDesignator"]["DataType"] == "urn:oasis:names:tc:acal:1.0:data-type:entity"
    designator = q["Iterant"]["Apply"]["Argument"][1]["EntityAttributeDesignator"]
    assert designator["Expression"] == {"VariableReference": {"VariableId": "org"}}
    assert designator["AttributeId"] == "urn:example:organization-type"


def test_a_quantified_variable_with_a_non_local_id_is_rewritten_with_its_references(tmp_path):
    """VariableId is rewritten to a local identifier by the same rule as every VariableId, so the
    references in the iterant still name the variable."""
    doc = _load(_policy(tmp_path, f'<ForAny VariableId="urn:example:org">{_orgs()}'
                                  f'{_type_is("commercial", var="urn:example:org")}</ForAny>'))
    q = _condition(doc)["ForAny"]
    ref = q["Iterant"]["Apply"]["Argument"][1]["EntityAttributeDesignator"]["Expression"]
    assert ref["VariableReference"]["VariableId"] == q["VariableId"] != "urn:example:org"


def test_a_quantified_expression_with_a_literal_domain_is_refused(tmp_path):
    with pytest.raises(XACMLUnsupportedFeatureError, match="domain of <ForAny> is a literal"):
        _load(_policy(tmp_path, f'<ForAny VariableId="v"><AttributeValue DataType="{XS}string">a'
                                f'</AttributeValue>{_type_is("commercial", var="v")}</ForAny>'))


def test_quantified_expressions_are_refused_in_xacml2(tmp_path):
    path = tmp_path / "p2.xml"
    path.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:2.0:policy:schema:os" PolicyId="urn:example:p" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:deny-overrides">'
        '<Target/><Rule RuleId="r" Effect="Permit"><Condition FunctionId="urn:oasis:names:tc:'
        'xacml:1.0:function:and"><ForAny VariableId="v"/></Condition></Rule></Policy>',
        encoding="utf-8")
    with pytest.raises(XACMLUnsupportedFeatureError, match="ForAny"):
        _load(path)


# Evaluating the converted quantifiers with a small local model of ACAL's definitions (Core
# 7.27.1-7.27.4), which are the profile's (Section 5). It treats every designator as the whole bag
# of organizations and models no selector: it checks that the domain and iterant were not
# exchanged and that the variable is bound to each value in turn, and no more. It is not evidence
# that a converted policy decides as its source; no ACAL evaluator exists here yet.
INDETERMINATE = "Indeterminate"


def _evaluate(expr, orgs, env=None):
    env = env or {}
    (key, value), = expr.items()
    if key == "Value":
        return value["Value"] if isinstance(value, dict) else value
    if key == "AttributeDesignator":
        return orgs
    if key == "VariableReference":
        return env[value["VariableId"]]
    if key == "EntityAttributeDesignator":
        entity = _evaluate(value["Expression"], orgs, env)
        if entity is INDETERMINATE:
            return INDETERMINATE
        return entity.get(value["AttributeId"], [])
    if key in ("ForAny", "ForAll", "Select", "Map"):
        results = [(v, _evaluate(value["Iterant"], orgs, {**env, value["VariableId"]: v}))
                   for v in _evaluate(value["Domain"], orgs, env)]
        outcomes = [r for _, r in results]
        if key == "ForAny":
            return True if True in outcomes else INDETERMINATE if INDETERMINATE in outcomes else False
        if key == "ForAll":
            return False if False in outcomes else INDETERMINATE if INDETERMINATE in outcomes else True
        if INDETERMINATE in outcomes:
            return INDETERMINATE
        return [v for v, r in results if r is True] if key == "Select" else outcomes
    fn, args = value["FunctionId"], [_evaluate(a, orgs, env) for a in value["Argument"]]
    if INDETERMINATE in args:
        return INDETERMINATE
    if fn == FN + "string-is-in":
        return args[0] in args[1]
    if fn == FN + "string-one-and-only":
        return args[0][0] if len(args[0]) == 1 else INDETERMINATE
    raise AssertionError(fn)


ACME = {"urn:example:organization-type": ["commercial"], "urn:example:organization-name": ["Acme"]}
CITY = {"urn:example:organization-type": ["government"], "urn:example:organization-name": ["City"]}
BROKEN = {"urn:example:organization-type": ["commercial"], "urn:example:organization-name": ["A", "B"]}


@pytest.mark.parametrize("orgs, for_any, for_all", [
    ([ACME, CITY], True, False),
    ([CITY, ACME], True, False),
    ([ACME], True, True),
    ([], False, True),          # an empty domain: ForAny false, ForAll true
])
def test_converted_for_any_and_for_all_bind_domain_and_iterant_as_the_profile_does(
        tmp_path, orgs, for_any, for_all):
    for name, expected in (("ForAny", for_any), ("ForAll", for_all)):
        doc = _load(_policy(tmp_path, f'<{name} VariableId="org">{_orgs()}{_type_is("commercial")}</{name}>'))
        assert _evaluate(_condition(doc), orgs) == expected, name


def test_converted_select_and_map_bind_domain_and_iterant_as_the_profile_does(tmp_path):
    names = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-one-and-only">'
             f'{_entity_designator("m", "urn:example:organization-name")}</Apply>')
    doc = _load(_policy(tmp_path, f'<Map VariableId="m"><Select VariableId="org">{_orgs()}'
                                  f'{_type_is("commercial")}</Select>{names}</Map>'))
    expr = _condition(doc)
    assert _evaluate(expr, [ACME, CITY]) == ["Acme"]
    assert _evaluate(expr, []) == []
    # Map is Indeterminate if its iterant is for any value (BROKEN has two names).
    assert _evaluate(expr, [ACME, BROKEN]) == INDETERMINATE
    assert _evaluate(expr, [BROKEN, ACME]) == INDETERMINATE


# --- attribute-designator and attribute-selector -------------------------------------------------

def test_attribute_designator_becomes_an_entity_attribute_designator(tmp_path):
    extra = (f'<AttributeValue DataType="{XS}boolean">true</AttributeValue>'
             f'<AttributeValue DataType="{XS}string">https://registry.example/ca</AttributeValue>')
    doc = _load(_policy(tmp_path, f'<ForAny VariableId="org">{_orgs()}'
                                  f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:boolean-is-in">'
                                  f'<AttributeValue DataType="{XS}boolean">true</AttributeValue>'
                                  f'{_entity_designator("org", "urn:example:approved", "boolean", extra)}'
                                  f'</Apply></ForAny>'))
    d = _condition(doc)["ForAny"]["Iterant"]["Apply"]["Argument"][1]["EntityAttributeDesignator"]
    assert d == {"AttributeId": "urn:example:approved",
                 "DataType": "urn:oasis:names:tc:acal:1.0:data-type:boolean",
                 "MustBePresent": True,
                 "Issuer": "https::registry.example_x002F_ca",   # encoded like every issuer
                 "Expression": {"VariableReference": {"VariableId": "org"}}}


def test_attribute_designator_on_a_category_finds_the_request_entity_by_category(tmp_path):
    """A literal anyURI first argument names a request entity's Category, mapped to ACAL's."""
    call = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:attribute-designator">'
            f'<AttributeValue DataType="{XS}anyURI">urn:oasis:names:tc:xacml:3.0:attribute-category:'
            f'resource</AttributeValue><AttributeValue DataType="{XS}anyURI">urn:example:owner'
            f'</AttributeValue><AttributeValue DataType="{XS}anyURI">{XS}string</AttributeValue></Apply>')
    doc = _load(_policy(tmp_path, f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:'
                                  f'string-is-in"><AttributeValue DataType="{XS}string">a'
                                  f'</AttributeValue>{call}</Apply>'))
    d = _condition(doc)["Apply"]["Argument"][1]["EntityAttributeDesignator"]
    assert d["Expression"] == {"Value": {
        "DataType": "urn:oasis:names:tc:acal:1.0:data-type:anyURI",
        "Value": "urn:oasis:names:tc:acal:1.0:attribute-category:resource"}}


def test_attribute_designator_with_a_computed_attribute_id_is_refused(tmp_path):
    computed = ('<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:anyURI-one-and-only">'
                f'<AttributeDesignator Category="{SUBJECT}" AttributeId="urn:example:which" '
                f'DataType="{XS}anyURI" MustBePresent="false"/></Apply>')
    call = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:attribute-designator">'
            f'<VariableReference VariableId="org"/>{computed}'
            f'<AttributeValue DataType="{XS}anyURI">{XS}string</AttributeValue></Apply>')
    with pytest.raises(XACMLUnsupportedFeatureError, match="Argument 2 of attribute-designator"):
        _load(_policy(tmp_path, f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:'
                                f'names:tc:xacml:1.0:function:string-is-in"><AttributeValue '
                                f'DataType="{XS}string">a</AttributeValue>{call}</Apply></ForAny>'))


def _selector(extra=""):
    return (f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:attribute-selector">'
            f'<VariableReference VariableId="org"/>'
            f'<AttributeValue xmlns:md="urn:example:medical" DataType="urn:oasis:names:tc:xacml:3.0:'
            f'data-type:xpathExpression" XPathCategory="urn:example:ignored">md:record/md:owner'
            f'</AttributeValue><AttributeValue DataType="{XS}anyURI">{XS}string</AttributeValue>'
            f'{extra}</Apply>')


def test_attribute_selector_becomes_an_xpath_entity_attribute_selector(tmp_path):
    doc = _load(_policy(tmp_path,
                        f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:names:tc:'
                        f'xacml:1.0:function:string-is-in"><AttributeValue DataType="{XS}string">a'
                        f'</AttributeValue>{_selector()}</Apply></ForAny>',
                        defaults='<PolicyDefaults><XPathVersion>http://www.w3.org/TR/1999/'
                                 'REC-xpath-19991116</XPathVersion></PolicyDefaults>'))
    s = _condition(doc)["ForAny"]["Iterant"]["Apply"]["Argument"][1]["XPathEntityAttributeSelector"]
    assert s["Path"] == "md:record/md:owner"
    assert s["Namespaces"]["md"] == "urn:example:medical"   # the literal's in-scope prefix
    assert "XPathCategory" not in s                          # the profile ignores it
    assert s["Expression"] == {"VariableReference": {"VariableId": "org"}}
    # The XPath 1.0 declaration governs the selector's path, so it is converted, not dropped.
    assert doc["Policy"]["PolicyDefaults"] == [
        {"XPathPolicyDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath20/"}}]


def _selector_call(tmp_path, extra, **kw):
    return _load(_policy(tmp_path, f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:'
                                   f'names:tc:xacml:1.0:function:string-is-in"><AttributeValue '
                                   f'DataType="{XS}string">a</AttributeValue>{_selector(extra)}'
                                   f'</Apply></ForAny>'), **kw)


# Profile 6.2: the fifth argument is an anyURI, the AttributeId of the entity's attribute whose
# xpathExpression selects the context node; it "corresponds to the ContextSelectorId".
_CONTEXT = (f'<AttributeValue DataType="{XS}boolean">false</AttributeValue>'
            f'<AttributeValue DataType="{XS}anyURI">urn:example:context-selector</AttributeValue>')


def test_attribute_selector_with_a_context_selector_is_refused_by_default(tmp_path):
    """ACAL uses no context-selector attribute with an Issuer (XPath Profile 5.3.3, applied to
    entities by 5.3.4); the profile allows one, so results can differ."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="ContextSelectorId"):
        _selector_call(tmp_path, _CONTEXT)


def test_attribute_selector_with_a_context_selector_converts_when_accepted(tmp_path):
    doc = _selector_call(tmp_path, _CONTEXT, accept_semantic_changes=True)
    s = _condition(doc)["ForAny"]["Iterant"]["Apply"]["Argument"][1]["XPathEntityAttributeSelector"]
    assert s["ContextSelectorId"] == "urn:example:context-selector"


def test_attribute_selector_with_a_computed_context_selector_is_refused(tmp_path):
    computed = (f'<AttributeValue DataType="{XS}boolean">false</AttributeValue>'
                f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:anyURI-one-and-only">'
                f'<AttributeDesignator Category="{SUBJECT}" AttributeId="urn:example:which" '
                f'DataType="{XS}anyURI" MustBePresent="false"/></Apply>')
    with pytest.raises(XACMLUnsupportedFeatureError, match="Argument 5 of attribute-selector"):
        _selector_call(tmp_path, computed, accept_semantic_changes=True)


def _designator_on(source):
    return (f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-is-in">'
            f'<AttributeValue DataType="{XS}string">a</AttributeValue>'
            f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:attribute-designator">{source}'
            f'<AttributeValue DataType="{XS}anyURI">urn:example:owner</AttributeValue>'
            f'<AttributeValue DataType="{XS}anyURI">{XS}string</AttributeValue></Apply></Apply>')


def test_a_computed_category_is_refused_by_default(tmp_path):
    """A category computed at run time cannot be rewritten to ACAL's, so if it yields an XACML
    category URI the converted policy misses the entity the source finds."""
    computed = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:anyURI-one-and-only">'
                f'<AttributeDesignator Category="{SUBJECT}" AttributeId="urn:example:which" '
                f'DataType="{XS}anyURI" MustBePresent="false"/></Apply>')
    with pytest.raises(XACMLUnsupportedFeatureError, match="computed and may yield a category"):
        _load(_policy(tmp_path, _designator_on(computed)))
    _, report = load_with_report(str(_policy(tmp_path, _designator_on(computed))), "xacml",
                                 accept_semantic_changes=True)
    assert any("computed and may yield a category" in n.message for n in report.notes)


def test_an_entity_computed_by_entity_one_and_only_needs_no_note(tmp_path):
    entity = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:entity-one-and-only">'
              f'{_orgs()}</Apply>')
    path = _policy(tmp_path, _designator_on(entity))
    doc, report = load_with_report(str(path), "xacml")
    d = _condition(doc)["Apply"]["Argument"][1]["EntityAttributeDesignator"]
    assert d["Expression"]["Apply"]["FunctionId"] == FN + "entity-one-and-only"
    assert not any("category" in n.message for n in report.notes)


def test_the_entity_bag_functions_map_to_acal_s(tmp_path):
    call = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:integer-equal">'
            f'<AttributeValue DataType="{XS}integer">1</AttributeValue>'
            f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:entity-bag-size">{_orgs()}'
            f'</Apply></Apply>')
    doc = _load(_policy(tmp_path, call))
    assert _condition(doc)["Apply"]["Argument"][1]["Apply"]["FunctionId"] == FN + "entity-bag-size"


def test_an_issuer_argument_keeps_its_whitespace(tmp_path):
    """Issuers compare with string-equal, so " registry " and "registry" stay distinct."""
    issued = (f'<AttributeValue DataType="{XS}boolean">false</AttributeValue>'
              f'<AttributeValue DataType="{XS}string"> registry </AttributeValue>')
    doc = _load(_policy(tmp_path, f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:'
                                  f'names:tc:xacml:1.0:function:string-is-in"><AttributeValue '
                                  f'DataType="{XS}string">a</AttributeValue>'
                                  f'{_entity_designator("org", "urn:example:owner", "string", issued)}'
                                  f'</Apply></ForAny>'))
    d = _condition(doc)["ForAny"]["Iterant"]["Apply"]["Argument"][1]["EntityAttributeDesignator"]
    assert d["Issuer"] != "registry" and "registry" in d["Issuer"]


def test_a_description_on_a_profile_function_is_noted(tmp_path):
    described = _entity_designator("org", "urn:example:organization-type").replace(
        '<VariableReference', '<Description>who decides</Description><VariableReference', 1)
    path = _policy(tmp_path, f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:names:'
                             f'tc:xacml:1.0:function:string-is-in"><AttributeValue DataType="{XS}string">'
                             f'a</AttributeValue>{described}</Apply></ForAny>')
    _, report = load_with_report(str(path), "xacml")
    assert any("who decides" in n.message for n in report.notes)


# --- Entity values, PolicyIssuer, MaxDelegationDepth ----------------------------------------------

def test_an_entity_literal_is_refused_with_the_reason(tmp_path):
    with pytest.raises(XACMLUnsupportedFeatureError, match="YACAL and JACAL schemas give an"):
        _load(_policy(tmp_path, f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:'
                                f'entity-bag-size"><Apply FunctionId="urn:oasis:names:tc:xacml:3.0:'
                                f'function:entity-bag"><AttributeValue DataType="{ENTITY}"><Attribute '
                                f'AttributeId="urn:example:a" IncludeInResult="false"><AttributeValue '
                                f'DataType="{XS}string">x</AttributeValue></Attribute></AttributeValue>'
                                f'</Apply></Apply>'))


def test_an_entity_valued_request_attribute_is_refused_with_the_reason(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text(
        f'<Request xmlns="{X}" ReturnPolicyIdList="false" CombinedDecision="false">'
        f'<Attributes Category="{SUBJECT}"><Attribute AttributeId="urn:example:organization" '
        f'IncludeInResult="false"><AttributeValue DataType="{ENTITY}"><Attribute AttributeId='
        f'"urn:example:organization-type" IncludeInResult="false"><AttributeValue DataType='
        f'"{XS}string">commercial</AttributeValue></Attribute></AttributeValue></Attribute>'
        f'</Attributes></Request>', encoding="utf-8")
    with pytest.raises(XACMLUnsupportedFeatureError, match="has an entity value"):
        _load(path)


def test_policy_issuer_and_a_policy_set_s_max_delegation_depth_carry_across():
    doc = _load(FIXTURE)
    assert doc["Policy"]["MaxDelegationDepth"] == 2
    assert doc["Policy"]["PolicyIssuer"] == {"Attribute": [
        {"AttributeId": "urn:example:issuer:name", "Value": ["Policy Administrator"]}]}


def test_a_policy_issuer_attribute_asking_to_be_included_in_results_is_noted(tmp_path):
    path = tmp_path / "pi.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"><PolicyIssuer>'
        f'<Attribute AttributeId="urn:example:issuer" IncludeInResult="true"><AttributeValue '
        f'DataType="{XS}string">admin</AttributeValue></Attribute></PolicyIssuer><Target/>'
        f'<Rule RuleId="r" Effect="Permit"/></Policy>', encoding="utf-8")
    _, report = load_with_report(str(path), "xacml")
    assert any("IncludeInResult" in n.message and "PolicyIssuer" in n.message for n in report.notes)


def test_the_entities_fixture_converts_with_only_the_expected_notes():
    """Combining algorithms and XPath 1.0 are noted; nothing about the profile's constructs."""
    _, report = load_with_report(str(FIXTURE), "xacml")
    profile_terms = ("ForAny", "ForAll", "Select", "Map", "attribute-designator",
                     "attribute-selector", "PolicyIssuer", "entity")
    assert not [n.message for n in report.notes if any(t in n.message for t in profile_terms)]


def test_a_second_policy_issuer_is_refused(tmp_path):
    issuer = (f'<PolicyIssuer><Attribute AttributeId="urn:example:i" IncludeInResult="false">'
              f'<AttributeValue DataType="{XS}string">a</AttributeValue></Attribute></PolicyIssuer>')
    path = tmp_path / "two.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">{issuer}{issuer}'
        f'<Target/><Rule RuleId="r" Effect="Permit"/></Policy>', encoding="utf-8")
    with pytest.raises(XACMLUnsupportedFeatureError, match="2 <PolicyIssuer> elements"):
        _load(path)


def test_an_empty_policy_issuer_is_refused_citing_entity_type(tmp_path):
    path = tmp_path / "empty.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"><PolicyIssuer/>'
        f'<Target/><Rule RuleId="r" Effect="Permit"/></Policy>', encoding="utf-8")
    with pytest.raises(XACMLUnsupportedFeatureError, match="Attribute->notEmpty"):
        _load(path)


def test_a_quantified_expression_without_domain_and_iterant_is_refused(tmp_path):
    with pytest.raises(XACMLUnsupportedFeatureError, match="exactly two expressions"):
        _load(_policy(tmp_path, '<ForAny VariableId="v"/>'))


def test_an_entity_reached_through_a_defined_variable_needs_no_note(tmp_path):
    """A Select over entities stored in a VariableDefinition, then a quantifier over that
    variable: its quantified variable is an entity, so using it as a designator's source is not a
    computed category."""
    path = tmp_path / "vd.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"><Target/>'
        f'<VariableDefinition VariableId="commercial"><Select VariableId="org">{_orgs()}'
        f'{_type_is("commercial")}</Select></VariableDefinition>'
        f'<Rule RuleId="r" Effect="Permit"><Condition><ForAny VariableId="c">'
        f'<VariableReference VariableId="commercial"/>{_type_is("commercial", var="c")}'
        f'</ForAny></Condition></Rule></Policy>', encoding="utf-8")
    _, report = load_with_report(str(path), "xacml")
    assert not any("category" in n.message for n in report.notes)


def _computed_category():
    return (f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:anyURI-one-and-only">'
            f'<AttributeDesignator Category="{SUBJECT}" AttributeId="urn:example:which" '
            f'DataType="{XS}anyURI" MustBePresent="false"/></Apply>')


def test_a_variable_type_does_not_leak_between_sibling_policies(tmp_path):
    """The first policy's v holds an entity; the second policy's v is a computed category,
    referenced before its definition. The second reference must not borrow the first's type."""
    entity_v = (f'<VariableDefinition VariableId="v"><Apply FunctionId="urn:oasis:names:tc:xacml:'
                f'3.0:function:entity-one-and-only">{_orgs()}</Apply></VariableDefinition>')
    category_v = f'<VariableDefinition VariableId="v">{_computed_category()}</VariableDefinition>'
    use = (f'<Rule RuleId="r" Effect="Permit"><Condition>'
           f'{_designator_on(chr(60) + "VariableReference VariableId=" + chr(34) + "v" + chr(34) + "/>")}'
           f'</Condition></Rule>')
    policy = ('<Policy PolicyId="urn:example:{n}" Version="1.0" RuleCombiningAlgId="urn:oasis:names:'
              'tc:xacml:3.0:rule-combining-algorithm:deny-overrides"><Target/>{body}</Policy>')
    path = tmp_path / "siblings.xml"
    path.write_text(
        f'<PolicySet xmlns="{X}" PolicySetId="urn:example:set" Version="1.0" PolicyCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:policy-combining-algorithm:deny-overrides"><Target/>'
        + policy.format(n="first", body=entity_v + use)
        + policy.format(n="second", body=(
            # A definition that uses v before this policy's own v is defined: the shape in which
            # the first policy's type could have leaked into it.
            f'<VariableDefinition VariableId="a">{_designator_on(chr(60) + "VariableReference VariableId=" + chr(34) + "v" + chr(34) + "/>")}'
            f'</VariableDefinition>' + category_v + '<Rule RuleId="r" Effect="Permit"/>'))
        + '</PolicySet>', encoding="utf-8")
    with pytest.raises(XACMLUnsupportedFeatureError, match="computed and may yield a category"):
        _load(path)


def _policy_with(tmp_path, body):
    path = tmp_path / "order.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"><Target/>{body}'
        f'</Policy>', encoding="utf-8")
    return path


_ENTITY_V = (f'<VariableDefinition VariableId="v"><Apply FunctionId="urn:oasis:names:tc:xacml:3.0:'
             f'function:entity-one-and-only">{_orgs()}</Apply></VariableDefinition>')
_USE_V = _designator_on('<VariableReference VariableId="v"/>')


def test_a_rule_may_use_a_variable_defined_after_it(tmp_path):
    """A policy's variable definitions are read before its rules, so a rule's reference to a
    definition that comes later in the XML has the definition's type."""
    path = _policy_with(tmp_path, f'<Rule RuleId="r" Effect="Permit"><Condition>{_USE_V}'
                                  f'</Condition></Rule>{_ENTITY_V}')
    _, report = load_with_report(str(path), "xacml")
    assert not any("category" in n.message for n in report.notes)


def test_a_definition_using_a_later_definition_is_unproven(tmp_path):
    """A definition that uses another defined after it is read before that one's type is known,
    so the source is treated as possibly a category: refused by default."""
    path = _policy_with(tmp_path, f'<VariableDefinition VariableId="a">{_USE_V}</VariableDefinition>'
                                  f'{_ENTITY_V}<Rule RuleId="r" Effect="Permit"/>')
    with pytest.raises(XACMLUnsupportedFeatureError, match="computed and may yield a category"):
        _load(path)


def test_a_category_form_context_selector_names_both_differences(tmp_path):
    call = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:attribute-selector">'
            f'<AttributeValue DataType="{XS}anyURI">urn:oasis:names:tc:xacml:3.0:attribute-category:'
            f'resource</AttributeValue><AttributeValue DataType="urn:oasis:names:tc:xacml:3.0:'
            f'data-type:xpathExpression" XPathCategory="urn:example:ignored">/record/owner'
            f'</AttributeValue><AttributeValue DataType="{XS}anyURI">{XS}string</AttributeValue>'
            f'{_CONTEXT}</Apply>')
    path = _policy(tmp_path, f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-is-in">'
                             f'<AttributeValue DataType="{XS}string">a</AttributeValue>{call}</Apply>',
                   defaults='<PolicyDefaults><XPathVersion>http://www.w3.org/TR/2007/REC-xpath20-'
                            '20070123</XPathVersion></PolicyDefaults>')
    doc, report = load_with_report(str(path), "xacml", accept_semantic_changes=True)
    s = _condition(doc)["Apply"]["Argument"][1]["XPathEntityAttributeSelector"]
    assert s["ContextSelectorId"] == "urn:example:context-selector"
    notes = [n.message for n in report.notes if "ContextSelectorId" in n.message]
    assert notes and "Issuer" in notes[0] and "XPathCategory" in notes[0]


def test_an_entity_form_context_selector_names_only_the_issuer_difference(tmp_path):
    doc, report = load_with_report(str(_policy(tmp_path,
        f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:'
        f'string-is-in"><AttributeValue DataType="{XS}string">a</AttributeValue>{_selector(_CONTEXT)}'
        f'</Apply></ForAny>')), "xacml", accept_semantic_changes=True)
    notes = [n.message for n in report.notes if "ContextSelectorId" in n.message]
    assert notes and "Issuer" in notes[0] and "XPathCategory" not in notes[0]


def test_a_second_policy_issuer_content_is_refused(tmp_path):
    content = '<Content><x xmlns="urn:example:x"/></Content>'
    path = tmp_path / "pc.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"><PolicyIssuer>'
        f'{content}{content}</PolicyIssuer><Target/><Rule RuleId="r" Effect="Permit"/></Policy>',
        encoding="utf-8")
    with pytest.raises(XACMLUnsupportedFeatureError, match="2 <Content> elements"):
        _load(path)


def test_an_accepted_computed_category_selector_names_the_xpath_category_difference(tmp_path):
    """A computed source not shown to yield entities may be a category: its Content is then a
    request entity's, where ACAL also checks XPathCategory."""
    call = (f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:attribute-selector">'
            f'{_computed_category()}<AttributeValue DataType="urn:oasis:names:tc:xacml:3.0:'
            f'data-type:xpathExpression" XPathCategory="urn:example:ignored">/record/owner'
            f'</AttributeValue><AttributeValue DataType="{XS}anyURI">{XS}string</AttributeValue>'
            f'{_CONTEXT}</Apply>')
    path = _policy(tmp_path, f'<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-is-in">'
                             f'<AttributeValue DataType="{XS}string">a</AttributeValue>{call}</Apply>',
                   defaults='<PolicyDefaults><XPathVersion>http://www.w3.org/TR/2007/REC-xpath20-'
                            '20070123</XPathVersion></PolicyDefaults>')
    _, report = load_with_report(str(path), "xacml", accept_semantic_changes=True)
    notes = [n.message for n in report.notes if "ContextSelectorId" in n.message]
    assert notes and "XPathCategory" in notes[0]


def test_an_anyuri_literal_keeps_non_xml_whitespace(tmp_path):
    """XML Schema collapses only tab, newline, carriage return and space; a no-break space is part
    of the value."""
    attribute = "urn:example:a\u00a0b"
    call = _entity_designator("org", f"  {attribute}\n ")
    doc = _load(_policy(tmp_path, f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:'
                                  f'names:tc:xacml:1.0:function:string-is-in"><AttributeValue '
                                  f'DataType="{XS}string">a</AttributeValue>{call}</Apply></ForAny>'))
    d = _condition(doc)["ForAny"]["Iterant"]["Apply"]["Argument"][1]["EntityAttributeDesignator"]
    assert "a" in d["AttributeId"] and ("\u00a0" in d["AttributeId"] or "%C2%A0" in d["AttributeId"])
    assert not d["AttributeId"].startswith(" ")


def test_an_empty_description_on_a_profile_function_is_noted(tmp_path):
    described = _entity_designator("org", "urn:example:organization-type").replace(
        '<VariableReference', '<Description/><VariableReference', 1)
    path = _policy(tmp_path, f'<ForAny VariableId="org">{_orgs()}<Apply FunctionId="urn:oasis:names:'
                             f'tc:xacml:1.0:function:string-is-in"><AttributeValue DataType="{XS}string">'
                             f'a</AttributeValue>{described}</Apply></ForAny>')
    _, report = load_with_report(str(path), "xacml")
    assert any("Description of a attribute-designator" in n.message for n in report.notes)
