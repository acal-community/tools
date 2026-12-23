"""Values XACML 3.0's profiles allowed that ACAL's profiles replace or forbid.

- A Multiple Decision scope of Immediate, and an Issuer on content-selector or
  multiple:content-selector, convert to what ACAL allows, with a note
  (→ profile-request-values-convert-to-what-acal-allows).
- The RBAC HasPrivilegesOfRole action value converts in requests, and in policies where an
  anyURI equality or is-in compares it with the action category's action-id; any other use is
  refused (→ rbac-has-privileges-of-role-converts-in-known-forms).
"""
from __future__ import annotations

import json
import os
import warnings
from pathlib import Path

import pytest

from acal_core.readers.xacml import XACMLUnsupportedFeatureError, load

X = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
XS = "http://www.w3.org/2001/XMLSchema#"
ACAL = "urn:oasis:names:tc:acal:1.0:"
FN1 = "urn:oasis:names:tc:xacml:1.0:function:"
RESOURCE = "urn:oasis:names:tc:xacml:3.0:attribute-category:resource"
ACTION = "urn:oasis:names:tc:xacml:3.0:attribute-category:action"
ACTION_ID = "urn:oasis:names:tc:xacml:1.0:action:action-id"
OLD = "urn:oasis:names:tc:xacml:2.0:actions:hasPrivilegesOfRole"
NEW = ACAL + "action:has-privileges-of-role"
XPATH_DT = "urn:oasis:names:tc:xacml:3.0:data-type:xpathExpression"


def _convert(path, **kw):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load(str(path), **kw)
    # The reader's notes are UserWarnings; a ResourceWarning from another test's parser, collected
    # here, is not one of them.
    return doc, [str(w.message) for w in caught if issubclass(w.category, UserWarning)]


def _attribute(attribute_id, value, data_type=f"{XS}string", issuer=None, extra=""):
    issuer = f' Issuer="{issuer}"' if issuer else ""
    return (f'<Attribute AttributeId="{attribute_id}"{issuer} IncludeInResult="false">'
            f'<AttributeValue DataType="{data_type}"{extra}>{value}</AttributeValue></Attribute>')


def _request(tmp_path, category, *attributes, content=""):
    path = tmp_path / "r.xml"
    path.write_text(
        f'<Request xmlns="{X}" ReturnPolicyIdList="false" CombinedDecision="false">'
        f'<Attributes Category="{category}">{content}{"".join(attributes)}</Attributes></Request>',
        encoding="utf-8")
    return path


def _attributes(doc):
    return doc["Request"]["RequestEntity"][0].get("RequestAttribute", [])


# --- Multiple Decision scope -------------------------------------------------------------------

SCOPE = "urn:oasis:names:tc:xacml:2.0:resource:scope"


def test_a_scope_of_immediate_is_dropped_with_a_note(tmp_path):
    doc, notes = _convert(_request(tmp_path, RESOURCE, _attribute(SCOPE, "Immediate"),
                                   _attribute("urn:example:r", "x")))
    assert [a["AttributeId"] for a in _attributes(doc)] == ["urn:example:r"]
    assert any("scope attribute with the value Immediate was dropped" in n for n in notes)


def test_a_scope_of_children_is_kept(tmp_path):
    doc, notes = _convert(_request(tmp_path, RESOURCE, _attribute(SCOPE, "Children")))
    assert _attributes(doc) == [{"AttributeId": ACAL + "resource:scope", "Value": ["Children"]}]
    assert not any("scope" in n for n in notes)


def test_a_scope_of_immediate_is_refused_under_strict(tmp_path):
    with pytest.raises(XACMLUnsupportedFeatureError, match="Immediate.*--strict"):
        load(str(_request(tmp_path, RESOURCE, _attribute(SCOPE, "Immediate"))), strict=True)


# --- Issuer on content-selector ----------------------------------------------------------------

