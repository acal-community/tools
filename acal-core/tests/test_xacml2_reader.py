"""XACML 2.0 reader gaps found by running the real OASIS XACML 2.0 conformance suite."""
from __future__ import annotations

import warnings

import pytest

from acal_core.readers.xacml import (
    XACMLInvalidSourceError, XACMLUnsupportedFeatureError, load as load_xacml,
)

P2 = "urn:oasis:names:tc:xacml:2.0:policy:schema:os"
C2 = "urn:oasis:names:tc:xacml:2.0:context:schema:os"
FN = "urn:oasis:names:tc:xacml:1.0:function:"
STRING = "http://www.w3.org/2001/XMLSchema#string"


def _load(tmp_path, text):
    path = tmp_path / "doc.xml"
    path.write_text(text, encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_xacml(str(path))
    return doc, [str(w.message) for w in caught]


def test_xacml2_spelling_of_the_xpath10_identifier_is_xpath10(tmp_path):
    """XACML 1.0 and 2.0 write XPath 1.0 as ".../Rec-xpath-19991116" (the 2.0 conformance
    tests IIIF and IIIG do); XACML 3.0 and the W3C write "REC-". Both are XPath 1.0, so a policy
    that uses XPath reaches the judgement of its expressions, not an unknown-identifier error:
    here the XACML 1.0 xpath-node-count, which takes a string over the whole request context."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="whole request context"):
        _load(tmp_path, f'''<Policy xmlns="{P2}" PolicyId="urn:example:p"
          RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:first-applicable">
          <PolicyDefaults><XPathVersion>http://www.w3.org/TR/1999/Rec-xpath-19991116</XPathVersion></PolicyDefaults>
          <Target/>
          <Rule RuleId="r" Effect="Permit"><Condition>
            <Apply FunctionId="{FN}integer-equal">
              <Apply FunctionId="{FN}xpath-node-count">
                <AttributeValue DataType="{STRING}">//a</AttributeValue></Apply>
              <AttributeValue DataType="http://www.w3.org/2001/XMLSchema#integer">1</AttributeValue>
            </Apply></Condition></Rule></Policy>''')


def _selector_policy(path, declare=True):
    defaults = ("<PolicyDefaults><XPathVersion>http://www.w3.org/TR/1999/Rec-xpath-19991116"
                "</XPathVersion></PolicyDefaults>") if declare else ""
    return f'''<Policy xmlns="{P2}" xmlns:xacml-context="{C2}" xmlns:md="urn:example:md"
      PolicyId="urn:example:p"
      RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:first-applicable">
      {defaults}<Target/>
      <Rule RuleId="r" Effect="Permit"><Condition>
        <Apply FunctionId="{FN}string-is-in">
          <AttributeValue DataType="{STRING}">Bart</AttributeValue>
          <AttributeSelector RequestContextPath="{path}" DataType="{STRING}"/>
        </Apply></Condition></Rule></Policy>'''


def _selector(doc):
    return doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1][
        "XPathAttributeSelector"]


RESOURCE = "urn:oasis:names:tc:acal:1.0:attribute-category:resource"


@pytest.mark.parametrize("source, path", [
    ("./xacml-context:Resource/xacml-context:ResourceContent/md:record/md:name/text()",
     "md:record/md:name/text()"),
    ("/xacml-context:Request/xacml-context:Resource/xacml-context:ResourceContent/md:record/@id",
     "md:record/@id"),
    ("//xacml-context:ResourceContent/md:record/md:name/text()", "md:record/md:name/text()"),
    ("//xacml-context:Resource/xacml-context:ResourceContent//md:name/text()", "//md:name/text()"),
])
def test_xacml2_selector_through_resource_content_converts_exactly(tmp_path, source, path):
    """XACML 2.0 evaluates RequestContextPath from <Request> (§5.42); ResourceContent becomes
    the resource category's Content, whose document element is what ResourceContent held."""
    doc, notes = _load(tmp_path, _selector_policy(source))
    selector = _selector(doc)
    assert selector["Category"] == RESOURCE and selector["Path"] == path
    assert selector["Namespaces"]["md"] == "urn:example:md"
    assert doc["Policy"]["PolicyDefaults"] == [
        {"XPathPolicyDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath20/"}}]
    assert not any("assumes" in n for n in notes)
    # Exact, so --strict converts the selector too. (Under --strict a whole XACML policy is
    # refused for its combining algorithm first, so the selector is tested on its own.)
    assert _strict_selector(tmp_path, source)["XPathAttributeSelector"]["Path"] == path


def _strict_selector(tmp_path, source):
    from acal_core.readers.xacml import (
        XACML2_NS, XACMLVersion, _Converter, _parse_with_namespaces,
    )
    path_file = tmp_path / "strict.xml"
    path_file.write_text(_selector_policy(source), encoding="utf-8")
    root, in_scope = _parse_with_namespaces(str(path_file))
    selector = next(e for e in root.iter() if e.tag.endswith("}AttributeSelector"))
    converter = _Converter(XACML2_NS, XACMLVersion.V2_0, strict=True, in_scope=in_scope)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return converter._selector(selector)


