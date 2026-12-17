"""The Cedar importer (optional): readers/cedar.py, an importer outside the XACML family and ACAL."""
from __future__ import annotations

import json

import warnings

from pathlib import Path

import pytest

from acal_core.readers import detect_format, detect_format_from_bytes, load, load_with_report

from acal_core.readers import CedarSyntaxError, CedarUnsupportedFeatureError  # noqa: E402

from acal_core.readers.cedar import load as load_cedar  # noqa: E402

from acal_core.readers import DEFAULT_ATTRIBUTE_ID_BASE  # noqa: E402

from acal_core.readers._attribute_ids import (  # noqa: E402
    qualify_attribute_ids,
    short_id_set_id,
)

from acal_core.readers.xacml import load as load_xacml
from .test_core import XACML3, _ATTR_SET, _designator_ids, _designators, _find_nulls, _policies


CEDAR = Path(__file__).parent / "fixtures" / "cedar"


try:
    import cedarpy as _cedarpy  # noqa: F401
    _HAS_CEDAR = True
except ImportError:  # pragma: no cover
    _HAS_CEDAR = False

cedar_required = pytest.mark.skipif(not _HAS_CEDAR, reason="cedarpy not installed")


@cedar_required
def _cedar_main(doc):
    """The active policy, whether emitted as a bare Policy (static-only) or as the
    entry-point of a Bundle (templates present)."""
    if "Policy" in doc:
        return doc["Policy"]
    bundle = doc["Bundle"]
    entry = bundle["PolicyReference"]["Id"]
    return next(p for p in bundle["Policy"] if p["PolicyId"] == entry)


def test_cedar_simple_permit():
    """A static-only Cedar file is a single top-level Policy — no Bundle, no pool."""
    doc = load_cedar(str(CEDAR / "simple-permit.cedar"))
    assert "Policy" in doc and "Bundle" not in doc
    main = _cedar_main(doc)
    assert main["CombiningAlgId"].endswith("deny-unless-permit")
    inner = main["CombinerInput"][0]["Policy"]
    assert inner["CombiningAlgId"].endswith("deny-overrides")
    assert inner["CombinerInput"][0]["Rule"]["Id"] == "allow-all"


@cedar_required
def test_cedar_combining_is_nested_deny_unless_permit_over_deny_overrides():
    """Cedar = some permit AND no forbid, else deny. The naive flat encoding would silently
    turn a forbid into a no-op; the nested one traces Cedar exactly."""
    main = _cedar_main(load_cedar(str(CEDAR / "forbid-overrides.cedar")))
    assert main["CombiningAlgId"].endswith("deny-unless-permit")
    inner = main["CombinerInput"][0]["Policy"]
    assert inner["CombiningAlgId"].endswith("deny-overrides")
    effects = [r["Rule"]["Effect"] for r in inner["CombinerInput"]]
    assert "Permit" in effects and "Deny" in effects


@cedar_required
def test_cedar_entity_scope_maps_to_reserved_attributes():
    doc = load_cedar(str(CEDAR / "entity-scope.cedar"))
    s = json.dumps(doc)
    assert "urn:cedar:1.0:entity-ancestors" in s  # `in`
    assert "urn:cedar:1.0:entity-uid" in s        # `==`
    assert "urn:cedar:1.0:entity-type" in s       # `is`


@cedar_required
def test_cedar_missing_attribute_is_fail_open_by_default():
    """Faithful to Cedar: a synthesized designator is MustBePresent: false (fail-open),
    verified against Cedar's own evaluator in the design phase."""
    doc = load_cedar(str(CEDAR / "entity-scope.cedar"))
    s = json.dumps(doc)
    assert '"MustBePresent": true' not in s
    assert '"MustBePresent": false' in s


@cedar_required
def test_cedar_fail_closed_hardens_presence():
    doc = load_cedar(str(CEDAR / "entity-scope.cedar"), fail_closed=True)
    s = json.dumps(doc)
    assert '"MustBePresent": false' not in s
    assert '"MustBePresent": true' in s


@cedar_required
def test_cedar_has_operand_stays_fail_open_even_when_fail_closed():
    """`has` asks 'is this attribute present?' — making its designator MustBePresent would
    turn the guard itself Indeterminate. It stays false even under fail_closed."""
    doc = load_cedar(str(CEDAR / "operators.cedar"), fail_closed=True)
    # locate the bag-size designator (the `has` translation) and confirm it is false
    found = _find_bagsize_designator(doc)
    assert found is not None, "expected a bag-size designator from `has`"
    assert found["MustBePresent"] is False


