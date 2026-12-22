"""The data types Annex C.2.1 to C.2.4 define by their own syntax, x500Name-equal (C.3.1) with
the x500Name bag and set functions it makes available (C.3.10, C.3.11), and the special match
functions of C.3.15."""
from __future__ import annotations

import pytest

from acal_pdp.errors import Indeterminate
from helpers import (
    SUBJECT, SYNTAX, apply, attr, decide, designator, entity, ev, policy, request, result_of,
    rule, val,
)


def result(expr: dict):
    return ev(expr).v


def x500(text: str) -> dict:
    return val(text, "x500Name")


# --- C.3.1 x500Name-equal: RFC 4514 Section 3, RFC 5280 Section 7.1, RFC 4518 -------------------

@pytest.mark.parametrize("a,b,expected", [
    ("cn=John Smith,o=Medico Corp,c=US", "cn=John Smith,o=Medico Corp,c=US", True),
    # Attribute types: descriptors ignore case, and a descriptor RFC 4514 lists is its OID.
    ("CN=John Smith,O=Medico Corp", "cn=John Smith,2.5.4.10=Medico Corp", True),
    # caseIgnoreMatch after RFC 4518 preparation: case folded, insignificant spaces compressed.
    ("cn=JOHN SMITH", "cn=john smith", True),
    ("cn=John  Smith", "cn=John Smith", True),
    ("cn=John\\20", "cn=John", True),        # an escaped trailing space is insignificant too
    ("cn=Jo hn", "cn=John", False),
    # NFKC normalization (RFC 4518 2.3): the ligature fi is fi.
    ("cn=\ufb01ne", "cn=fine", True),
    # Characters mapped to nothing (RFC 4518 2.2): a soft hyphen.
    ("cn=co\u00adop", "cn=coop", True),
    # The RDNs must match in order.
    ("cn=a,o=b", "o=b,cn=a", False),
    ("cn=a,o=b", "cn=a", False),
    # A multi-valued RDN matches as a set of naming attributes (reading R29).
    ("cn=a+ou=b,o=c", "ou=B+CN=A,o=c", True),
    ("cn=a+ou=b", "cn=a", False),
    # A hexstring holding a UTF8String is compared as that string (reading R31).
    ("cn=#0C044A6F686E", "cn=john", True),
    # Any other hexstring only by its octets.
    ("1.2.3.4=#04024869", "1.2.3.4=#04024869", True),
    ("1.2.3.4=#04024869", "1.2.3.4=Hi", False),
    # Escapes: "\," is a comma in the value, "\4A" an octet.
    ("cn=Smith\\, John", "cn=smith\\2C john", True),
    # The empty name.
    ("", "", True),
    ("", "cn=a", False),
])
def test_x500_name_equal(a, b, expected):
    assert result(apply("x500Name-equal", x500(a), x500(b))) is expected


def test_a_prohibited_character_makes_even_identical_names_unequal():
    # Reading R32: RFC 4518 prohibits code points unassigned in Unicode 3.2 (its repertoire), so
    # the preparation of a value holding one is Undefined, and the attributes do not match.
    name = x500("cn=\U0001F600")
    assert result(apply("x500Name-equal", name, name)) is False


def test_x500_name_equal_compares_the_attribute_type():
    assert result(apply("x500Name-equal", x500("cn=a"), x500("ou=a"))) is False


# --- C.3.15 x500Name-match: the second argument matches a terminal sequence of RDNs --------------

@pytest.mark.parametrize("a,b,expected", [
    # The text's example.
    ("cn=John Smith,o=Medico Corp,c=US", "O=Medico Corp,C=US", True),
    ("cn=John Smith,o=Medico Corp,c=US", "cn=John Smith,o=Medico Corp,c=US", True),
    ("cn=John Smith,o=Medico Corp,c=US", "c=us", True),
    # Not a terminal sequence.
    ("cn=John Smith,o=Medico Corp,c=US", "cn=John Smith,o=Medico Corp", False),
    ("cn=John Smith,o=Medico Corp,c=US", "o=Medico Corp", False),
    # Longer than the first argument.
    ("o=Medico Corp,c=US", "cn=John Smith,o=Medico Corp,c=US", False),
    # Reading R36: the empty name is the empty terminal sequence of every name.
    ("cn=John Smith,c=US", "", True),
])
def test_x500_name_match(a, b, expected):
    assert result(apply("x500Name-match", x500(a), x500(b))) is expected


def test_x500_name_bag_and_set_functions_use_x500_name_equal():
    names = apply("x500Name-bag", x500("cn=A,o=B"), x500("cn=c,o=d"))
    assert result(apply("x500Name-is-in", x500("CN=a,O=b"), names)) is True
    other = apply("x500Name-bag", x500("cn=a,o=b"))
    assert result(apply("x500Name-subset", other, names)) is True
    assert result(apply("x500Name-at-least-one-member-of", other, names)) is True
    assert result(apply("x500Name-set-equals", other, names)) is False
    union = ev(apply("x500Name-union", names, other))
    assert len(union.items) == 2  # no duplicates by x500Name-equal
    assert len(ev(apply("x500Name-intersection", names, other)).items) == 1


