"""XACML 2.0 and 3.0 requests convert to ACAL requests."""
from __future__ import annotations

import warnings

import pytest

from acal_core.readers import load, load_with_report
from acal_core.readers.xacml import XACMLUnsupportedFeatureError

X3 = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
X2C = "urn:oasis:names:tc:xacml:2.0:context:schema:os"
XS = "http://www.w3.org/2001/XMLSchema#"
ACAL = "urn:oasis:names:tc:acal:1.0:"
SUBJECT = "urn:oasis:names:tc:xacml:1.0:subject-category:access-subject"
RESOURCE = "urn:oasis:names:tc:xacml:3.0:attribute-category:resource"


def _request(tmp_path, body, ns=X3, root_attrs='ReturnPolicyIdList="false" CombinedDecision="false"'):
    path = tmp_path / "r.xml"
    path.write_text(f'<Request xmlns="{ns}" {root_attrs}>{body}</Request>', encoding="utf-8")
    return path


def _read(path, **kw):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return load(str(path), "xacml", **kw)["Request"]


def test_values_group_by_attribute_id_datatype_and_issuer(tmp_path):
    """XACML gives each value its DataType and allows an attribute twice; ACAL has one
    RequestAttribute per (AttributeId, DataType, Issuer)."""
    path = _request(tmp_path, (
        f'<Attributes Category="{SUBJECT}">'
        f'<Attribute AttributeId="urn:example:a" IncludeInResult="false">'
        f'<AttributeValue DataType="{XS}string">s1</AttributeValue>'
        f'<AttributeValue DataType="{XS}integer">7</AttributeValue></Attribute>'
        f'<Attribute AttributeId="urn:example:a" IncludeInResult="false">'
        f'<AttributeValue DataType="{XS}string">s2</AttributeValue></Attribute>'
        f'<Attribute AttributeId="urn:example:a" Issuer="ca" IncludeInResult="false">'
        f'<AttributeValue DataType="{XS}string">s3</AttributeValue></Attribute>'
        '</Attributes>'))
    (entity,) = _read(path)["RequestEntity"]
    assert entity["Category"] == ACAL + "subject-category:access-subject"
    assert entity["RequestAttribute"] == [
        {"AttributeId": "urn:example:a", "Value": ["s1", "s2"]},
        {"AttributeId": "urn:example:a", "DataType": ACAL + "data-type:integer", "Value": [7]},
        {"AttributeId": "urn:example:a", "Issuer": "ca", "Value": ["s3"]},
    ]


def test_include_in_result_and_request_flags_are_kept(tmp_path):
    path = _request(tmp_path, (
        f'<Attributes Category="{SUBJECT}"><Attribute AttributeId="urn:example:a" IncludeInResult="true">'
        f'<AttributeValue DataType="{XS}string">s</AttributeValue></Attribute></Attributes>'),
        root_attrs='ReturnPolicyIdList="true" CombinedDecision="true"')
    request = _read(path)
    assert request["ReturnPolicyIdList"] is True and request["CombinedDecision"] is True
    assert request["RequestEntity"][0]["RequestAttribute"][0]["IncludeInResult"] is True


def test_ids_and_multi_requests(tmp_path):
    path = _request(tmp_path, (
        f'<Attributes Category="{SUBJECT}" xml:id="s1"><Attribute AttributeId="urn:example:a" '
        f'IncludeInResult="false"><AttributeValue DataType="{XS}string">s</AttributeValue>'
        f'</Attribute></Attributes>'
        f'<Attributes Category="{RESOURCE}" xml:id="r1"/>'
        '<MultiRequests><RequestReference><AttributesReference ReferenceId="s1"/>'
        '<AttributesReference ReferenceId="r1"/></RequestReference></MultiRequests>'))
    request = _read(path)
    assert [e.get("Id") for e in request["RequestEntity"]] == ["s1", "r1"]
    assert request["MultiRequests"] == {"RequestReference": [{"RequestEntityReference": ["s1", "r1"]}]}


def test_content_is_kept_as_canonical_xml(tmp_path):
    path = _request(tmp_path, (
        f'<Attributes Category="{RESOURCE}"><Content>'
        '<md:record xmlns:md="urn:md"><md:name>x</md:name></md:record>'
        '</Content></Attributes>'))
    content = _read(path)["RequestEntity"][0]["Content"]
    # The XACML 3.0 default namespace is in scope at the content's root, so the text declares it
    # (its in-scope namespaces are part of its infoset, ACAL Core 7.36).
    assert content == {"MediaType": "application/xml", "Body": (
        '<md:record xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" xmlns:md="urn:md">'
        '<md:name>x</md:name></md:record>')}


def test_xacml2_sections_become_entities(tmp_path):
    path = _request(tmp_path, (
        f'<Subject><Attribute AttributeId="urn:example:a" DataType="{XS}integer" '
        f'IssueInstant="2002-01-01T00:00:00Z"><AttributeValue>5</AttributeValue></Attribute></Subject>'
        '<Resource><ResourceContent><r xmlns="urn:r"/></ResourceContent></Resource>'
        '<Action/><Environment/>'), ns=X2C, root_attrs="")
    with pytest.warns(UserWarning, match="IssueInstant"):
        request = load(str(path), "xacml")["Request"]
    categories = [e["Category"] for e in request["RequestEntity"]]
    assert categories == [ACAL + "subject-category:access-subject",
                          ACAL + "attribute-category:resource", ACAL + "attribute-category:action",
                          ACAL + "attribute-category:environment"]
    assert request["RequestEntity"][0]["RequestAttribute"] == [
        {"AttributeId": "urn:example:a", "DataType": ACAL + "data-type:integer", "Value": [5]}]
    assert request["RequestEntity"][1]["Content"]["Body"] == '<r xmlns="urn:r"></r>'
    with pytest.raises(XACMLUnsupportedFeatureError, match="IssueInstant"):
        load(str(path), "xacml", strict=True)