def test_xacml2_descendant_selector_converts_with_its_assumption(tmp_path):
    doc, notes = _load(tmp_path, _selector_policy("//md:record/md:name/text()"))
    assert _selector(doc)["Path"] == "//md:record/md:name/text()"
    assert any("assumes the request holds XML in that namespace only inside <ResourceContent>"
               in n for n in notes)
    with pytest.raises(XACMLUnsupportedFeatureError,
                       match="assumes the request holds XML.*Refused under --strict"):
        _strict_selector(tmp_path, "//md:record/md:name/text()")


@pytest.mark.parametrize("source", [
    "./xacml-context:Subject/xacml-context:Attribute/xacml-context:AttributeValue/text()",
    "//xacml-context:AttributeValue/text()",
    "md:record/md:name/text()",
])
def test_xacml2_selector_outside_the_resource_content_is_refused(tmp_path, source):
    with pytest.raises(XACMLUnsupportedFeatureError, match="only a path into the resource content"):
        _load(tmp_path, _selector_policy(source))


def test_xacml2_selector_outside_the_xpath10_subset_is_refused(tmp_path):
    """IIIF005 in the XACML 2.0 suite: "[?]" is not XPath."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="may evaluate differently"):
        _load(tmp_path, _selector_policy("//md:record[?]/md:name/text()"))


def test_xacml2_selector_without_a_declared_version_is_xpath10(tmp_path):
    """XACML 2.0 knows only XPath 1.0, so a policy using a selector without <XPathVersion>
    gets ACAL's XPath 2.0 declaration, without which a selector is never evaluated."""
    doc, notes = _load(tmp_path, _selector_policy("//md:record/md:name/text()", declare=False))
    assert doc["Policy"]["PolicyDefaults"] == [
        {"XPathPolicyDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath20/"}}]
    assert any("converted to XPath 2.0" in n for n in notes)


def test_xacml2_obligations_on_a_policy_set_convert(tmp_path):
    doc, _ = _load(tmp_path, f'''<PolicySet xmlns="{P2}" PolicySetId="urn:example:ps"
      PolicyCombiningAlgId="urn:oasis:names:tc:xacml:1.0:policy-combining-algorithm:first-applicable">
      <Target/>
      <Policy PolicyId="urn:example:p"
        RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:first-applicable">
        <Target/><Rule RuleId="r" Effect="Permit"/></Policy>
      <Obligations>
        <Obligation ObligationId="urn:example:obligation" FulfillOn="Permit">
          <AttributeAssignment AttributeId="urn:example:attr" DataType="{STRING}">v</AttributeAssignment>
        </Obligation>
      </Obligations></PolicySet>''')
    notices = doc["Policy"]["NoticeExpression"]
    assert len(notices) == 1
    assert notices[0]["Id"] == "urn:example:obligation"


@pytest.mark.parametrize("element, text", [
    ("SubjectAttributeDesignator",  # IIA004: the designator omits AttributeId
     f'<SubjectAttributeDesignator DataType="{STRING}"/>'),
    ("Apply", f'<Apply><AttributeValue DataType="{STRING}">a</AttributeValue></Apply>'),
    ("AttributeValue", '<AttributeValue>a</AttributeValue>'),
])
def test_xacml2_policy_missing_a_required_attribute_is_refused(tmp_path, element, text):
    body = (f'<Apply FunctionId="{FN}string-is-in"><AttributeValue DataType="{STRING}">a'
            f'</AttributeValue>{text}</Apply>') if element != "Apply" else text
    with pytest.raises(XACMLInvalidSourceError, match=f"<{element}>.*XACML 2.0 requires"):
        _load(tmp_path, f'''<Policy xmlns="{P2}" PolicyId="urn:example:p"
          RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:first-applicable">
          <Target/><Rule RuleId="r" Effect="Permit"><Condition>{body}</Condition></Rule></Policy>''')


def test_xacml2_request_attribute_missing_its_id_is_refused(tmp_path):
    """IIA005: the Action attribute omits AttributeId."""
    with pytest.raises(XACMLInvalidSourceError, match="<Attribute> has no AttributeId"):
        _load(tmp_path, f'''<Request xmlns="{C2}">
          <Subject/><Resource/>
          <Action><Attribute DataType="{STRING}"><AttributeValue>read</AttributeValue></Attribute></Action>
          <Environment/></Request>''')


def test_xacml2_request_attribute_value_needs_no_data_type(tmp_path):
    """In a 2.0 request the DataType is on the Attribute, not on each value: the check keys on
    the context namespace, where AttributeValue has no required attribute."""
    doc, _ = _load(tmp_path, f'''<Request xmlns="{C2}">
      <Subject><Attribute AttributeId="urn:example:a" DataType="{STRING}">
        <AttributeValue>x</AttributeValue></Attribute></Subject>
      <Resource/><Action/><Environment/></Request>''')
    assert doc["Request"]["RequestEntity"]