@pytest.mark.parametrize("xacml, acal", [
    ("urn:oasis:names:tc:xacml:3.0:content-selector", ACAL + "content-selector"),
    ("urn:oasis:names:tc:xacml:3.0:profile:multiple:content-selector",
     ACAL + "profile:multiple:content-selector"),
])
def test_an_issuer_on_a_content_selector_is_dropped_with_a_note(tmp_path, xacml, acal):
    selector = _attribute(xacml, "/doc/a", XPATH_DT, issuer="urn:example:idp",
                          extra=f' XPathCategory="{RESOURCE}"')
    doc, notes = _convert(_request(tmp_path, RESOURCE, selector,
                                   content='<Content><doc xmlns=""><a/></doc></Content>'))
    (attribute,) = _attributes(doc)
    assert attribute["AttributeId"] == acal
    assert "Issuer" not in attribute
    assert any("Issuer 'urn:example:idp'" in n and "was dropped" in n for n in notes)


def test_an_issuer_on_a_content_selector_is_refused_under_strict(tmp_path):
    selector = _attribute("urn:oasis:names:tc:xacml:3.0:content-selector", "/doc/a", XPATH_DT,
                          issuer="urn:example:idp", extra=f' XPathCategory="{RESOURCE}"')
    path = _request(tmp_path, RESOURCE, selector, content='<Content><doc xmlns=""><a/></doc></Content>')
    with pytest.raises(XACMLUnsupportedFeatureError, match="Issuer.*--strict"):
        load(str(path), strict=True)


# --- RBAC HasPrivilegesOfRole: requests --------------------------------------------------------

def test_has_privileges_of_role_in_a_request_becomes_acal_s_string_value(tmp_path):
    doc, notes = _convert(_request(tmp_path, ACTION, _attribute(ACTION_ID, OLD, f"{XS}anyURI")))
    assert _attributes(doc) == [{"AttributeId": ACAL + "action:action-id", "Value": [NEW]}]
    assert any("has-privileges-of-role (string)" in n for n in notes)


def test_has_privileges_of_role_beside_other_actions_keeps_them_anyuri(tmp_path):
    attribute = (f'<Attribute AttributeId="{ACTION_ID}" IncludeInResult="false">'
                 f'<AttributeValue DataType="{XS}anyURI">urn:example:read</AttributeValue>'
                 f'<AttributeValue DataType="{XS}anyURI">{OLD}</AttributeValue></Attribute>')
    doc, _ = _convert(_request(tmp_path, ACTION, attribute))
    by_type = {a.get("DataType"): a["Value"] for a in _attributes(doc)}
    assert by_type == {ACAL + "data-type:anyURI": ["urn:example:read"], None: [NEW]}


@pytest.mark.parametrize("category, attribute_id, data_type", [
    (RESOURCE, ACTION_ID, f"{XS}anyURI"),           # another category
    (ACTION, "urn:example:verb", f"{XS}anyURI"),    # another attribute
    (ACTION, ACTION_ID, f"{XS}string"),             # another data type
])
def test_has_privileges_of_role_elsewhere_in_a_request_is_refused(tmp_path, category, attribute_id, data_type):
    path = _request(tmp_path, category, _attribute(attribute_id, OLD, data_type))
    with pytest.raises(XACMLUnsupportedFeatureError, match="RBAC Profile replaces it only"):
        _convert(path)


def test_has_privileges_of_role_in_a_request_is_refused_under_strict(tmp_path):
    with pytest.raises(XACMLUnsupportedFeatureError, match="--strict"):
        load(str(_request(tmp_path, ACTION, _attribute(ACTION_ID, OLD, f"{XS}anyURI"))), strict=True)


# --- RBAC HasPrivilegesOfRole: policies --------------------------------------------------------

def _designator(attribute_id=ACTION_ID, category=ACTION, data_type=f"{XS}anyURI", must=False):
    return (f'<AttributeDesignator Category="{category}" AttributeId="{attribute_id}" '
            f'DataType="{data_type}" MustBePresent="{str(must).lower()}"/>')


def _value(data_type=f"{XS}anyURI", value=OLD):
    return f'<AttributeValue DataType="{data_type}">{value}</AttributeValue>'


