"""Attribute designators and retrieval (Sections 7.18 to 7.20, 8.4.4 to 8.4.6), and the
missing-attribute status and detail (Sections 8.17.3, 7.44, 7.45)."""
from __future__ import annotations

import pytest

from acal_pdp.config import Config
from acal_pdp.errors import Indeterminate
from acal_pdp.values import Bag
from helpers import (
    ENVIRONMENT, MISSING, PROCESSING, RESOURCE, SUBJECT, apply, attr, decide, designator, dt,
    entity, ev, policy, request, result_of, rule, status, val,
)

ROLE = "urn:example:role"


def bag_values(result) -> list:
    assert isinstance(result, Bag)
    return [v.v for v in result.items]


# --- Section 8.4.4 / 7.18 matching -----------------------------------------------------------

def test_designator_returns_every_matching_value():
    req = request(entity(SUBJECT, attr(ROLE, "a", "b"), attr("urn:example:other", "c")))
    assert bag_values(ev(designator(ROLE), req)) == ["a", "b"]


def test_category_must_match():
    req = request(entity(RESOURCE, attr(ROLE, "a")))
    assert bag_values(ev(designator(ROLE, SUBJECT), req)) == []


def test_effective_data_type_must_match():
    # Section 7.29: an attribute with no DataType is a string attribute.
    req = request(entity(SUBJECT, attr(ROLE, "7"), attr(ROLE, 7, data_type="integer")))
    assert bag_values(ev(designator(ROLE, data_type="integer"), req)) == [7]
    assert bag_values(ev(designator(ROLE), req)) == ["7"]


def test_designator_takes_the_expected_data_type_when_it_has_none():
    # Section 7.15 rule 2(c): integer-one-and-only expects a bag of integers.
    req = request(entity(SUBJECT, attr(ROLE, 7, data_type="integer")))
    assert ev(apply("integer-one-and-only", designator(ROLE)), req).v == 7


def test_issuer_matching():
    req = request(entity(SUBJECT, attr(ROLE, "a", issuer="urn:example:idp1"),
                         attr(ROLE, "b", issuer="urn:example:idp2"), attr(ROLE, "c")))
    # With an Issuer, only that issuer's attribute; without one, all of them (Section 7.18).
    assert bag_values(ev(designator(ROLE, issuer="urn:example:idp2"), req)) == ["b"]
    assert sorted(bag_values(ev(designator(ROLE), req))) == ["a", "b", "c"]


# --- Section 8.4.5 MustBePresent -------------------------------------------------------------

def test_missing_attribute_is_an_empty_bag_unless_must_be_present():
    req = request(entity(SUBJECT, attr("urn:example:x", "1")))
    assert bag_values(ev(designator(ROLE), req)) == []
    assert bag_values(ev(designator(ROLE, must=False), req)) == []
    with pytest.raises(Indeterminate) as exc:
        ev(designator(ROLE, must=True), req)
    assert exc.value.status.code == MISSING
    detail = exc.value.status.missing[0]
    assert (detail.category, detail.attribute_id, detail.data_type) == (SUBJECT, ROLE, dt("string"))


def test_missing_attribute_detail_in_the_response():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-equal", apply("string-one-and-only",
                              designator(ROLE, must=True, issuer="urn:example:idp")), val("x"))))
    out = decide(request(entity(SUBJECT, attr("urn:example:x", "1"))), p)
    result = result_of(out)
    assert result["Decision"] == "Indeterminate"
    assert result["Status"]["StatusCode"]["Value"] == MISSING
    assert result["Status"]["StatusDetail"] == {"MissingAttributeDetail": [{
        "Category": SUBJECT, "AttributeId": ROLE, "DataType": dt("string"),
        "Issuer": "urn:example:idp"}]}


def test_missing_attribute_detail_can_be_left_out():
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-equal", apply("string-one-and-only", designator(ROLE, must=True)), val("x"))))
    out = decide(request(entity(SUBJECT)), p, config=Config(missing_attribute_detail=False))
    assert status(out) == MISSING
    assert "StatusDetail" not in result_of(out)["Status"]


def test_detail_never_lists_an_attribute_the_request_supplied():
    # The request supplies ROLE as a string; a designator asking for it with another Issuer is
    # missing, but Section 8.17.3 forbids listing an attribute whose values were supplied.
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-equal", apply("string-one-and-only",
                              designator(ROLE, must=True, issuer="urn:example:other")), val("x"))))
    out = decide(request(entity(SUBJECT, attr(ROLE, "x", issuer="urn:example:idp"))), p)
    assert status(out) == MISSING
    assert "StatusDetail" not in result_of(out)["Status"]


# --- Section 8.4.5: one bag for the whole evaluation -----------------------------------------

