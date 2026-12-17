"""The ALFA importer (optional): readers/alfa.py, an importer outside the XACML family and ACAL."""
from __future__ import annotations

import json

import warnings

from pathlib import Path

import pytest

# The ALFA importer's parser is the `alfa` extra (in `dev` too); CI checks it is installed.
pytest.importorskip("lark")

from acal_core.readers import detect_format, detect_format_from_bytes, load, load_with_report

from acal_core.readers.alfa import load as load_alfa, ALFAUnsupportedFeatureError, ALFASyntaxError

from acal_core.readers import DEFAULT_POLICY_ID_BASE  # noqa: E402

from acal_core.readers.xacml import load as load_xacml
from acal_core.readers import DEFAULT_ATTRIBUTE_ID_BASE
from .test_core import XACML4, _designator_ids, _designators


ALFA = Path(__file__).parent / "fixtures" / "alfa"


def test_alfa_simple_permit_policy_id():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    assert "Policy" in doc
    assert doc["Policy"]["PolicyId"] == "com.example.SimplePermit"


def test_alfa_simple_permit_combining_algo():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    assert doc["Policy"]["CombiningAlgId"] == \
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"


def test_alfa_simple_permit_rule_effect():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    assert rule["Effect"] == "Permit"


def test_alfa_condition_expression_maps_to_apply():
    doc = load_alfa(str(ALFA / "condition.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    cond = rule["Condition"]
    assert "Apply" in cond
    # A designator yields a bag, so equality bridges through string-is-in(value, bag)
    # rather than applying string-equal to a bag directly.
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"


def test_alfa_condition_canonical_attr_designator():
    doc = load_alfa(str(ALFA / "condition.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    desig = _designator_list(rule["Condition"])[0]
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    assert desig["AttributeId"] == "role"


def test_alfa_obligation_urn_resolved():
    doc = load_alfa(str(ALFA / "obligation.alfa"))
    notices = doc["Policy"]["NoticeExpression"]
    obls = [n for n in notices if n.get("IsObligation")]
    assert len(obls) == 1
    assert obls[0]["Id"] == "urn:example:obligation:audit-log"
    assert obls[0]["AppliesTo"] == "Permit"


def test_alfa_advice_urn_resolved():
    doc = load_alfa(str(ALFA / "obligation.alfa"))
    notices = doc["Policy"]["NoticeExpression"]
    advice = [n for n in notices if not n.get("IsObligation")]
    assert len(advice) == 1
    assert advice[0]["Id"] == "urn:example:advice:log-hint"
    assert advice[0]["AppliesTo"] == "Deny"


def test_alfa_attribute_shorthand_resolves_category():
    doc = load_alfa(
        str(ALFA / "shorthand-policy.alfa"),
        include=[str(ALFA / "acal-attributes.alfa")],
    )
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    user_desig = _designator_list(rule["Condition"])[0]
    assert user_desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    assert user_desig["AttributeId"] == "urn:example:attribute:user-id"


def test_alfa_attribute_shorthand_datatype_propagated():
    """A declared `type = string` is carried by the schema default, not restated.

    ALFA's short name is normalized to an ACAL data-type URN on the way out, and the
    default (string) is dropped rather than spelled out — same rule the XACML reader's
    optional_datatype() applies, and the convention in test_attribute_omits_datatype.
    """
    doc = load_alfa(
        str(ALFA / "shorthand-policy.alfa"),
        include=[str(ALFA / "acal-attributes.alfa")],
    )
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    user_desig = _designator_list(rule["Condition"])[0]
    assert "DataType" not in user_desig


def test_alfa_unresolvable_without_include_raises():
    """Omitting the registry that declares an attribute is a hard error, not a warning.

    This previously warned and emitted a designator with Category: "" — which the ACAL
    schema rejects outright (Category is required, minLength 1), so the "lenient" path
    produced a document that could not be validated or evaluated. Per ADR-0002 there is
    nothing useful to degrade to, so it raises regardless of strict.
    """
    with pytest.raises(ALFAUnsupportedFeatureError, match="could not be resolved"):
        load_alfa(str(ALFA / "shorthand-policy.alfa"))


def test_alfa_variable_declaration_and_reference():
    doc = load_alfa(str(ALFA / "variable.alfa"))
    policy = doc["Policy"]
    var_defs = policy.get("VariableDefinition", [])
    assert len(var_defs) == 1
    vd = var_defs[0]
    assert vd["VariableId"] == "com.example.myRole"
    rule = policy["CombinerInput"][0]["Rule"]
    # The variable holds a designator, so a bag: `variable(myRole) == "admin"` is membership,
    # bridged exactly as the designator itself would be.
    cond = rule["Condition"]["Apply"]
    assert cond["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    single, bag = cond["Argument"]
    assert single == {"Value": "admin"}
    assert bag == {"VariableReference": {"VariableId": "com.example.myRole"}}


def _alfa_text(tmp_path, body):
    path = tmp_path / "p.alfa"
    path.write_text("namespace com.example {\n  policy P apply denyOverrides {\n"
                    + body + "\n  }\n}\n", encoding="utf-8")
    return load_alfa(str(path))


def test_alfa_named_call_reduces_a_bag_by_the_function_signature(tmp_path):
    """Every function taking single values reduces a bag argument, not only the comparisons
    a hand-kept list once named: string-starts-with was passed a bag before. ALFA writes the
    prefix first (XACML's order); ACAL takes the string first, so the reader swaps them."""
    doc = _alfa_text(tmp_path, """    rule R {
      permit
      condition stringStartsWith("adm", Attributes.subject.role)
    }""")
    first, second = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"]
    assert first["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-one-and-only"
    assert "AttributeDesignator" in first["Apply"]["Argument"][0]
    assert second == {"Value": "adm"}


def test_alfa_named_call_reduces_a_bag_held_in_a_variable(tmp_path):
    doc = _alfa_text(tmp_path, """    var r = Attributes.subject.role;
    rule R {
      permit
      condition stringStartsWith("adm", variable(r))
    }""")
    first, _ = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"]
    assert first["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-one-and-only"
    assert first["Apply"]["Argument"] == [{"VariableReference": {"VariableId": "com.example.r"}}]


_SINGLE_VALUE_COMPARISONS = tuple(
    f"urn:oasis:names:tc:acal:1.0:function:{t}-{suffix}"
    for t in ("string", "boolean", "integer", "double", "date", "dateTime", "time")
    for suffix in ("equal", "greater-than", "less-than",
                   "greater-than-or-equal", "less-than-or-equal")
)


def _bag_reaches_single_value_function(node, out):
    """Record any single-value comparison applied directly to a bag-valued operand."""
    if isinstance(node, dict):
        apply_ = node.get("Apply")
        if isinstance(apply_, dict) and apply_.get("FunctionId") in _SINGLE_VALUE_COMPARISONS:
            for arg in apply_.get("Argument", []):
                if isinstance(arg, dict) and "AttributeDesignator" in arg:
                    out.append((apply_["FunctionId"], arg["AttributeDesignator"]["AttributeId"]))
        for value in node.values():
            _bag_reaches_single_value_function(value, out)
    elif isinstance(node, list):
        for item in node:
            _bag_reaches_single_value_function(item, out)


def test_alfa_no_bag_is_passed_to_a_single_value_function():
    """An attribute designator yields a bag; typed comparisons take single values.

    Passing one straight into the other is a type error the ACAL schema does not catch —
    `yacal-validate` reports 38/38 on such a document because bag-ness is a function
    argument question, not a structural one. So it is asserted here instead. Comparisons
    must bridge via `<type>-is-in` or `any-of-any`, or reduce with `<type>-one-and-only`.
    """
    for name in ("typed-comparison.alfa", "condition.alfa", "healthcare.alfa",
                 "banking.alfa", "api.alfa", "aerospace.alfa", "portal.alfa"):
        try:
            doc = load_alfa(str(ALFA / name), include=_AX_INCLUDES)
        except ValueError:
            continue
        offenders = []
        _bag_reaches_single_value_function(doc, offenders)
        assert not offenders, f"{name}: bag passed to a single-value function: {offenders}"


def test_alfa_equality_against_a_bag_uses_is_in():
    """`attr == literal` becomes `<type>-is-in(literal, attr)` — membership, two arguments.

    Equivalent to what XACML expressed with `<Match>`, whose bag semantics were implicit in
    the element. ACAL replaced that machinery with plain boolean expressions, so the bridge
    has to be written out.
    """
    doc = load_alfa(str(ALFA / "condition.alfa"))
    cond = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    single, bag = cond["Apply"]["Argument"]
    assert "Value" in single
    assert "AttributeDesignator" in bag


def _applications_of(node, fn_suffix):
    """Every Apply whose FunctionId ends with `fn_suffix`."""
    out = []

    def walk(n):
        if isinstance(n, dict):
            apply_ = n.get("Apply")
            if isinstance(apply_, dict) and apply_.get("FunctionId", "").endswith(fn_suffix):
                out.append(apply_)
            for value in n.values():
                walk(value)
        elif isinstance(n, list):
            for item in n:
                walk(item)

    walk(node)
    return out


def test_alfa_bag_to_bag_comparison_uses_any_of_any():
    """Two designators compared to each other need the cross-product form.

    `<type>-is-in` cannot express it — its first argument must be a single value. Exercised
    by api.alfa's `user.clearance < record.classification`, both integer designators.
    """
    doc = _ax_load("api.alfa")
    lifted = _applications_of(doc, ":any-of-any")
    assert lifted, "expected a bag-to-bag comparison to lift through any-of-any"

    fn, left, right = lifted[0]["Argument"]
    assert fn == {"Function": {"Id": "urn:oasis:names:tc:acal:1.0:function:integer-less-than"}}
    assert left["AttributeDesignator"]["AttributeId"].endswith("user.clearance")
    assert right["AttributeDesignator"]["AttributeId"].endswith("record.classification")


def test_alfa_explicit_one_and_only_needs_no_bridge():
    """A source that reduces the bag itself is left alone.

    healthcare.alfa writes `stringOneAndOnly(a) == stringOneAndOnly(b)`, which yields single
    values on both sides — bridging it again would be wrong, not merely redundant.
    """
    doc = _ax_load("healthcare.alfa")
    equals = _applications_of(doc, ":string-equal")
    assert equals, "expected the explicit one-and-only comparison to stay a direct string-equal"
    for apply_ in equals:
        for arg in apply_["Argument"]:
            assert "AttributeDesignator" not in arg, "a reduced operand must not be a raw bag"


def test_alfa_datatype_normalized_to_acal_urn():
    """A non-default ALFA type name becomes an ACAL data-type URN, not a bare short name.

    The reader previously emitted the raw ALFA token (`boolean`), leaving a document that
    mixed a full URN for FunctionId with an unanchored short name for DataType.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "BooleanEquality")["Condition"]
    assert _designator_list(cond)[0]["DataType"] == "urn:oasis:names:tc:acal:1.0:data-type:boolean"

    cond = _rule_by_id(doc, "DoubleOrdering")["Condition"]
    assert _designator_list(cond)[0]["DataType"] == "urn:oasis:names:tc:acal:1.0:data-type:double"


def test_alfa_default_datatype_is_dropped_not_restated():
    """string is the schema default, so it is omitted rather than spelled out."""
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "StringInequality")["Condition"]
    assert "DataType" not in _designator_list(cond)[0]


def test_alfa_no_bare_short_name_datatype_survives():
    """No emitted DataType may be a bare short name — every one is a URN or absent.

    Guards the inconsistency this fixed: a full URN for FunctionId alongside an
    unanchored `string`/`boolean` for DataType in the same expression. `xpath` is the one
    permitted exception: it has no ACAL equivalent and is reported at declaration time.
    """
    for name in ("typed-comparison.alfa", "date-comparison.alfa", "bag-attribute.alfa",
                 "aerospace.alfa", "banking.alfa", "healthcare.alfa"):
        try:
            doc = load_alfa(str(ALFA / name), include=_AX_INCLUDES)
        except ValueError:
            continue
        found = []
        _collect_datatypes(doc, found)
        bare = [d for d in found if ":" not in d and d != "xpath"]
        assert not bare, f"{name}: emitted bare short-name DataType(s) {sorted(set(bare))}"


def _collect_datatypes(node, out):
    if isinstance(node, dict):
        dtype = node.get("DataType")
        if isinstance(dtype, str):
            out.append(dtype)
        for value in node.values():
            _collect_datatypes(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_datatypes(item, out)


def test_alfa_datatype_normalization_preserves_typed_comparison():
    """Normalized DataTypes and datatype-selected functions must coexist on one document.

    The two features are coupled: `_operand_datatype` matches ALFA short names, so
    normalization has to happen after the transformer rather than inside
    `_resolve_attr_path`. Emitting URNs at the designator instead would make every lookup
    miss and silently fall back to string-equal — the typed-comparison tests above are what
    catch that. This one pins that both results appear together, which is the symptom a
    reader of the output would notice.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    # The datatype still drives the function choice through the bag-bridging wrapper.
    assert _rule_by_id(doc, "BooleanEquality")["Condition"]["Apply"]["FunctionId"] == \
        "urn:oasis:names:tc:acal:1.0:function:boolean-is-in"
    ordering = _rule_by_id(doc, "DoubleOrdering")["Condition"]["Apply"]["Argument"][0]
    assert ordering["Function"]["Id"] == \
        "urn:oasis:names:tc:acal:1.0:function:double-greater-than-or-equal"


def _designator_list(node):
    """Every AttributeDesignator under `node`, in document order.

    Tests locate designators structurally rather than by argument index: a comparison
    against a designator is wrapped to bridge bag-to-single-value (`<type>-is-in`,
    `any-of-any`), so a designator's position depends on the bridging shape rather than on
    anything in the source. Wraps the `_designators` generator defined further down.
    """
    return list(_designators(node))


def _rule_by_id(doc, suffix):
    for entry in doc["Policy"]["CombinerInput"]:
        if entry.get("Rule", {}).get("Id", "").endswith(suffix):
            return entry["Rule"]
    raise AssertionError(f"no rule ending {suffix!r}")


def test_alfa_infix_equality_uses_the_operand_datatype():
    """`active == true` on a boolean attribute is boolean-equal, not string-equal.

    ACAL comparison functions are per-datatype; there is no generic equality. Compiling a
    boolean comparison as string-equal is a different predicate, so this changes the
    decision rather than merely the spelling.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "BooleanEquality")["Condition"]
    # boolean, not string — and bridged, because the designator yields a bag.
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:boolean-is-in"
    single, bag = cond["Apply"]["Argument"]
    assert single == {"Value": True}, "<type>-is-in takes the single value first"
    assert "AttributeDesignator" in bag, "<type>-is-in takes the bag second"


def test_alfa_infix_ordering_uses_the_operand_datatype():
    """`score >= 4.5` on a double attribute is double-*, not the integer default.

    Ordering against a bag lifts through any-of-any rather than `<type>-is-in`, which is
    membership and only meaningful for equality. Operand order must survive the lift, or
    the comparison silently inverts.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "DoubleOrdering")["Condition"]
    apply_ = cond["Apply"]
    assert apply_["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:any-of-any"
    fn, left, right = apply_["Argument"]
    assert fn == {"Function": {
        "Id": "urn:oasis:names:tc:acal:1.0:function:double-greater-than-or-equal"
    }}
    assert "AttributeDesignator" in left, "score must stay the left operand of >="
    assert right == {"Value": 4.5}


def test_alfa_infix_not_equal_becomes_not_of_equal():
    """ACAL defines no *-not-equal function, so `!=` must be not(<type>-equal(...)).

    The reader previously emitted `string-not-equal`, a URN ACAL does not define at all.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "StringInequality")["Condition"]
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:not"
    inner = cond["Apply"]["Argument"][0]
    # Negation wraps the bridged form: "no member of the bag equals draft".
    assert inner["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"


def test_alfa_no_reader_emits_a_nonexistent_not_equal_function(tmp_path):
    """No ALFA fixture may produce a *-not-equal URN, since ACAL defines none."""
    for name in ("typed-comparison.alfa", "condition.alfa", "aerospace.alfa"):
        try:
            doc = load_alfa(str(ALFA / name), include=_AX_INCLUDES)
        except ValueError:
            continue
        assert "not-equal" not in json.dumps(doc), f"{name} emitted a *-not-equal function"


def test_alfa_ordering_on_an_unordered_datatype_raises(tmp_path):
    """ACAL defines no boolean ordering, so `boolean > boolean` cannot be represented.

    Raises rather than falling back to an integer or string ordering function, which would
    compare something other than what the source asked for.
    """
    bad = (ALFA / "typed-comparison.alfa").read_text().replace(
        "condition active == true", "condition active > true"
    )
    target = tmp_path / "bad-ordering.alfa"
    target.write_text(bad)
    with pytest.raises(ALFAUnsupportedFeatureError, match="no '>' comparison"):
        load_alfa(str(target))


def test_alfa_partially_qualified_attribute_reference_resolves():
    """`user.role` must resolve to `axiomatics.demo.user.role` declared in an include.

    Real ALFA policies reference attributes relative to the enclosing namespace, so the
    reference is neither the bare local name (`role`) nor the full qualified name. This was
    the actual cause of the "unresolvable attribute" warnings on four Axiomatics fixtures —
    the attributes were declared in the include chain the whole time.
    """
    doc = _ax_load("healthcare.alfa", strict=True)
    ids = []
    _collect_designator_ids(doc, ids)
    assert "axiomatics.demo.user.role" in ids
    assert "axiomatics.demo.medicalrecord.patientId" in ids
    assert all(i for i in ids), "no designator may carry an empty AttributeId"


def test_alfa_no_designator_has_an_empty_category():
    """Category is required and minLength 1 — an empty one is schema-invalid.

    Guards the specific shape the old unresolvable-attribute fallback produced.
    """
    for name in ("healthcare.alfa", "banking.alfa", "api.alfa", "online_trial_tutorial.alfa"):
        doc = _ax_load(name)
        cats = []
        _collect_designator_categories(doc, cats)
        assert cats, f"{name}: expected at least one designator"
        assert all(cats), f"{name}: emitted a designator with an empty Category"


def _collect_designator_ids(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "AttributeDesignator" and isinstance(value, dict):
                out.append(value.get("AttributeId"))
            _collect_designator_ids(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_designator_ids(item, out)


def _collect_designator_categories(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "AttributeDesignator" and isinstance(value, dict):
                out.append(value.get("Category"))
            _collect_designator_categories(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_designator_categories(item, out)


def test_alfa_namespace_qualified_attribute_reference_resolves():
    """A reference like `resource.kind` must resolve even though the attribute's
    declared local name is just `kind` — matching by the declaration's own
    namespace-qualified name, not only a bare first-segment local-name match."""
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "namespace-qualified-attribute.alfa"), strict=True)
    assert not w
    # A rule-level `target clause` lands in Condition: ACAL RuleType has no Target.
    cond = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    desig = _designator_list(cond)[0]
    assert desig["AttributeId"] == "resource.kind"
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:attribute-category:resource"


def test_alfa_policy_id_uses_own_enclosing_namespace():
    """Each policy/policyset/rule must be prefixed by the namespace that actually
    encloses it, not a single namespace picked once for the whole file — and a
    PolicyReference must still resolve to the id its target actually got."""
    doc = load_alfa(str(ALFA / "multi-namespace-policyset.alfa"))
    bundle = doc["Bundle"]["Policy"]
    top = next(p for p in bundle if p["PolicyId"] == "access.Top")
    policy_a = next(p for p in bundle if p["PolicyId"] == "healthcare.A")
    assert top["CombinerInput"][0]["PolicyReference"]["Id"] == policy_a["PolicyId"]
    assert policy_a["CombinerInput"][0]["Rule"]["Id"] == "healthcare.R1"


def test_alfa_policy_reference_shape_and_version():
    """CombinerInputTypeTree requires {"PolicyReference": {"Id": ...}}, and
    PolicyType requires Version — the reader must emit both."""
    doc = load_alfa(str(ALFA / "multi-namespace-policyset.alfa"))
    for policy in doc["Bundle"]["Policy"]:
        assert policy["Version"] == "1.0"
    top = next(p for p in doc["Bundle"]["Policy"] if p["PolicyId"] == "access.Top")
    ref = top["CombinerInput"][0]
    assert "PolicyReference" in ref
    assert "PolicyRef" not in ref
    assert ref["PolicyReference"]["Id"] == "healthcare.A"


def test_alfa_anonymous_rule_gets_synthesized_id():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    assert rule["Id"] == "com.example.AllowAll"


def test_alfa_error_types_inherit_value_error():
    assert issubclass(ALFASyntaxError, ValueError)
    assert issubclass(ALFAUnsupportedFeatureError, ValueError)


def test_alfa_custom_combining_algo_warns():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "custom-combining-algo.alfa"))
    assert any("myCustomAlgorithm" in str(x.message) for x in w), \
        f"Expected warning about custom algo, got: {[str(x.message) for x in w]}"
    assert doc["Policy"]["CombiningAlgId"] == "urn:custom:combining-algorithm:myCustomAlgorithm"


def test_alfa_custom_combining_algo_strict_raises():
    with pytest.raises(ALFAUnsupportedFeatureError, match="myCustomAlgorithm"):
        load_alfa(str(ALFA / "custom-combining-algo.alfa"), strict=True)


@pytest.mark.parametrize("strict", [False, True], ids=["no-strict", "strict"])
def test_alfa_unresolvable_attr_raises_either_way(strict):
    """An undeclared attribute raises whether or not --strict is set.

    Unlike the warning-eligible constructs around it (a custom combining algorithm, an
    unknown function), an unresolvable attribute has no representable fallback: the
    designator needs a Category, and there is none to supply.
    """
    with pytest.raises(ALFAUnsupportedFeatureError, match="unknownCategory.attr"):
        load_alfa(str(ALFA / "unresolvable-attr.alfa"), strict=strict)


def test_alfa_unknown_function_warns():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "unknown-function.alfa"))
    assert any("myCustomFunc" in str(x.message) for x in w)
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    fn_id = rule["Condition"]["Apply"]["FunctionId"]
    assert fn_id == "urn:custom:function:myCustomFunc"


def test_alfa_unknown_function_strict_raises():
    with pytest.raises(ALFAUnsupportedFeatureError, match="myCustomFunc"):
        load_alfa(str(ALFA / "unknown-function.alfa"), strict=True)


def test_alfa_detected_by_content_sniff(tmp_path):
    f = tmp_path / "policy.txt"
    f.write_text("namespace com.example {\n  policy P apply denyOverrides {}\n}\n")
    assert detect_format(str(f)) == "alfa"


def test_alfa_not_confused_with_yacal_namespace_key(tmp_path):
    assert detect_format_from_bytes(b"namespace: foo\nPolicy:\n") == "yacal"


def test_alfa_detected_by_extension(tmp_path):
    f = tmp_path / "policy.alfa"
    f.write_text("")
    assert detect_format(str(f)) == "alfa"


def test_alfa_comment_stripped_before_sniff():
    chunk = b"// copyright notice\nnamespace com.example {"
    assert detect_format_from_bytes(chunk) == "alfa"


_AX_INCLUDES = [
    str(ALFA / "system.alfa"),
    str(ALFA / "standard-attributes.alfa"),
    str(ALFA / "adaf_standard_attributes.alfa"),
    str(ALFA / "demo-attributes.alfa"),
]


def _ax_load(filename: str, **kwargs):
    return load_alfa(str(ALFA / filename), include=_AX_INCLUDES, **kwargs)


_DECLARATION_LIBRARIES = (
    "system.alfa", "standard-attributes.alfa", "adaf_standard_attributes.alfa",
    "demo-attributes.alfa", "acal-attributes.alfa",
)


@pytest.mark.parametrize("name", _DECLARATION_LIBRARIES)
def test_alfa_declaration_library_parses_cleanly_as_an_include(name):
    """Valid ALFA whose declarations an --include reads with no warning."""
    from acal_core.readers._alfa_parser import _PARSER, _collect_symbols

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        _collect_symbols(_PARSER.parse((ALFA / name).read_text(encoding="utf-8")), strict=True)
    assert len(w) == 0


@pytest.mark.parametrize("name", _DECLARATION_LIBRARIES)
def test_alfa_declaration_library_is_refused_as_a_policy(name):
    """No policy means no ACAL document: `{}` is neither a Policy nor a Bundle."""
    from acal_core.readers import ALFANoPolicyError

    with pytest.raises(ALFANoPolicyError, match="declaration library.*--include"):
        load_alfa(str(ALFA / name))
    with pytest.raises(ALFANoPolicyError):
        load(str(ALFA / name), "alfa")


def test_alfa_no_policy_error_is_a_value_error():
    from acal_core.readers import ALFANoPolicyError

    assert issubclass(ALFANoPolicyError, ValueError)


def test_alfa_axiomatics_portal():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("portal.alfa")
    assert "Policy" in doc
    assert doc["Policy"]["PolicyId"].endswith("portal")
    assert len(w) == 0


def test_alfa_axiomatics_healthcare():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("healthcare.alfa")
    assert "Policy" in doc
    p = doc["Policy"]
    assert p["Target"] is not None
    assert "Apply" in p["Target"]
    assert "and" in p["Target"]["Apply"]["FunctionId"]


def test_alfa_axiomatics_banking():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("banking.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_online_trial_tutorial():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("online_trial_tutorial.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_online_trial_rule_notices():
    doc = _ax_load("online_trial_tutorial.alfa")
    top = doc.get("Policy") or doc.get("Bundle", {}).get("Policy", [{}])[0]

    def find_rule_with_notice(node):
        if isinstance(node, dict):
            if "Rule" in node:
                rule = node["Rule"]
                if "NoticeExpression" in rule:
                    return rule
            for v in node.values():
                result = find_rule_with_notice(v)
                if result:
                    return result
        elif isinstance(node, list):
            for item in node:
                result = find_rule_with_notice(item)
                if result:
                    return result
        return None

    rule = find_rule_with_notice(top)
    assert rule is not None, "Expected at least one Rule with NoticeExpression"
    assert any("decision_reason" in n.get("Id", "") for n in rule["NoticeExpression"])


def test_alfa_axiomatics_api():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("api.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_aerospace():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("aerospace.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_root_policy():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("axiomatics-policy.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_target_and_keyword():
    doc = _ax_load("healthcare.alfa")
    target = doc["Policy"]["Target"]
    fn_id = target["Apply"]["FunctionId"]
    assert fn_id == "urn:oasis:names:tc:acal:1.0:function:and"


def test_alfa_axiomatics_apply_inside_body():
    doc = _ax_load("online_trial_tutorial.alfa")
    top = doc.get("Policy") or doc.get("Bundle", {}).get("Policy", [{}])[0]
    assert top.get("CombiningAlgId") is not None


def test_alfa_bag_attribute_untyped_expands_to_string_is_in():
    # type=bag (no datatype) → defaults to string-is-in(scalar, bag)
    doc = load_alfa(str(ALFA / "bag-attribute.alfa"))
    assert "Policy" in doc
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    cmp = rule["Condition"]["Apply"]
    assert cmp["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    # string-is-in(scalar, bag): scalar first, bag second
    assert cmp["Argument"][0] == {"Value": "admin"}
    desig = cmp["Argument"][1]["AttributeDesignator"]
    assert desig["AttributeId"] == "urn:example:attribute:roles"
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"


def test_alfa_bag_comparison_string_is_in():
    doc = load_alfa(str(ALFA / "bag-comparison.alfa"))
    assert "Policy" in doc
    rule0 = doc["Policy"]["CombinerInput"][0]["Rule"]
    cmp0 = rule0["Condition"]["Apply"]
    assert cmp0["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    assert cmp0["Argument"][0] == {"Value": "admin"}
    assert cmp0["Argument"][1]["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:roles"


def test_alfa_bag_comparison_integer_is_in():
    doc = load_alfa(str(ALFA / "bag-comparison.alfa"))
    assert "Policy" in doc
    rule1 = doc["Policy"]["CombinerInput"][1]["Rule"]
    cmp1 = rule1["Condition"]["Apply"]
    assert cmp1["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:integer-is-in"
    assert cmp1["Argument"][0] == {"Value": 99}
    assert cmp1["Argument"][1]["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:int-bag"


def test_alfa_ordered_deny_overrides():
    doc = load_alfa(str(ALFA / "ordered-deny-overrides.alfa"))
    assert "Policy" in doc
    assert doc["Policy"]["CombiningAlgId"] == (
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:ordered-deny-overrides"
    )


def test_alfa_ordered_permit_overrides():
    doc = load_alfa(str(ALFA / "ordered-permit-overrides.alfa"))
    assert "Policy" in doc
    assert doc["Policy"]["CombiningAlgId"] == (
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:ordered-permit-overrides"
    )


def test_alfa_date_comparison_functions():
    doc = load_alfa(str(ALFA / "date-comparison.alfa"))
    assert "Policy" in doc
    rule0 = doc["Policy"]["CombinerInput"][0]["Rule"]
    cmp0 = rule0["Condition"]["Apply"]
    assert cmp0["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:date-greater-than"
    # Verify dateFromString nested call
    date_arg = cmp0["Argument"][1]["Apply"]
    assert date_arg["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:date-from-string"
    assert date_arg["Argument"][0] == {"Value": "2020-01-01"}


def test_alfa_portal_zero_unknown_function_warnings():
    """portal.alfa with its include chain should produce no unknown-function warnings
    after the expanded _NAMED_FUNCTION_MAP covers all system.alfa entries."""
    includes = [
        str(ALFA / "system.alfa"),
        str(ALFA / "standard-attributes.alfa"),
        str(ALFA / "adaf_standard_attributes.alfa"),
        str(ALFA / "demo-attributes.alfa"),
    ]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "portal.alfa"), include=includes)
    assert "Policy" in doc or "Bundle" in doc
    unknown = [str(w.message) for w in caught if "Unknown ALFA function" in str(w.message)]
    assert unknown == [], f"Unexpected unknown-function warnings:\n" + "\n".join(unknown)


def test_alfa_xpath_datatype_warns():
    """Declaring type = xpath should emit a UserWarning (not mapped to xpathExpression)."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "xpath-datatype.alfa"))
    assert "Policy" in doc
    xpath_warns = [w for w in caught if "xpath" in str(w.message).lower()]
    assert xpath_warns, "Expected a UserWarning about the unmapped xpath datatype"
    assert "xpathExpression" in str(xpath_warns[0].message)


def test_alfa_malformed_syntax_raises_syntax_error():
    with pytest.raises(ALFASyntaxError) as exc_info:
        load_alfa(str(ALFA / "malformed-syntax.alfa"))
    msg = str(exc_info.value)
    assert "Syntax error" in msg
    assert "line" in msg and "col" in msg


def test_alfa_xpath_datatype_raises_under_strict():
    """Disposition (b) means warn by default AND error under --strict.

    The xpath warning fires during symbol collection (pass 1), which originally
    took no `strict` argument — so the documented --strict guarantee silently did
    not hold for it. A disposition-(b) construct that cannot be escalated is a
    silent drop, which this project forbids.
    """
    with pytest.raises(ALFAUnsupportedFeatureError, match="xpath"):
        load_alfa(str(ALFA / "xpath-datatype.alfa"), strict=True)


def test_alfa_designators_state_mustbepresent_explicitly():
    """Regression: ALFA omitted MustBePresent, leaving fail-open behaviour to a schema default."""
    doc = load_alfa(str(ALFA / "condition.alfa"))
    desigs = list(_designators(doc))
    assert desigs, "expected at least one AttributeDesignator"
    for d in desigs:
        assert "MustBePresent" in d, f"designator omits MustBePresent: {d}"
    # ALFA compiles to XACML 3.0 (default false) -> fail-open is the faithful value.
    assert all(d["MustBePresent"] is False for d in desigs)


def test_alfa_fail_closed_hardens_presence():
    doc = load_alfa(str(ALFA / "condition.alfa"), fail_closed=True)
    desigs = list(_designators(doc))
    assert desigs and all(d["MustBePresent"] is True for d in desigs)


def test_alfa_non_uri_ids_are_qualified_and_reported_as_lossy():
    with pytest.warns(UserWarning, match="ALFA attribute id 'com.example.Attributes.subject.role'|"
                                         "ALFA attribute id"):
        doc = load(str(ALFA / "condition.alfa"), "alfa")
    # A single policy is wrapped: the generated set can only live in a Bundle.
    assert len(doc["Bundle"]["Policy"]) == 1
    assert all(i.startswith("{attr}") or ":" in i for i in _designator_ids(doc))
    _, report = load_with_report(str(ALFA / "condition.alfa"), "alfa")
    assert report.lossy and report.attribute_ids


def test_alfa_non_uri_ids_raise_under_strict():
    with pytest.raises(ALFAUnsupportedFeatureError, match="not a valid absolute URI"):
        load(str(ALFA / "condition.alfa"), "alfa", strict=True)


def test_alfa_policy_ids_and_references_are_qualified_and_not_a_loss():
    path = str(ALFA / "multi-namespace-policyset.alfa")
    doc, report = load_with_report(path, "alfa", strict=True)
    bundle = doc["Bundle"]
    ids = {p["PolicyId"] for p in bundle["Policy"]}
    assert ids == {DEFAULT_POLICY_ID_BASE + "access.Top", DEFAULT_POLICY_ID_BASE + "healthcare.A"}
    top = next(p for p in bundle["Policy"] if p["PolicyId"].endswith("access.Top"))
    assert top["CombinerInput"][0]["PolicyReference"]["Id"] == DEFAULT_POLICY_ID_BASE + "healthcare.A"
    assert bundle["PolicyReference"]["Id"] == top["PolicyId"]
    assert report.policy_ids == {n: DEFAULT_POLICY_ID_BASE + n for n in ("access.Top", "healthcare.A")}
    assert report.notes == []


def test_alfa_policy_id_base_is_configurable():
    doc = load(str(ALFA / "simple-permit.alfa"), "alfa", policy_id_base="urn:example:policy:")
    assert doc["Policy"]["PolicyId"] == "urn:example:policy:com.example.SimplePermit"


def test_alfa_anonymous_rules_get_local_ids(tmp_path):
    path = tmp_path / "anon.alfa"
    path.write_text(
        "namespace demo {\n  policy p {\n    apply firstApplicable\n"
        "    rule { permit }\n    rule named { deny }\n    rule { deny }\n  }\n}\n",
        encoding="utf-8",
    )
    doc = load_alfa(str(path))
    ids = [e["Rule"]["Id"] for e in doc["Policy"]["CombinerInput"]]
    assert ids == ["rule_0", "demo.named", "rule_1"]


def test_alfa_anonymous_rule_ids_skip_an_id_a_named_rule_has():
    from acal_core.readers.alfa import _fill_rule_ids

    policy = {"PolicyId": "x", "CombinerInput": [
        {"Rule": {"Effect": "Permit"}}, {"Rule": {"Id": "rule_0", "Effect": "Deny"}},
    ]}
    _fill_rule_ids(policy)
    assert [e["Rule"]["Id"] for e in policy["CombinerInput"]] == ["rule_1", "rule_0"]


def _write_alfa(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


_ROOT_ALFA = (
    "namespace axiomatics.demo {\n"
    "  policyset root {\n    apply firstApplicable\n    records\n    aerospace.aerospace\n  }\n"
    "}\n"
)


_RECORDS_ALFA = "namespace axiomatics.demo {\n  policy records {\n    apply firstApplicable\n  }\n}\n"


_AEROSPACE_ALFA = "namespace aerospace {\n  policy aerospace {\n    apply firstApplicable\n  }\n}\n"


def test_alfa_reference_to_another_file_resolves_through_include(tmp_path):
    """`records` is namespace-relative, `aerospace.aerospace` absolute; only the defining
    files can say which, so they resolve when passed with --include."""
    root = _write_alfa(tmp_path, "root.alfa", _ROOT_ALFA)
    includes = (_write_alfa(tmp_path, "records.alfa", _RECORDS_ALFA),
                _write_alfa(tmp_path, "aerospace.alfa", _AEROSPACE_ALFA))
    doc, report = load_with_report(root, "alfa", strict=True, include=includes)
    refs = [e["PolicyReference"]["Id"] for e in doc["Policy"]["CombinerInput"]]
    assert refs == [DEFAULT_POLICY_ID_BASE + "axiomatics.demo.records",
                    DEFAULT_POLICY_ID_BASE + "aerospace.aerospace"]
    assert report.notes == []
    # The defining file, converted on its own with the same base, has that PolicyId.
    assert load(includes[0], "alfa")["Policy"]["PolicyId"] == refs[0]


def test_alfa_unresolved_reference_is_a_loss_and_refused_under_strict(tmp_path):
    root = _write_alfa(tmp_path, "root.alfa", _ROOT_ALFA)
    _, report = load_with_report(root, "alfa")
    assert sum("names no policy" in n.message for n in report.notes) == 2
    with pytest.raises(ALFAUnsupportedFeatureError, match="'records' names no policy"):
        load(root, "alfa", strict=True)


def test_alfa_reference_resolves_to_the_innermost_namespace(tmp_path):
    """Two included files declare `portal`; the one in the reference's own namespace wins."""
    root = _write_alfa(tmp_path, "root.alfa",
                       "namespace axiomatics.demo {\n  policyset root {\n"
                       "    apply firstApplicable\n    portal\n  }\n}\n")
    includes = (
        _write_alfa(tmp_path, "a.alfa", "namespace aerospace {\n  policy portal {\n"
                    "    apply firstApplicable\n  }\n}\n"),
        _write_alfa(tmp_path, "b.alfa", "namespace axiomatics.demo {\n  policy portal {\n"
                    "    apply firstApplicable\n  }\n}\n"),
    )
    doc = load(root, "alfa", strict=True, include=includes)
    ref = doc["Policy"]["CombinerInput"][0]["PolicyReference"]["Id"]
    assert ref == DEFAULT_POLICY_ID_BASE + "axiomatics.demo.portal"


def test_load_with_report_captures_reader_warnings():
    doc, report = load_with_report(str(ALFA / "xpath-datatype.alfa"), "alfa")
    assert "Policy" in doc
    assert report.source_format == "alfa"
    assert report.lossy
    assert any("xpath" in n.message.lower() for n in report.notes)


def test_report_never_pollutes_the_document():
    """Provenance must stay out of the doc — ACAL schemas forbid extra properties."""
    doc, report = load_with_report(str(ALFA / "xpath-datatype.alfa"), "alfa")
    assert report.lossy
    serialized = json.dumps(doc)
    assert "source_format" not in serialized
    assert "ConversionReport" not in serialized
    for key in doc:
        assert key in {"Policy", "Bundle", "Request", "Response", "ShortIdSet"}


def test_full_uris_writes_ids_out_and_keeps_a_bare_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(ALFA / "condition.alfa"), "alfa", full_uris=True)
    assert "Policy" in doc and "ShortIdSet" not in json.dumps(doc)
    assert all(i.startswith(DEFAULT_ATTRIBUTE_ID_BASE) or not i.startswith("{")
               for i in _designator_ids(doc))


def test_provenance_carries_the_attribute_id_mapping():
    from acal_core.metadata import ATTRIBUTE_IDS, provenance_attributes
    _, report = load_with_report(str(ALFA / "condition.alfa"), "alfa")
    attrs = {a["AttributeId"]: a for a in provenance_attributes(report)}
    assert ATTRIBUTE_IDS in attrs
    assert json.loads(attrs[ATTRIBUTE_IDS]["Value"][0]) == report.attribute_ids


def test_policy_ids_are_stamped_into_provenance():
    from acal_core.metadata import POLICY_IDS, provenance_attributes

    _, report = load_with_report(str(ALFA / "simple-permit.alfa"), "alfa")
    attrs = {a["AttributeId"]: a for a in provenance_attributes(report, tool="t")}
    assert json.loads(attrs[POLICY_IDS]["Value"][0]) == report.policy_ids


def test_alfa_reader_states_mustbepresent_on_every_designator():
    """presence-semantics-must-be-explicit: no designator without a MustBePresent key."""
    for d in _designators(load_alfa(str(ALFA / "condition.alfa"))):
        assert "MustBePresent" in d, f"silent presence default: {d}"


def test_alfa_lacks_cross_policy_variable_sharing():
    from acal_core.features import export_gaps
    from acal_core.languages import unexportable_features

    gaps = unexportable_features("alfa")
    assert gaps.get("SharedVariableDefinition")
    doc = load_xacml(str(XACML4 / "bundle.xml"))
    assert {"SharedVariableDefinition", "Bundle"} <= set(export_gaps(doc, "alfa"))