def _find_bagsize_designator(node):
    if isinstance(node, dict):
        apply = node.get("Apply")
        if apply and apply["FunctionId"].endswith("string-bag-size"):
            arg = apply["Argument"][0]
            return arg.get("AttributeDesignator")
        for v in node.values():
            r = _find_bagsize_designator(v)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _find_bagsize_designator(v)
            if r is not None:
                return r
    return None


@cedar_required
def test_cedar_like_glob_becomes_anchored_regex():
    doc = load_cedar(str(CEDAR / "operators.cedar"))
    s = json.dumps(doc)
    assert "string-regexp-match" in s
    assert "^dr_.*$" in s  # underscore stays literal; only * becomes .*


@cedar_required
def test_cedar_template_becomes_parameterized_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_cedar(str(CEDAR / "template.cedar"))
    tmpl = [p for p in doc["Bundle"]["Policy"] if "Parameter" in p]
    assert len(tmpl) == 1
    assert tmpl[0]["Parameter"] == [
        {"Name": "principal", "DataType": "urn:oasis:names:tc:acal:1.0:data-type:string"}]
    assert "VariableReference" in json.dumps(tmpl[0])


@cedar_required
def test_cedar_uninstantiated_template_warns_and_has_no_entry_point():
    """A template link is a runtime instantiation absent from policy text, so a template in a
    .cedar file is inert. It must be reported (not silently emitted as active) and the Bundle
    must have no decision entry point."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "template.cedar"))
    assert "PolicyReference" not in doc["Bundle"], "an uninstantiated template is not a root"
    assert any("uninstantiated" in str(w.message) for w in caught)


@cedar_required
def test_cedar_template_is_a_pool_entry_gated_by_an_explicit_entry_point():
    """With an active static policy present, the template sits inert in the definition pool and
    the active policy is named explicitly by Bundle.PolicyReference — no ambiguity about which
    policy decides, and the template participates only if referenced (which text links never do)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_cedar(str(CEDAR / "template-plus-static.cedar"))
    bundle = doc["Bundle"]
    assert bundle["PolicyReference"]["Id"] == "urn:cedar:policy:main"
    ids = [p["PolicyId"] for p in bundle["Policy"]]
    assert "urn:cedar:policy:main" in ids           # the active entry point
    assert any(i.startswith("urn:cedar:template:") for i in ids)  # inert pool entry
    # The entry point resolves to a real policy in the pool.
    assert _cedar_main(doc)["CombiningAlgId"].endswith("deny-unless-permit")


@cedar_required
def test_cedar_template_strict_errors():
    with pytest.raises(CedarUnsupportedFeatureError, match="uninstantiated"):
        load_cedar(str(CEDAR / "template.cedar"), strict=True)