def test_request_content_changes_match_the_policies(tmp_path):
    """A relative attribute id is written in full (a request cannot hold the short identifier
    set), the same URI a converted policy's {attr}<name> expands to; issuers are encoded."""
    path = _request(tmp_path, (
        f'<Attributes Category="{SUBJECT}"><Attribute AttributeId="role" '
        'Issuer="http://ca.example/x" IncludeInResult="false">'
        f'<AttributeValue DataType="{XS}string">doctor</AttributeValue></Attribute></Attributes>'))
    doc, report = load_with_report(str(path), "xacml")
    attribute = doc["Request"]["RequestEntity"][0]["RequestAttribute"][0]
    assert attribute["AttributeId"] == "https://github.com/acal-community/tools/id/attribute/role"
    assert attribute["Issuer"] == "http::ca.example_x002F_x"
    kinds = {kind for kind, _, _ in report.content_changes()}
    assert {"attribute id", "issuer"} <= kinds


@pytest.mark.parametrize("first, second", [("true", "false"), ("false", "true")])
def test_disagreeing_include_in_result_is_refused_by_default_in_either_order(first, second, tmp_path):
    """Merging would return values the source did not ask for: a semantic change."""
    path = _request(tmp_path, (
        f'<Attributes Category="{SUBJECT}">'
        f'<Attribute AttributeId="urn:example:a" IncludeInResult="{first}">'
        f'<AttributeValue DataType="{XS}string">s1</AttributeValue></Attribute>'
        f'<Attribute AttributeId="urn:example:a" IncludeInResult="{second}">'
        f'<AttributeValue DataType="{XS}string">s2</AttributeValue></Attribute></Attributes>'))
    with pytest.raises(XACMLUnsupportedFeatureError, match="--accept-semantic-changes"):
        load(str(path), "xacml")
    with pytest.warns(UserWarning, match="different IncludeInResult"):
        request = load(str(path), "xacml", accept_semantic_changes=True)["Request"]
    assert request["RequestEntity"][0]["RequestAttribute"][0]["IncludeInResult"] is True


# --- ACAL Annex C.2.1 to C.2.4: name-type values must be in their lexical space -----------------

X500 = "urn:oasis:names:tc:xacml:1.0:data-type:x500Name"
RFC822 = "urn:oasis:names:tc:xacml:1.0:data-type:rfc822Name"
IPADDRESS = "urn:oasis:names:tc:xacml:2.0:data-type:ipAddress"
DNSNAME = "urn:oasis:names:tc:xacml:2.0:data-type:dnsName"


def _name_request(tmp_path, data_type, value):
    return _request(tmp_path, (
        f'<Attributes Category="{SUBJECT}">'
        f'<Attribute AttributeId="urn:example:a" IncludeInResult="false">'
        f'<AttributeValue DataType="{data_type}">{value}</AttributeValue></Attribute>'
        f'</Attributes>'))


@pytest.mark.parametrize("value, written", [
    # The forms RFC 1779 and RFC 2253 allowed: spaces around separators and at the ends, ";".
    ("cn=Julius Hibbert, o=Medico Corp, c=US", "cn=Julius Hibbert,o=Medico Corp,c=US"),
    ("  cn=Anne,OU=Sun Labs, o=Sun, c=US", "cn=Anne,OU=Sun Labs,o=Sun,c=US"),
    ("cn = a + ou = b ; o = c", "cn=a+ou=b,o=c"),
    # Escaped spaces belong to the value and stay.
    ("cn=\\ a\\ , o=b", "cn=\\ a\\ ,o=b"),
])
def test_an_x500_name_in_a_legacy_form_is_written_in_rfc4514_form(tmp_path, value, written):
    path = _name_request(tmp_path, X500, value)
    doc, report = load_with_report(str(path), "xacml")
    attribute = doc["Request"]["RequestEntity"][0]["RequestAttribute"][0]
    assert attribute["Value"] == [written]
    assert ("x500Name value", value, written) in report.content_changes()
    with pytest.raises(XACMLUnsupportedFeatureError, match="Refused under --strict"):
        load(str(path), "xacml", strict=True)


def test_an_x500_name_already_in_rfc4514_form_is_kept_without_a_note(tmp_path):
    path = _name_request(tmp_path, X500, "cn=Julius Hibbert,o=Medico Corp,c=US")
    doc, report = load_with_report(str(path), "xacml")
    assert doc["Request"]["RequestEntity"][0]["RequestAttribute"][0]["Value"] == [
        "cn=Julius Hibbert,o=Medico Corp,c=US"]
    assert report.content_changes() == []


@pytest.mark.parametrize("data_type, value", [
    (X500, "not a name"), (X500, "cn=a,,o=b"),
    (RFC822, "anne"), (IPADDRESS, "256.0.0.1"), (DNSNAME, "a.*.example.com"),
])
def test_a_name_value_outside_its_lexical_space_is_refused(tmp_path, data_type, value):
    from acal_core.readers.xacml import XACMLInvalidValueError
    with pytest.raises(XACMLInvalidValueError, match="Annex C.2"):
        _read(_name_request(tmp_path, data_type, value))