# -- XACML 1.0/2.0 xpath-node-* functions: XPath strings over the request context --------------

def _function_policy(fn, *paths, wrap="boolean"):
    args = "".join(f'<AttributeValue DataType="{STRING}">{p}</AttributeValue>' for p in paths)
    call = f'<Apply FunctionId="{FN}{fn}">{args}</Apply>'
    if wrap == "count":
        call = (f'<Apply FunctionId="{FN}integer-equal">{call}'
                '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#integer">1'
                '</AttributeValue></Apply>')
    return f'''<Policy xmlns="{P2}" xmlns:xacml-context="{C2}" xmlns:md="urn:example:md"
      PolicyId="urn:example:p"
      RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:first-applicable">
      <Target/><Rule RuleId="r" Effect="Permit"><Condition>{call}</Condition></Rule></Policy>'''


def _call(doc, wrap="boolean"):
    apply_ = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    return apply_["Argument"][0]["Apply"] if wrap == "count" else apply_


CONTENT = "./xacml-context:Resource/xacml-context:ResourceContent/"
ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"


def test_xacml1_xpath_node_count_on_the_resource_content_converts_exactly(tmp_path):
    doc, notes = _load(tmp_path, _function_policy("xpath-node-count", CONTENT + "md:record//md:name",
                                                  wrap="count"))
    call = _call(doc, "count")
    assert call["FunctionId"] == ACAL_FN + "xpath-node-count"
    value = call["Argument"][0]["Value"]
    assert value["XPathCategory"] == RESOURCE and value["XPath"] == "md:record//md:name"
    assert value["Namespaces"]["md"] == "urn:example:md"
    # XACML 1.0/2.0 knows only XPath 1.0: the policy now declares ACAL's XPath 2.0.
    assert doc["Policy"]["PolicyDefaults"] == [
        {"XPathPolicyDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath20/"}}]
    assert not any("assumes" in n for n in notes)


def test_xacml1_xpath_node_equal_with_a_descendant_path_notes_its_assumption(tmp_path):
    doc, notes = _load(tmp_path, _function_policy("xpath-node-equal", "//md:record",
                                                  CONTENT + "md:record"))
    call = _call(doc)
    assert [a["Value"]["XPath"] for a in call["Argument"]] == ["//md:record", "md:record"]
    assert any("assumes the request holds XML in that namespace only inside <ResourceContent>"
               in n for n in notes)


def test_xacml1_xpath_node_match_is_swapped_to_candidate_first(tmp_path):
    """XACML: match(ancestor, below); ACAL: match(candidate, ancestor)."""
    doc, _ = _load(tmp_path, _function_policy("xpath-node-match", CONTENT + "md:record",
                                              CONTENT + "md:record/md:name"))
    call = _call(doc)
    assert call["FunctionId"] == ACAL_FN + "xpath-node-match"
    assert [a["Value"]["XPath"] for a in call["Argument"]] == ["md:record/md:name", "md:record"]


@pytest.mark.parametrize("below", ["md:record/@id", "md:record/md:name/text()",
                                   "md:record/node()", "md:record/attribute::id"])
def test_xacml1_xpath_node_match_on_non_elements_is_a_results_tier_change(tmp_path, below):
    """XACML 2.0 counts attribute and element nodes below; ACAL counts descendants (no
    attributes, but text and comments): they can disagree unless the tested nodes are elements."""
    policy = _function_policy("xpath-node-match", CONTENT + "md:record", CONTENT + below)
    with pytest.raises(XACMLUnsupportedFeatureError, match="--accept-semantic-changes"):
        _load(tmp_path, policy)
    path = tmp_path / "accepted.xml"
    path.write_text(policy, encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_xacml(str(path), accept_semantic_changes=True)
    assert _call(doc)["Argument"][0]["Value"]["XPath"] == below


@pytest.mark.parametrize("path", [
    "/", ".",
    "//*[local-name()='Attribute'][namespace-uri()='urn:oasis:names:tc:xacml:2.0:context:schema:os']",
    "./xacml-context:Subject/xacml-context:Attribute",
])
def test_xacml1_xpath_function_over_the_request_itself_is_refused(tmp_path, path):
    """The XACML 2.0 suite's IIIG tests select the request's own elements; ACAL has no XML
    view of the request, so there is nothing equivalent."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="only a path into the resource content"):
        _load(tmp_path, _function_policy("xpath-node-count", path, wrap="count"))


def test_xacml1_xpath_function_argument_computed_at_evaluation_is_refused(tmp_path):
    designator = (f'<SubjectAttributeDesignator AttributeId="urn:example:path" '
                  f'DataType="{STRING}"/>')
    policy = _function_policy("xpath-node-count", "x", wrap="count").replace(
        f'<AttributeValue DataType="{STRING}">x</AttributeValue>',
        f'<Apply FunctionId="{FN}string-one-and-only">{designator}</Apply>')
    with pytest.raises(XACMLUnsupportedFeatureError, match="computed at evaluation time"):
        _load(tmp_path, policy)