@cedar_required
def test_cedar_scope_in_list_is_ored_across_entities():
    """`action in [Action::"A", Action::"B"]` used to crash with a raw KeyError (the reader
    only handled the single-entity form). It must be an OR over string-is-in per entity."""
    main = _cedar_main(load_cedar(str(CEDAR / "scope-in-list.cedar")))
    condition = main["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    action_check = condition["Apply"]["Argument"][0]
    assert action_check["Apply"]["FunctionId"].endswith(":or")
    checks = action_check["Apply"]["Argument"]
    assert len(checks) == 2
    values = {c["Apply"]["Argument"][0]["Value"] for c in checks}
    assert values == {'Action::"Read"', 'Action::"Write"'}
    for c in checks:
        assert c["Apply"]["FunctionId"].endswith(":string-is-in")
        ancestors = c["Apply"]["Argument"][1]["AttributeDesignator"]
        assert ancestors["AttributeId"] == "urn:cedar:1.0:entity-ancestors"


def _collect_is_in_leaves(node: dict) -> list[dict]:
    """Every membership check (`string-is-in`, or `string-at-least-one-member-of` when the
    target is itself an attribute and so a bag) anywhere under node, regardless of how `||`
    nests them (left-associative parsing means N ORed terms are a chain, not one flat Apply)."""
    apply = node.get("Apply")
    if apply is None:
        return []
    if apply["FunctionId"].endswith((":string-is-in", ":string-at-least-one-member-of")):
        return [apply]
    leaves: list[dict] = []
    for arg in apply["Argument"]:
        leaves.extend(_collect_is_in_leaves(arg))
    return leaves


@cedar_required
def test_cedar_expr_in_attribute_reuses_scope_in_translation():
    """`principal in resource.readers` (expression position) is exactly tinytodo's sharing
    model. The right operand's designator carries the referenced entity's UID, compared
    against the ancestors of the fixed request variable on the left."""
    doc = load_cedar(str(CEDAR / "expr-in.cedar"))
    main = _cedar_main(doc)
    condition = main["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    leaves = _collect_is_in_leaves(condition)
    assert len(leaves) == 5  # attr, literal-entity, 2 set-of-entities members, bare-Var

    for leaf in leaves:
        ancestors = leaf["Argument"][1]["AttributeDesignator"]
        assert ancestors["Category"].endswith("access-subject")
        assert ancestors["AttributeId"] == "urn:cedar:1.0:entity-ancestors"

    targets = [leaf["Argument"][0] for leaf in leaves]
    literal_values = {t["Value"] for t in targets if "Value" in t}
    assert literal_values == {'Team::"admins"', 'Team::"a"', 'Team::"b"'}

    designator_targets = [t["AttributeDesignator"] for t in targets if "AttributeDesignator" in t]
    attr_target = next(d for d in designator_targets if d["AttributeId"] == "readers")
    assert attr_target["Category"].endswith(":resource")
    var_target = next(d for d in designator_targets if d["AttributeId"] == "urn:cedar:1.0:entity-uid")
    assert var_target["Category"].endswith(":resource")


@cedar_required
def test_cedar_expr_in_invalid_left_operand_raises():
    """entity-ancestors is only populated for principal/action/resource themselves; `in` on
    an attribute-reached entity (resource.owner in ...) has no ACAL mapping."""
    with pytest.raises(CedarUnsupportedFeatureError, match="entity-ancestors"):
        load_cedar(str(CEDAR / "expr-in-invalid-left.cedar"))


@cedar_required
def test_cedar_expr_is_bare_and_combined_with_in():
    """`resource is List` (tinytodo's templated policy set) and the combined `is ... in ...`
    form both translate via the same entity-type / entity-ancestors designators as scope."""
    doc = load_cedar(str(CEDAR / "expr-is.cedar"))
    main = _cedar_main(doc)
    inner_rules = main["CombinerInput"][0]["Policy"]["CombinerInput"]
    bare_condition = inner_rules[0]["Rule"]["Condition"]
    is_check = bare_condition["Apply"]["Argument"][0]
    assert is_check["Apply"]["FunctionId"].endswith(":string-is-in")
    assert is_check["Apply"]["Argument"][0]["Value"] == "List"
    assert is_check["Apply"]["Argument"][1]["AttributeDesignator"]["AttributeId"] == "urn:cedar:1.0:entity-type"

    combined_condition = inner_rules[1]["Rule"]["Condition"]
    assert combined_condition["Apply"]["FunctionId"].endswith(":and")
    type_check, in_check = combined_condition["Apply"]["Argument"]
    assert type_check["Apply"]["FunctionId"].endswith(":string-is-in")
    assert in_check["Apply"]["FunctionId"].endswith(":string-is-in")
    assert in_check["Apply"]["Argument"][0]["Value"] == 'Application::"Demo"'


@cedar_required
def test_cedar_expr_is_invalid_left_operand_raises():
    with pytest.raises(CedarUnsupportedFeatureError, match="entity-type"):
        load_cedar(str(CEDAR / "expr-is-invalid-left.cedar"))


@cedar_required
def test_cedar_attr_chain_flattens_to_compound_attribute_id():
    """`a.b.c` (and bracket-index `a["k"]`, identical EST shape) flattens into one compound
    dotted AttributeId, so sales_orgs/streaming_service-style multi-level access converts
    instead of hard-erroring as 'record traversal has no ACAL mapping'."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "attr-chain.cedar"))
    assert any("compound AttributeId" in str(w.message) for w in caught)

    inner_rule = _cedar_main(doc)["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]
    s = json.dumps(inner_rule)
    assert '"AttributeId": "subscription.tier"' in s
    assert '"AttributeId": "roles.admin.enabled"' in s  # chained `has`
    assert '"AttributeId": "owner.team"' in s            # chain used as an `in` target


@cedar_required
def test_cedar_attr_chain_warns_once_per_document():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        load_cedar(str(CEDAR / "attr-chain.cedar"))
    chain_warnings = [w for w in caught if "compound AttributeId" in str(w.message)]
    assert len(chain_warnings) == 1  # three chains in the fixture, one warning


@cedar_required
def test_cedar_expr_value_entity_literal_renders_canonical_string():
    """A literal entity used as an ordinary `==` operand (not a scope/in/is target) must
    render to Cedar's "Type::\"id\"" string, not pass through cedarpy's raw {"__entity": ...}
    dict — which is not a scalar and would fail ACAL's own schema."""
    doc = load_cedar(str(CEDAR / "expr-value-entity-literal.cedar"))
    s = json.dumps(doc)
    assert '"Value": "Job::\\"internal\\""' in s
    assert "__entity" not in s


@cedar_required
def test_cedar_decimal_is_approximate_and_warns():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "decimal-approximate.cedar"))
    assert "double-greater-than" in json.dumps(doc)
    assert any("approximate" in str(w.message) for w in caught)