# --- C.3.1 rfc822Name-equal and C.3.15 rfc822Name-match --------------------------------------------

def match(address: str, pattern: str) -> bool:
    return result(apply("rfc822Name-match", val(address, "rfc822Name"), val(pattern)))


@pytest.mark.parametrize("address,expected", [
    # The text's examples for a complete address.
    ("Anderson@sun.com", True), ("Anderson@SUN.COM", True), ("Anne.Anderson@sun.com", False),
    ("anderson@sun.com", False), ("Anderson@east.sun.com", False),
])
def test_rfc822_match_a_complete_address(address, expected):
    assert match(address, "Anderson@sun.com") is expected


@pytest.mark.parametrize("address,expected", [
    # The text's examples for a domain.
    ("Anderson@sun.com", True), ("Baxter@SUN.COM", True), ("Anderson@east.sun.com", False),
])
def test_rfc822_match_a_domain(address, expected):
    assert match(address, "sun.com") is expected


@pytest.mark.parametrize("address,expected", [
    # The text's examples for a domain with a leading "." (reading R34).
    ("Anderson@east.sun.com", True), ("anne.anderson@ISRG.EAST.SUN.COM", True),
    ("Anderson@sun.com", False), ("x@beast.sun.com", False),
])
def test_rfc822_match_a_domain_and_its_subdomains(address, expected):
    assert match(address, ".east.sun.com") is expected


def test_rfc822_match_a_pattern_that_is_no_mailbox_matches_nothing():
    assert match("Anderson@sun.com", "Anderson@") is False  # reading R35


def test_rfc822_match_takes_the_name_first():
    with pytest.raises(Indeterminate):
        ev(apply("rfc822Name-match", val("sun.com"), val("Anderson@sun.com", "rfc822Name")))


# --- C.2.1 to C.2.4: values outside the lexical space are syntax errors -------------------------

@pytest.mark.parametrize("data_type,text", [
    ("x500Name", "cn=a, o=b"),
    ("x500Name", "  cn=a"),
    ("x500Name", "cn=a\\"),
    ("x500Name", "cn=#0"),
    ("rfc822Name", "anne"),
    ("rfc822Name", "anne@"),
    ("rfc822Name", "an ne@example.com"),
    ("ipAddress", "10.0.0"),
    ("ipAddress", "10.0.0.1/[::]"),  # a mask of the other family
    ("ipAddress", "::1"),            # an IPv6 address is written in brackets
    ("dnsName", "-a.example.com"),
    ("dnsName", "a.*.example.com"),  # only the left-most label may be the wildcard
    ("dnsName", "a" * 64 + ".com"),
])
def test_a_literal_outside_the_lexical_space_is_a_syntax_error(data_type, text):
    with pytest.raises(Indeterminate) as exc:
        ev(val(text, data_type))
    assert exc.value.status.code == SYNTAX


@pytest.mark.parametrize("data_type,text", [
    ("x500Name", ""),
    ("x500Name", "UID=jsmith,DC=example,DC=net"),
    ("x500Name", "OU=Sales+CN=J.  Smith,DC=example,DC=net"),
    ("x500Name", "CN=James \\\"Jim\\\" Smith\\, III,DC=example,DC=net"),
    ("x500Name", "CN=Before\\0dAfter,DC=example,DC=net"),
    ("x500Name", "1.3.6.1.4.1.1466.0=#04024869"),
    ("x500Name", "CN=Lu\\C4\\8Di\\C4\\87"),
    ("rfc822Name", "\"anne smith\"@example.com"),
    ("rfc822Name", "anne@[192.0.2.1]"),
    ("rfc822Name", "anne@[IPv6:2001:db8::1]"),
    ("ipAddress", "192.0.2.1/255.255.255.0:80-"),
    ("ipAddress", "[2001:db8::1]/[ffff:ffff::]:-1024"),
    ("dnsName", "*.example.com"),
    ("dnsName", "example.com.:443"),
])
def test_valid_literals(data_type, text):
    assert ev(val(text, data_type)).dt == data_type


def test_a_request_value_outside_the_lexical_space_makes_its_use_a_syntax_error():
    req = request(entity(SUBJECT, attr("urn:example:dn", "cn=a, o=b", data_type="x500Name")))
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "x500Name-is-in", val("cn=a,o=b", "x500Name"),
        designator("urn:example:dn", data_type="x500Name"))))
    out = result_of(decide(req, p))
    assert out["Decision"] == "Indeterminate"
    assert out["Status"]["StatusCode"]["Value"] == SYNTAX