def test_the_same_bag_is_used_every_time():
    from helpers import evaluator
    from acal_pdp.scope import Scope
    e = evaluator(request(entity(SUBJECT, attr(ROLE, "a"))))
    first = e.eval(designator(ROLE), Scope(e.root), None)
    e.context.request["RequestEntity"][0]["RequestAttribute"][0]["Value"].append("b")
    assert e.eval(designator(ROLE), Scope(e.root), None) == first


# --- Section 8.4.6 environment attributes ---------------------------------------------------

def test_context_handler_supplies_the_current_date_and_time():
    config = Config(now="2026-12-20T10:30:00+02:00")
    current = "urn:oasis:names:tc:acal:1.0:environment:current-"
    date = ev(designator(current + "date", ENVIRONMENT, "date"), config=config)
    time = ev(designator(current + "time", ENVIRONMENT, "time"), config=config)
    date_time = ev(designator(current + "dateTime", ENVIRONMENT, "dateTime"), config=config)
    assert [v.lex for v in date.items] == ["2026-12-20+02:00"]
    assert [v.lex for v in time.items] == ["10:30:00+02:00"]
    assert [v.lex for v in date_time.items] == ["2026-12-20T10:30:00+02:00"]


def test_a_supplied_environment_value_is_used():
    current = "urn:oasis:names:tc:acal:1.0:environment:current-date"
    req = request(entity(ENVIRONMENT, attr(current, "2001-01-01Z", data_type="date")))
    result = ev(designator(current, ENVIRONMENT, "date"), req, Config(now="2026-12-20T10:30:00Z"))
    assert [v.lex for v in result.items] == ["2001-01-01Z"]


def test_environment_value_is_not_supplied_for_another_data_type():
    current = "urn:oasis:names:tc:acal:1.0:environment:current-date"
    assert bag_values(ev(designator(current, ENVIRONMENT, "string"))) == []


# --- Section 7.20 entity attribute designators ------------------------------------------------

def entity_designator(expression: dict, attribute_id: str = ROLE, **kwargs) -> dict:
    body = {"AttributeId": attribute_id, "Expression": expression}
    body.update(kwargs)
    return {"EntityAttributeDesignator": body}


def test_entity_attribute_designator_on_an_anyuri_emulates_an_attribute_designator():
    req = request(entity(RESOURCE, attr(ROLE, "owner")))
    result = ev(entity_designator(val(RESOURCE, "anyURI")), req)
    assert bag_values(result) == ["owner"]


def test_entity_attribute_designator_on_an_entity_value():
    entity_value = {"Value": {"DataType": dt("entity"), "Attribute": [
        {"AttributeId": ROLE, "Value": ["boss"]},
        {"AttributeId": "urn:example:age", "DataType": dt("integer"), "Value": [{"DataType": dt("integer"), "Value": "40"}]},
    ]}}
    assert bag_values(ev(entity_designator(entity_value))) == ["boss"]
    assert bag_values(ev(entity_designator(entity_value, "urn:example:age",
                                           DataType=dt("integer")))) == [40]


def test_entity_attribute_designator_missing_detail_has_no_category():
    entity_value = {"Value": {"DataType": dt("entity"), "Attribute": [
        {"AttributeId": "urn:example:other", "Value": ["x"]}]}}
    with pytest.raises(Indeterminate) as exc:
        ev(entity_designator(entity_value, MustBePresent=True))
    assert exc.value.status.code == MISSING
    assert exc.value.status.missing[0].category is None


def test_entity_attribute_designator_from_a_request_attribute_of_type_entity():
    req = request(entity(SUBJECT, {"AttributeId": "urn:example:manager",
                                   "DataType": dt("entity"),
                                   "Value": [{"Attribute": [{"AttributeId": ROLE, "Value": ["cto"]}]}]}))
    expr = entity_designator(apply("entity-one-and-only",
                                   designator("urn:example:manager", data_type="entity")))
    assert bag_values(ev(expr, req)) == ["cto"]


def test_entity_attribute_designator_needs_an_entity_or_anyuri():
    with pytest.raises(Indeterminate) as exc:
        ev(entity_designator(val("not typed")))
    assert exc.value.status.code == PROCESSING


# --- Annex C.2.6 for attribute values --------------------------------------------------------

def test_an_out_of_interval_attribute_value_is_indeterminate_only_when_required():
    config = Config(integer_interval=(-(2 ** 63), 2 ** 63 - 1))
    big = {"DataType": dt("integer"), "Value": str(2 ** 70)}
    req = request(entity(SUBJECT, attr("urn:example:big", big, data_type="integer"),
                         attr(ROLE, "a")))
    with pytest.raises(Indeterminate) as exc:
        ev(designator("urn:example:big", data_type="integer"), req, config)
    assert exc.value.status.code == PROCESSING
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-is-in", val("a"), designator(ROLE))))
    assert result_of(decide(req, p, config=config))["Decision"] == "Permit"