@cedar_required
def test_cedar_decimal_raises_under_strict():
    with pytest.raises(CedarUnsupportedFeatureError, match="approximate"):
        load_cedar(str(CEDAR / "decimal-approximate.cedar"), strict=True)


@cedar_required
def test_cedar_non_id_annotation_warns():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        load_cedar(str(CEDAR / "extra-annotation.cedar"))
    assert any("@department" in str(w.message) for w in caught)


@cedar_required
def test_cedar_ipaddr_hard_errors_naming_the_fix():
    with pytest.raises(CedarUnsupportedFeatureError):
        load_cedar(str(CEDAR / "ipaddr-unmapped.cedar"))


@cedar_required
def test_cedar_nonboolean_conditional_hard_errors():
    with pytest.raises(CedarUnsupportedFeatureError, match="if-then-else"):
        load_cedar(str(CEDAR / "conditional-nonbool.cedar"))


@cedar_required
def test_cedar_syntax_error_is_distinct_type():
    with pytest.raises(CedarSyntaxError):
        load_cedar(str(CEDAR / "malformed.cedar"))


@cedar_required
@pytest.mark.parametrize("fixture", [
    "simple-permit", "entity-scope", "forbid-overrides", "operators",
    "template", "template-plus-static", "decimal-approximate", "extra-annotation",
])
def test_cedar_fixtures_convert_without_nulls(fixture):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_cedar(str(CEDAR / f"{fixture}.cedar"))
    assert _find_nulls(doc) == []


@cedar_required
def test_cedar_dialect_and_matrix_registered():
    from acal_core.languages import get_dialect, unexportable_features
    d = get_dialect("cedar")
    assert d.native is False
    assert d.capabilities == "cedar.yaml"
    gaps = unexportable_features("cedar")
    assert "NoticeExpression" in gaps  # Cedar has no obligation model