def _one_and_only(designator):
    return f'<Apply FunctionId="{FN1}anyURI-one-and-only">{designator}</Apply>'


def _policy(tmp_path, target="", condition=None, rules=""):
    rule = (f'<Rule RuleId="r" Effect="Permit"><Condition>{condition}</Condition></Rule>'
            if condition else '<Rule RuleId="r" Effect="Permit"/>')
    path = tmp_path / "p.xml"
    path.write_text(
        f'<Policy xmlns="{X}" PolicyId="urn:example:p" Version="1.0" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:permit-overrides">'
        f'<Target>{target}</Target>{rule}{rules}</Policy>', encoding="utf-8")
    return path


def _match(must=False, value=OLD):
    return (f'<AnyOf><AllOf><Match MatchId="{FN1}anyURI-equal">{_value(value=value)}'
            f'{_designator(must=must)}</Match></AllOf></AnyOf>')


def _equal(value_first=True):
    args = [_value(), _one_and_only(_designator())]
    if not value_first:
        args.reverse()
    return f'<Apply FunctionId="{FN1}anyURI-equal">{"".join(args)}</Apply>'


STRING_IS_IN = {"Apply": {"FunctionId": ACAL + "function:string-is-in", "Argument": [
    {"Value": NEW},
    {"AttributeDesignator": {"Category": ACAL + "attribute-category:action",
                             "AttributeId": ACAL + "action:action-id"}}]}}


def _condition(doc):
    return doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]


def test_a_match_on_has_privileges_of_role_becomes_string_is_in(tmp_path):
    doc, notes = _convert(_policy(tmp_path, target=_match()))
    assert doc["Policy"]["Target"] == STRING_IS_IN
    assert any("1 use: policy 'urn:example:p'" in n for n in notes)
    assert not any("had no action-id" in n for n in notes)  # exact: a content change only


def test_a_match_with_must_be_present_drops_it_and_notes_the_error_case(tmp_path):
    doc, notes = _convert(_policy(tmp_path, target=_match(must=True)))
    assert doc["Policy"]["Target"] == STRING_IS_IN
    assert any("had no action-id" in n for n in notes)


@pytest.mark.parametrize("value_first", [True, False])
def test_an_anyuri_equal_through_one_and_only_becomes_string_is_in(tmp_path, value_first):
    doc, notes = _convert(_policy(tmp_path, condition=_equal(value_first)))
    assert _condition(doc) == STRING_IS_IN
    assert any("rule 'r' in policy 'urn:example:p'" in n and "several" in n for n in notes)


# A converted comparison decides as its source wherever the source did not error. The requests
# are converted too: action-id holds the HasPrivilegesOfRole value as a string, others as anyURI.
IND = "Indeterminate"
REQUESTS = {"read": ["urn:example:read"], "query": [OLD], "none": [], "both": ["urn:example:read", OLD]}


def _evaluate(expr, request):
    (key, value), = expr.items()
    if key == "Value":
        return value["Value"] if isinstance(value, dict) else value
    if key == "AttributeDesignator":
        bag = [v for a in request for v in a["Value"]
               if a["AttributeId"] == value["AttributeId"] and a.get("DataType") == value.get("DataType")]
        return IND if not bag and value.get("MustBePresent") else bag
    args = [_evaluate(a, request) for a in value["Argument"]]
    if IND in args:
        return IND
    fn = value["FunctionId"].rsplit(":", 1)[1]
    if fn.endswith("-is-in"):
        return args[0] in args[1]
    if fn.endswith("-one-and-only"):
        return args[0][0] if len(args[0]) == 1 else IND
    if fn.endswith("-equal"):
        return args[0] == args[1]
    raise AssertionError(fn)


def _converted_request(tmp_path, values):
    if not values:
        return []
    attribute = (f'<Attribute AttributeId="{ACTION_ID}" IncludeInResult="false">'
                 + "".join(_value(value=v) for v in values) + "</Attribute>")
    doc, _ = _convert(_request(tmp_path, ACTION, attribute))
    return _attributes(doc)


