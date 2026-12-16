"""XACML 1.0 and 1.1 (one namespace): read by the XACML 2.0 structure plus what 1.x differs by."""
from __future__ import annotations

import warnings

import pytest

from acal_core.readers import load, load_with_report
from acal_core.readers.xacml import (
    XACMLInvalidSourceError, XACMLUnsupportedFeatureError, load as load_xacml,
)

P1 = "urn:oasis:names:tc:xacml:1.0:policy"
C1 = "urn:oasis:names:tc:xacml:1.0:context"
FN = "urn:oasis:names:tc:xacml:1.0:function:"
ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"
STRING = "http://www.w3.org/2001/XMLSchema#string"
ALG = "urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:first-applicable"
ANY_TARGET = ("<Target><Subjects><AnySubject/></Subjects><Resources><AnyResource/></Resources>"
              "<Actions><AnyAction/></Actions></Target>")


def _write(tmp_path, text, name="doc.xml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _load(tmp_path, text, **kw):
    path = _write(tmp_path, text)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_xacml(str(path), **kw)
    return doc, [str(w.message) for w in caught]


def _policy(rule_body="", target=ANY_TARGET, extra=""):
    return (f'<Policy xmlns="{P1}" PolicyId="urn:example:p" RuleCombiningAlgId="{ALG}">'
            f'{target}{extra}<Rule RuleId="urn:example:r" Effect="Permit">{rule_body}</Rule>'
            '</Policy>')


def test_xacml1_is_its_own_dialect(tmp_path):
    from acal_core.languages import detect_dialect
    assert detect_dialect(str(_write(tmp_path, _policy())), "xacml") == "xacml-1.x"


def test_any_subject_resource_and_action_constrain_nothing(tmp_path):
    doc, _ = _load(tmp_path, _policy())
    assert "Target" not in doc["Policy"]
    assert "Condition" not in doc["Policy"]["CombinerInput"][0]["Rule"]


def test_a_condition_carrying_its_function_is_an_apply(tmp_path):
    """XACML 1.x typed Condition as ApplyType: FunctionId on the Condition, arguments inside."""
    cond = (f'<Condition FunctionId="{FN}string-equal">'
            f'<AttributeValue DataType="{STRING}">a</AttributeValue>'
            f'<AttributeValue DataType="{STRING}">b</AttributeValue></Condition>')
    doc, _ = _load(tmp_path, _policy(cond))
    apply_ = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert apply_["FunctionId"] == ACAL_FN + "string-equal"
    assert len(apply_["Argument"]) == 2


def test_a_policy_gets_version_1_0_with_one_note(tmp_path):
    inner = _policy().replace(f'<Policy xmlns="{P1}" ', '<Policy ')
    policy_set = (f'<PolicySet xmlns="{P1}" PolicySetId="urn:example:ps" '
                  'PolicyCombiningAlgId="urn:oasis:names:tc:xacml:1.0:policy-combining-algorithm:'
                  f'first-applicable">{ANY_TARGET}{inner}</PolicySet>')
    doc, notes = _load(tmp_path, policy_set)
    assert doc["Policy"]["Version"] == "1.0"
    assert doc["Policy"]["CombinerInput"][0]["Policy"]["Version"] == "1.0"
    assert sum("carry no Version" in n for n in notes) == 1


def test_regexp_string_match_is_string_regexp_match_swapped(tmp_path):
    """XACML 1.0 A.14.13 and 2.0 A.3.13 define them in the same words, regular expression
    first; ACAL's string-regexp-match takes the string first."""
    cond = (f'<Condition FunctionId="{FN}regexp-string-match">'
            f'<AttributeValue DataType="{STRING}">^a.*</AttributeValue>'
            f'<AttributeValue DataType="{STRING}">abc</AttributeValue></Condition>')
    doc, _ = _load(tmp_path, _policy(cond))
    apply_ = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert apply_["FunctionId"] == ACAL_FN + "string-regexp-match"
    assert [a["Value"] for a in apply_["Argument"]] == ["abc", "^a.*"]


def test_undated_duration_type_is_the_xquery_duration(tmp_path):
    dt = "http://www.w3.org/TR/xquery-operators#dayTimeDuration"
    cond = (f'<Condition FunctionId="{FN}dayTimeDuration-equal">'
            f'<AttributeValue DataType="{dt}">P1D</AttributeValue>'
            f'<AttributeValue DataType="{dt}">P1D</AttributeValue></Condition>')
    doc, _ = _load(tmp_path, _policy(cond))
    apply_ = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert apply_["FunctionId"] == ACAL_FN + "dayTimeDuration-equal"
    assert apply_["Argument"][0]["Value"]["DataType"] == \
        "urn:oasis:names:tc:acal:1.0:data-type:dayTimeDuration"


def test_present_is_refused_as_undefined(tmp_path):
    """function:present is in XACML 1.0's identifier table but defined nowhere in 1.0."""
    cond = (f'<Condition FunctionId="{FN}present">'
            f'<AttributeValue DataType="{STRING}">a</AttributeValue></Condition>')
    with pytest.raises(XACMLUnsupportedFeatureError, match="has no ACAL equivalent"):
        _load(tmp_path, _policy(cond))


def test_a_condition_without_its_function_is_invalid_xacml1(tmp_path):
    cond = f'<Condition><AttributeValue DataType="{STRING}">a</AttributeValue></Condition>'
    with pytest.raises(XACMLInvalidSourceError, match="<Condition>.*FunctionId.*XACML 1.x"):
        _load(tmp_path, _policy(cond))


def test_xacml1_selector_converts_through_resource_content(tmp_path):
    target = ANY_TARGET
    cond = (f'<Condition FunctionId="{FN}string-is-in" xmlns:ctx="{C1}" xmlns:md="urn:example:md">'
            f'<AttributeValue DataType="{STRING}">Bart</AttributeValue>'
            '<AttributeSelector RequestContextPath="./ctx:Resource/ctx:ResourceContent/md:r/text()" '
            f'DataType="{STRING}"/></Condition>')
    doc, notes = _load(tmp_path, _policy(cond, target))
    selector = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1][
        "XPathAttributeSelector"]
    assert selector["Path"] == "md:r/text()"
    assert doc["Policy"]["PolicyDefaults"]  # XPath 2.0 declared for the selector


def test_xacml1_request_converts(tmp_path):
    request = (f'<Request xmlns="{C1}">'
               f'<Subject><Attribute AttributeId="urn:example:a" DataType="{STRING}" '
               'Issuer="http://ca.example.com" IssueInstant="2004-01-01T00:00:00Z">'
               '<AttributeValue>x</AttributeValue></Attribute></Subject>'
               f'<Resource><Attribute AttributeId="urn:example:r" DataType="{STRING}">'
               '<AttributeValue>y</AttributeValue></Attribute></Resource>'
               '<Action/></Request>')
    path = _write(tmp_path, request)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc, report = load_with_report(str(path), "xacml")
    entities = doc["Request"]["RequestEntity"]
    subject = entities[0]["RequestAttribute"][0]
    # The issuer is encoded as an XML Name, as for 2.0/3.0 (a content change).
    assert subject["Issuer"] == report.issuers["http://ca.example.com"]
    assert any(kind == "issuer" for kind, _, _ in report.content_changes())