@cedar_required
def test_cedar_duplicate_annotation_id_is_disambiguated():
    """Cedar @id is not unique across policies; ACAL rule ids must be unique within a policy.
    A collision is renamed (with a legal separator) and reported, not silently emitted."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "duplicate-id.cedar"))
    inner = _cedar_main(doc)["CombinerInput"][0]["Policy"]
    ids = [r["Rule"]["Id"] for r in inner["CombinerInput"]]
    assert len(ids) == len(set(ids)), f"rule ids not unique: {ids}"
    assert any("unique" in str(w.message) for w in caught)


@cedar_required
def test_cedar_integer_operators_are_typed_not_string():
    """Literals and homogeneous sets carry type in the EST; the reader must use it rather than
    defaulting every membership/equality/bag to string."""
    doc = load_cedar(str(CEDAR / "typed-operators.cedar"))
    s = json.dumps(doc)
    # `==` against an attribute is bridged to integer-is-in (the attribute is a bag).
    for fn in ("integer-is-in", "integer-subset", "integer-bag"):
        assert f"function:{fn}" in s, f"expected {fn}"
    assert "function:string-equal" not in s
    assert "function:string-is-in" not in s


@cedar_required
def test_cedar_equality_infers_type_from_either_side():
    from acal_core.readers.cedar import _type_prefix
    lit = {"Value": 5}
    attr = {".": {"left": {"Var": "principal"}, "attr": "age"}}
    assert _type_prefix(lit, attr) == "integer"   # literal on the right of ==
    assert _type_prefix(attr, lit) == "integer"   # literal on the left
    assert _type_prefix(attr, attr) == "string"   # neither knowable → documented default


@cedar_required
def test_cedar_typed_operators_convert_and_validate(tmp_path):
    doc = load_cedar(str(CEDAR / "typed-operators.cedar"))
    assert _find_nulls(doc) == []


@cedar_required
def test_cedar_datamap_rejects_ambiguous_function_names(monkeypatch):
    """Two datatypes claiming the same Cedar method name is unresolvable (the EST carries no
    type at the call site); the reader must fail loudly at construction, not mis-map silently."""
    import acal_core.readers.cedar as cedar_mod
    bad = {
        "decimal": {"acal_type": "{double}", "fidelity": "approximate",
                    "functions": {"lessThan": "{double-less-than}"}},
        "datetime": {"acal_type": "{dateTime}", "fidelity": "exact",
                     "functions": {"lessThan": "{dateTime-less-than}"}},
    }
    monkeypatch.setattr(cedar_mod, "_load_datamap", lambda: bad)
    with pytest.raises(CedarUnsupportedFeatureError, match="both"):
        cedar_mod._Converter()


@cedar_required
def test_cedar_invalid_annotation_id_is_sanitized_and_reported():
    """Cedar @id is arbitrary text; an ACAL Rule Id is LocalIdentifierType. An @id with illegal
    characters is coerced to a legal id (and reported), not emitted as an invalid document."""
    from acal_core.readers._local_ids import LOCAL_ID_RE
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "invalid-id.cedar"))
    rid = _cedar_main(doc)["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]["Id"]
    assert LOCAL_ID_RE.match(rid), f"emitted an illegal Rule Id: {rid!r}"
    assert ":" not in rid
    assert any("not a valid ACAL identifier" in str(w.message) for w in caught)


@cedar_required
def test_cedar_attribute_names_get_the_base_as_a_short_identifier():
    doc, report = load_with_report(str(CEDAR / "attr-chain.cedar"), "cedar")
    bundle = doc["Bundle"]
    assert bundle["ShortIdSet"] == [{"Id": _ATTR_SET, "ShortId": [
        {"Name": "attr", "Value": DEFAULT_ATTRIBUTE_ID_BASE}]}]
    ids = _designator_ids(doc)
    assert "{attr}subscription.tier" in ids
    # The reader made these ids up, so the mapping is published but is not a loss.
    assert report.attribute_ids["subscription.tier"] == (
        DEFAULT_ATTRIBUTE_ID_BASE + "subscription.tier")
    assert not any("qualified" in n.message for n in report.notes)


@cedar_required
def test_cedar_generated_ids_do_not_trip_strict():
    load(str(CEDAR / "simple-permit.cedar"), "cedar", strict=True)


def test_a_long_leading_comment_does_not_make_cedar_yaml(tmp_path):
    """YACAL is only the sniffer's fallback: past 256 bytes of comment it sees nothing, and
    the .cedar extension decides."""
    from acal_core.readers import detect_format

    path = tmp_path / "commented.cedar"
    path.write_text("// " + "x" * 300 + "\npermit (principal, action, resource);\n", encoding="utf-8")
    assert detect_format(str(path)) == "cedar"


@cedar_required
def test_every_policy_that_uses_attr_references_the_set_and_no_other_does():
    """References are not inherited: each scope object that uses the name needs its own."""
    doc = load(str(CEDAR / "forbid-overrides.cedar"), "cedar")
    def without_nested_scopes(node):
        if isinstance(node, dict):
            return {k: without_nested_scopes(v) for k, v in node.items()
                    if k not in ("Policy", "SharedVariableDefinition")}
        if isinstance(node, list):
            return [without_nested_scopes(i) for i in node]
        return node

    checked = 0
    for policy in _policies(doc):
        uses = "{attr}" in json.dumps(without_nested_scopes(policy))
        checked += uses
        refs = policy.get("ShortIdSetReference", [])
        assert (_ATTR_SET in refs) == uses, policy.get("PolicyId")
    assert checked, "the fixture must exercise at least one policy that uses attr"


@cedar_required
def test_cedar_reader_states_mustbepresent_on_every_designator():
    """presence-semantics-must-be-explicit: no designator without a MustBePresent key."""
    for d in _designators(load_cedar(str(CEDAR / "entity-scope.cedar"))):
        assert "MustBePresent" in d, f"silent presence default: {d}"


def test_cedar_has_no_xpath_selector():
    from acal_core import export_gaps
    doc = load_xacml(str(XACML3 / "xpath-selector.xml"))
    assert "XPathAttributeSelector" in export_gaps(doc, "cedar")