@pytest.mark.parametrize("form, source", [
    # source results on: read, query, none, both
    ("match", [False, True, False, True]),
    ("match-must-be-present", [False, True, IND, True]),
    ("equal", [False, True, IND, IND]),
])
def test_a_converted_comparison_decides_as_its_source_where_the_source_did_not_error(
        tmp_path, form, source):
    target = _match(must=form == "match-must-be-present") if form != "equal" else ""
    doc, _ = _convert(_policy(tmp_path, target=target, condition=_equal() if form == "equal" else None))
    expr = doc["Policy"]["Target"] if form != "equal" else _condition(doc)
    for (name, values), expected in zip(REQUESTS.items(), source):
        converted = _evaluate(expr, _converted_request(tmp_path, values))
        if expected is IND:
            assert converted in (True, False), name   # the errors-tier difference, noted
        else:
            assert converted == expected, name


def test_another_anyuri_read_of_action_id_in_the_same_policy_is_refused_by_default(tmp_path):
    """On a HasPrivilegesOfRole query, anyURI-one-and-only(action-id) is now Indeterminate where
    the source compared the value; that can change the decision."""
    ordinary = (f'<Rule RuleId="read" Effect="Permit"><Condition>'
                f'<Apply FunctionId="{FN1}anyURI-equal">{_value(value="urn:example:read")}'
                f'{_one_and_only(_designator())}</Apply></Condition></Rule>')
    path = _policy(tmp_path, target=_match(), rules=ordinary)
    with pytest.raises(XACMLUnsupportedFeatureError, match="rule 'read' in policy 'urn:example:p'"):
        _convert(path)
    doc, notes = _convert(path, accept_semantic_changes=True)
    assert any("sees no action-id" in n for n in notes)


def test_another_anyuri_is_in_read_of_action_id_in_the_same_policy_is_exact(tmp_path):
    ordinary = (f'<Rule RuleId="read" Effect="Permit"><Target>{_match(value="urn:example:read")}'
                f'</Target></Rule>')
    doc, notes = _convert(_policy(tmp_path, target=_match(), rules=ordinary))
    assert not any("sees no action-id" in n for n in notes)


@pytest.mark.parametrize("condition", [
    # another function around it
    f'<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:anyURI-starts-with">{_value()}'
    f'{_one_and_only(_designator())}</Apply>',
    # another attribute
    f'<Apply FunctionId="{FN1}anyURI-is-in">{_value()}{_designator("urn:example:verb")}</Apply>',
    # another data type
    f'<Apply FunctionId="{FN1}string-is-in">{_value(f"{XS}string")}'
    f'{_designator(data_type=f"{XS}string")}</Apply>',
])
def test_any_other_use_of_has_privileges_of_role_in_a_policy_is_refused(tmp_path, condition):
    with pytest.raises(XACMLUnsupportedFeatureError, match="rule 'r' in policy 'urn:example:p'"):
        _convert(_policy(tmp_path, condition=condition))


def test_has_privileges_of_role_in_a_policy_is_refused_under_strict(tmp_path):
    with pytest.raises(XACMLUnsupportedFeatureError, match="--strict"):
        load(str(_policy(tmp_path, target=_match())), strict=True)


def test_a_policy_without_the_value_is_unchanged_and_unnoted(tmp_path):
    doc, notes = _convert(_policy(tmp_path, target=_match(value="urn:example:read")))
    assert doc["Policy"]["Target"]["Apply"]["FunctionId"] == ACAL + "function:anyURI-is-in"
    assert not any("RBAC" in n for n in notes)


# --- XACML 2.0, where the RBAC value and the scope attribute come from --------------------------

P2 = "urn:oasis:names:tc:xacml:2.0:policy:schema:os"
C2 = "urn:oasis:names:tc:xacml:2.0:context:schema:os"


def _request2(tmp_path, resource="", action=""):
    path = tmp_path / "r2.xml"
    path.write_text(
        f'<Request xmlns="{C2}"><Subject/><Resource>{resource}</Resource><Action>{action}</Action>'
        f'<Environment/></Request>', encoding="utf-8")
    return path


def _attribute2(attribute_id, value, data_type):
    return (f'<Attribute AttributeId="{attribute_id}" DataType="{data_type}">'
            f'<AttributeValue>{value}</AttributeValue></Attribute>')


def test_xacml2_rbac_policy_and_request_convert(tmp_path):
    path = tmp_path / "p2.xml"
    path.write_text(
        f'<Policy xmlns="{P2}" PolicyId="urn:example:p" RuleCombiningAlgId='
        f'"urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:permit-overrides"><Target><Actions>'
        f'<Action><ActionMatch MatchId="{FN1}anyURI-equal">{_value()}'
        f'<ActionAttributeDesignator AttributeId="{ACTION_ID}" DataType="{XS}anyURI"/>'
        f'</ActionMatch></Action></Actions></Target><Rule RuleId="r" Effect="Permit"/></Policy>',
        encoding="utf-8")
    policy, _ = _convert(path)
    assert policy["Policy"]["Target"] == STRING_IS_IN
    request, _ = _convert(_request2(tmp_path, action=_attribute2(ACTION_ID, OLD, f"{XS}anyURI")))
    action = next(e for e in request["Request"]["RequestEntity"]
                  if e["Category"] == ACAL + "attribute-category:action")
    assert action["RequestAttribute"] == [{"AttributeId": ACAL + "action:action-id", "Value": [NEW]}]


def test_xacml2_scope_of_immediate_is_dropped(tmp_path):
    resource = (_attribute2("urn:oasis:names:tc:xacml:1.0:resource:resource-id", "urn:example:r", f"{XS}string")
                + _attribute2(SCOPE, "Immediate", f"{XS}string"))
    doc, notes = _convert(_request2(tmp_path, resource=resource))
    entity = next(e for e in doc["Request"]["RequestEntity"]
                  if e["Category"] == ACAL + "attribute-category:resource")
    assert [a["AttributeId"] for a in entity["RequestAttribute"]] == [ACAL + "resource:resource-id"]
    assert any("Immediate was dropped" in n for n in notes)


@pytest.mark.parametrize("category, values", [
    (RESOURCE, ["Immediate", "Children"]),
    (RESOURCE, ["Siblings"]),
    (ACTION, ["Children"]),
])
def test_a_scope_acal_does_not_allow_is_refused(tmp_path, category, values):
    attribute = (f'<Attribute AttributeId="{SCOPE}" IncludeInResult="false">'
                 + "".join(_value(f"{XS}string", v) for v in values) + "</Attribute>")
    with pytest.raises(XACMLUnsupportedFeatureError, match="allows only a string Children or Descendants"):
        _convert(_request(tmp_path, category, attribute))


# --- The converted documents are valid ACAL ----------------------------------------------------

def _jacal_valid(tmp_path, doc):
    jacal = pytest.importorskip("jacal_validator.validator")
    from jacal_validator.schemas import SCHEMA_FILES

    spec = Path(os.environ.get("ACAL_SPEC_DIR",
                               Path(__file__).resolve().parents[2].parent / "acal-spec"))
    if not spec.is_dir():
        pytest.skip("spec checkout not found")
    out = tmp_path / "out.json"
    out.write_text(json.dumps(doc), encoding="utf-8")
    result = jacal.validate(
        out,
        core_structure_path=spec / SCHEMA_FILES["core_structure"],
        core_constraints_path=spec / SCHEMA_FILES["core_constraints"],
        xpath_structure_path=spec / SCHEMA_FILES["xpath_structure"],
        jsonpath_structure_path=spec / SCHEMA_FILES["jsonpath_structure"],
    )
    assert result.valid, [i.message for i in result.issues]


def test_converted_rbac_policy_and_request_are_valid_jacal(tmp_path):
    policy, _ = _convert(_policy(tmp_path, target=_match(must=True), condition=_equal()))
    _jacal_valid(tmp_path, policy)
    request, _ = _convert(_request(tmp_path, ACTION, _attribute(ACTION_ID, OLD, f"{XS}anyURI")))
    _jacal_valid(tmp_path, request)
