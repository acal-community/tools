"""XACML identifiers convert to ACAL by what the specifications say is equivalent."""
from __future__ import annotations

import importlib.util
import os
import re
import warnings
from pathlib import Path

import pytest

from acal_core.readers._xacml_equivalents import EQUIVALENTS, UNLISTED
from acal_core.readers._xacml_identifiers import (
    ANNEX_D2_CATEGORIES, LEGACY, REDEFINED, XACML3_REPLACEMENTS, classify,
)
from acal_core.readers.xacml import XACMLUnsupportedFeatureError, load as load_xacml
from acal_rules.functions import SIGNATURES

REPO = Path(__file__).resolve().parents[2]
SPEC_DIR = Path(os.environ.get("ACAL_SPEC_DIR", REPO.parent / "xacml-spec"))
ACAL = "urn:oasis:names:tc:acal:1.0:"
X1, X3 = "urn:oasis:names:tc:xacml:1.0:", "urn:oasis:names:tc:xacml:3.0:"

# ACAL items the spec lists with no XACML identifier because they are new, not redefined.
NEW_IN_ACAL = {ACAL + "function:" + n for n in (
    "ternary-if", "is-empty", "is-not-empty",
    "string-minimum", "string-maximum", "integer-minimum", "integer-maximum", "integer-sum",
    "integer-average", "double-minimum", "double-maximum", "double-sum", "double-average",
    "dateTime-minimum", "dateTime-maximum", "date-minimum", "date-maximum",
)}


def _spec():
    if not SPEC_DIR.is_dir():
        pytest.skip(f"spec not found under {SPEC_DIR}")
    return SPEC_DIR


def test_generated_module_matches_the_spec_tables():
    script = REPO / "acal-core" / "scripts" / "generate_xacml_equivalents.py"
    spec = importlib.util.spec_from_file_location("generate_xacml_equivalents", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    equivalents, unlisted = module.read_tables(_spec())
    assert equivalents == EQUIVALENTS, "regenerate: python acal-core/scripts/generate_xacml_equivalents.py"
    assert unlisted == UNLISTED


def test_every_deprecated_identifier_in_any_spec_table_is_mapped():
    """Read independently of the generator's header match: a table whose header names a
    deprecated-identifier column in any wording ("Deprecated Identifier(s)" once hid the
    Hierarchical Profile's) has every XACML identifier in it mapped. A "Deprecated Value" table
    lists values, not identifiers (RBAC's hasPrivilegesOfRole), and is not an equivalence."""
    script = REPO / "acal-core" / "scripts" / "generate_xacml_equivalents.py"
    spec = importlib.util.spec_from_file_location("generate_xacml_equivalents", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    missing = []
    for name in module.DOCUMENTS:
        in_table = False
        for line in (_spec() / name).read_text(encoding="utf-8").splitlines():
            if not line.startswith("|"):
                in_table = False
            elif not in_table:
                in_table = "deprecated identifier" in line.lower()
            else:
                missing += [(name, x) for x in re.findall(r"urn:oasis:names:tc:xacml:[^\s|<`]+", line)
                            if x not in EQUIVALENTS]
    assert not missing


@pytest.mark.parametrize("xacml, acal", [
    (X3 + "profile:hierarchical:xml-node-id", ACAL + "profile:hierarchical:xml-node-id"),
    (X3 + "profile:hierarchical:xml-node-req", ACAL + "profile:hierarchical:xml-node-id"),
    (X3 + "profile:hierarchical:URI-node-id", ACAL + "profile:hierarchical:URI-node-id"),
    (X3 + "profile:hierarchical:non-xml-node-id", ACAL + "profile:hierarchical:URI-node-id"),
    (X3 + "profile:hierarchical:attribute-node-id", ACAL + "profile:hierarchical:attribute-node-id"),
    (X3 + "profile:hierarchical:non-xml-node-req", ACAL + "profile:hierarchical:attribute-node-id"),
    ("urn:oasis:names:tc:xacml:2.0:profile:hierarchical:non-xml-node-req:resource-parent",
     ACAL + "profile:hierarchical:attribute-node-req:resource-parent"),
    (X3 + "profile:hierarchical:non-xml-node-req:resource-ancestor-or-self",
     ACAL + "profile:hierarchical:attribute-node-req:resource-ancestor-or-self"),
])
def test_hierarchical_profile_identifiers_are_equivalents(xacml, acal):
    """Both spellings the published profile used (its body and its identifier summary disagree)
    convert to the one ACAL identifier."""
    assert classify(xacml).kind == "equivalent"
    assert classify(xacml).value == acal


def test_every_unlisted_item_is_either_redefined_or_new():
    """Each ACAL item without an XACML identifier is accounted for: mapped from its XACML
    namesake (redefined) or new in ACAL, and nothing else."""
    redefined_targets = {acal for acal, _ in REDEFINED.values()}
    assert redefined_targets <= UNLISTED
    assert UNLISTED == redefined_targets | NEW_IN_ACAL


def test_redefined_and_legacy_never_shadow_an_equivalent():
    assert not set(REDEFINED) & set(EQUIVALENTS)
    assert not set(LEGACY) & set(EQUIVALENTS)


def test_every_xacml3_replacement_leads_to_an_equivalent():
    for old, new in XACML3_REPLACEMENTS.items():
        assert new in EQUIVALENTS, (old, new)


def test_legacy_algorithms_map_to_acal_algorithms():
    algorithms = {v for v in UNLISTED if ":combining-algorithm:" in v}
    assert set(LEGACY.values()) <= algorithms


def test_annex_d2_names_the_translated_categories():
    text = (_spec() / "acal-core-v1.0-csd02.md").read_text(encoding="utf-8")
    section = text[text.index("## D.2 Attribute Categories"):text.index("## D.3 Data Types")]
    assert "MUST be used when an XACML 3.0 or earlier policy or request is translated" in section
    for acal in ANNEX_D2_CATEGORIES.values():
        assert f"`{acal}`" in section


def test_redefined_functions_have_signatures():
    for acal, _ in REDEFINED.values():
        if ":function:" in acal:
            assert acal in SIGNATURES, acal


@pytest.mark.parametrize("xacml, kind, acal", [
    (X1 + "function:string-equal", "equivalent", ACAL + "function:string-equal"),
    ("http://www.w3.org/2001/XMLSchema#integer", "equivalent", ACAL + "data-type:integer"),
    # XACML 1.0/2.0 identifiers XACML 3.0 replaced are followed to the XACML 3.0 one
    (X1 + "function:dayTimeDuration-equal", "equivalent", ACAL + "function:dayTimeDuration-equal"),
    ("http://www.w3.org/TR/2002/WD-xquery-operators-20020816#dayTimeDuration", "equivalent",
     ACAL + "data-type:dayTimeDuration"),
    (X3 + "attribute-category:resource", "equivalent", ACAL + "attribute-category:resource"),
    (X3 + "rule-combining-algorithm:deny-overrides", "redefined", ACAL + "combining-algorithm:deny-overrides"),
    (X1 + "function:or", "redefined", ACAL + "function:or"),
    (X1 + "function:string-regexp-match", "redefined", ACAL + "function:string-regexp-match"),
    (X1 + "rule-combining-algorithm:deny-overrides", "legacy", ACAL + "combining-algorithm:deny-overrides"),
    (X1 + "policy-combining-algorithm:only-one-applicable", "unsupported",
     X1 + "policy-combining-algorithm:only-one-applicable"),
    # not a standard identifier: kept, never moved into ACAL's namespace
    ("urn:oasis:names:tc:xacml:2.0:conformance-test:age", "kept",
     "urn:oasis:names:tc:xacml:2.0:conformance-test:age"),
    (ACAL + "function:and", "acal", ACAL + "function:and"),
])
def test_classify(xacml, kind, acal):
    mapping = classify(xacml)
    assert (mapping.kind, mapping.value) == (kind, acal)
    assert (mapping.note is not None) == (kind == "legacy" or (
        kind == "redefined" and "regexp" not in xacml))


# --- through the reader ----------------------------------------------------------------------

def _policy(tmp_path, alg, condition=""):
    path = tmp_path / "p.xml"
    path.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
        f'Version="1.0" RuleCombiningAlgId="{alg}"><Target/>'
        f'<Rule RuleId="r" Effect="Permit">{condition}</Rule></Policy>', encoding="utf-8")
    return path


def test_unsupported_algorithm_is_refused(tmp_path):
    path = _policy(tmp_path, X1 + "policy-combining-algorithm:only-one-applicable")
    with pytest.raises(XACMLUnsupportedFeatureError, match="no ACAL equivalent"):
        load_xacml(str(path))


def test_legacy_algorithm_is_converted_with_a_note_and_refused_under_strict(tmp_path):
    path = _policy(tmp_path, X1 + "rule-combining-algorithm:deny-overrides")
    with pytest.warns(UserWarning, match="legacy XACML 1.0/1.1 algorithm"):
        doc = load_xacml(str(path))
    assert doc["Policy"]["CombiningAlgId"] == ACAL + "combining-algorithm:deny-overrides"
    with pytest.raises(XACMLUnsupportedFeatureError, match="legacy"):
        load_xacml(str(path), strict=True)


def test_redefined_algorithm_note_is_reported_once(tmp_path):
    path = _policy(tmp_path, X3 + "rule-combining-algorithm:deny-overrides")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        load_xacml(str(path))
    notes = [w for w in caught if "converted to its ACAL namesake" in str(w.message)]
    assert len(notes) == 1 and "Annex E" in str(notes[0].message)


def test_non_standard_xacml_attribute_id_is_kept(tmp_path):
    condition = (
        '<Condition><Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:integer-is-in">'
        '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#integer">5</AttributeValue>'
        '<AttributeDesignator AttributeId="urn:oasis:names:tc:xacml:2.0:conformance-test:age" '
        'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
        'DataType="http://www.w3.org/2001/XMLSchema#integer" MustBePresent="false"/>'
        '</Apply></Condition>')
    path = _policy(tmp_path, X3 + "rule-combining-algorithm:deny-overrides", condition)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_xacml(str(path))
    designator = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1]
    assert designator["AttributeDesignator"]["AttributeId"] == "urn:oasis:names:tc:xacml:2.0:conformance-test:age"


def test_uri_string_concatenate_is_written_out(tmp_path):
    condition = (
        '<Condition><Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:anyURI-equal">'
        '<Apply FunctionId="urn:oasis:names:tc:xacml:2.0:function:uri-string-concatenate">'
        '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#anyURI">http://a/</AttributeValue>'
        '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">b</AttributeValue>'
        '</Apply>'
        '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#anyURI">http://a/b</AttributeValue>'
        '</Apply></Condition>')
    path = _policy(tmp_path, X3 + "rule-combining-algorithm:deny-overrides", condition)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_xacml(str(path))
    concat = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][0]["Apply"]
    assert concat["FunctionId"] == ACAL + "function:anyURI-from-string"
    inner = concat["Argument"][0]["Apply"]
    assert inner["FunctionId"] == ACAL + "function:string-concatenate"
    assert inner["Argument"][0]["Apply"]["FunctionId"] == ACAL + "function:string-from-anyURI"
    assert inner["Argument"][1] == {"Value": "b"}


def test_results_tier_is_refused_unless_accepted(tmp_path):
    """x500Name equality changed in normal evaluation: refused by default, converted (and
    reported) with accept_semantic_changes."""
    condition = (
        '<Condition><Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:x500Name-equal">'
        '<AttributeValue DataType="urn:oasis:names:tc:xacml:1.0:data-type:x500Name">cn=A</AttributeValue>'
        '<AttributeValue DataType="urn:oasis:names:tc:xacml:1.0:data-type:x500Name">cn=a</AttributeValue>'
        '</Apply></Condition>')
    path = _policy(tmp_path, X3 + "rule-combining-algorithm:deny-overrides", condition)
    with pytest.raises(XACMLUnsupportedFeatureError, match="--accept-semantic-changes"):
        load_xacml(str(path))
    with pytest.warns(UserWarning, match="x500Name"):
        doc = load_xacml(str(path), accept_semantic_changes=True)
    fn = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["FunctionId"]
    assert fn == ACAL + "function:x500Name-equal"


def test_issuer_encoding_is_applied_to_every_issuer():
    """'/' becomes '_x002F_'; a literal '_x002F_' (a valid Name) must not stay as it is."""
    from acal_core.readers._shared_ids import qualify_shared_ids
    doc = {"Policy": {"a": [{"Issuer": "/"}, {"Issuer": "_x002F_"}, {"Issuer": "medico"}]}}
    doc, mapping = qualify_shared_ids(doc)
    issuers = [x["Issuer"] for x in doc["Policy"]["a"]]
    assert len(set(issuers)) == 3 and issuers[2] == "medico"
    with pytest.raises(ValueError, match="empty Issuer"):
        qualify_shared_ids({"Policy": {"a": {"Issuer": ""}}})


def test_qualified_identifiers_never_collide_with_existing_ones():
    from acal_core.readers._attribute_ids import qualify_attribute_ids
    from acal_core.readers._policy_ids import qualify_policy_ids
    from acal_core.readers._shared_ids import qualify_shared_ids
    base = "https://github.com/acal-community/tools/id/"
    with pytest.raises(ValueError, match="already uses"):
        qualify_shared_ids({"Policy": {"a": [{"Category": "c"}, {"Category": base + "category/c"}]}})
    with pytest.raises(ValueError, match="already uses"):
        qualify_attribute_ids({"Policy": {"x": [
            {"AttributeDesignator": {"AttributeId": "r"}},
            {"AttributeDesignator": {"AttributeId": base + "attribute/r"}}]}}, full_uris=True)
    with pytest.raises(ValueError, match="already uses"):
        qualify_policy_ids({"Policy": {"PolicyId": "p", "CombinerInput": [
            {"PolicyReference": {"Id": base + "policy/p"}}]}})


@pytest.mark.parametrize("expression, same", [
    ("a[9007199254740991]", True), ("a[9007199254740993]", False), ("a[١]", False)])
def test_xpath_positional_predicates_are_bounded(expression, same):
    from acal_core.readers._xpath10 import difference
    assert (difference(expression) is None) is same


# --- an independent semantic check of the swapped higher-order rewrites ------------------------
#
# The four two-bag higher-order functions, transcribed from their definitions (XACML 3.0 Annex
# A.3.12 and ACAL Annex C.3.12 state the same ones): f applied with a value of the first bag
# first. string-starts-with is swapped: XACML's is true when the *second* string begins with the
# first; ACAL's when the *first* begins with the second.

_HIGHER_ORDER = {
    "any-of-any": lambda f, A, B: any(f(a, b) for a in A for b in B),
    "all-of-all": lambda f, A, B: all(f(a, b) for a in A for b in B),
    "all-of-any": lambda f, A, B: all(any(f(a, b) for b in B) for a in A),
    "any-of-all": lambda f, A, B: all(any(f(a, b) for a in A) for b in B),
}
_XACML_STARTS_WITH = lambda x, y: y.startswith(x)   # noqa: E731
_ACAL_STARTS_WITH = lambda x, y: x.startswith(y)    # noqa: E731


def _bags():
    from itertools import combinations
    values = ["", "a", "ab", "b"]
    return [list(c) for n in range(3) for c in combinations(values, n)]


@pytest.mark.parametrize("outer", sorted(_HIGHER_ORDER))
def test_swapped_function_under_a_higher_order_function_decides_as_the_source(outer, tmp_path):
    xacml_fn = {"any-of-any": X3, "all-of-all": X1, "all-of-any": X1, "any-of-all": X1}[outer]
    bag_a = '<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-bag"/>'
    condition = (
        f'<Condition><Apply FunctionId="{xacml_fn}function:{outer}">'
        f'<Function FunctionId="{X3}function:string-starts-with"/>'
        f'{bag_a}<AttributeDesignator AttributeId="urn:example:b" '
        'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
        'DataType="http://www.w3.org/2001/XMLSchema#string" MustBePresent="false"/>'
        '</Apply></Condition>')
    path = _policy(tmp_path, X3 + "rule-combining-algorithm:deny-overrides", condition)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        apply = load_xacml(str(path))["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    acal_outer = apply["FunctionId"].rsplit(":", 1)[-1]
    _, first, second = apply["Argument"]
    # Which source bag the converter put first: the string-bag (A) or the designator (B).
    a_first = "Apply" in first and "AttributeDesignator" in second
    for A in _bags():
        for B in _bags():
            source = _HIGHER_ORDER[outer](_XACML_STARTS_WITH, A, B)
            X, Y = (A, B) if a_first else (B, A)
            converted = _HIGHER_ORDER[acal_outer](_ACAL_STARTS_WITH, X, Y)
            assert converted == source, (outer, acal_outer, A, B)


def test_every_mapping_pairs_an_item_with_its_namesake():
    """Source-to-target pairing, not only target existence: each redefined or legacy XACML item
    maps to the ACAL item of the same name, and each XACML 3.0 §10.2.9 replacement keeps its
    name and changes only its version (or, for the two duration types, XQuery for XSD)."""
    def name(identifier):
        return identifier.rsplit(":", 1)[-1].rsplit("#", 1)[-1]
    for xacml, (acal, _) in REDEFINED.items():
        assert name(xacml) == name(acal), xacml
    for xacml, acal in LEGACY.items():
        assert name(xacml) == name(acal), xacml
    for old, new in XACML3_REPLACEMENTS.items():
        assert name(old) == name(new), old
        if ":function:" in old:
            assert old.replace(":1.0:function:", ":3.0:function:") == new, old
        else:
            assert old.startswith("http://www.w3.org/TR/2002/WD-xquery-operators-20020816#")
            assert new.startswith("http://www.w3.org/2001/XMLSchema#")


def test_redefined_identifier_note_names_every_use(tmp_path):
    """One note per identifier, naming each place it is used, so a submitter can find them."""
    t = "http://www.w3.org/2001/XMLSchema#boolean"
    cond = ('<Condition><Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:or">'
            f'<AttributeValue DataType="{t}">true</AttributeValue>'
            f'<AttributeValue DataType="{t}">false</AttributeValue></Apply></Condition>')
    path = tmp_path / "p.xml"
    path.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
        'Version="1.0" RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:'
        f'deny-overrides"><Target/><Rule RuleId="a" Effect="Permit">{cond}</Rule>'
        f'<Rule RuleId="b" Effect="Deny">{cond}</Rule></Policy>', encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        load_xacml(str(path))
    notes = [str(w.message) for w in caught if ":function:or " in str(w.message)]
    assert len(notes) == 1
    assert "(2 uses: rule 'a' in policy 'urn:example:p'; rule 'b' in policy 'urn:example:p')" in notes[0]


def test_identifier_rewrites_leave_data_in_values_and_content_alone():
    """A structured value or request content may hold keys named Issuer, Category, AttributeId or
    PolicyId; they are data, neither rewritten nor counted as identifiers in use."""
    from acal_core.readers._attribute_ids import qualify_attribute_ids
    from acal_core.readers._policy_ids import qualify_policy_ids
    from acal_core.readers._shared_ids import DEFAULT_CATEGORY_BASE, qualify_shared_ids
    data = {"Issuer": "_x002F_", "Category": "subject",
            "AttributeDesignator": {"AttributeId": "role"},
            "Policy": {"PolicyId": "https://github.com/acal-community/tools/id/policy/p"}}
    doc = {"Policy": {"PolicyId": "p", "Version": "1", "CombinerInput": [{"Rule": {
        "Id": "r", "Effect": "Permit",
        "Condition": {"Apply": {"FunctionId": "urn:example:f", "Argument": [
            {"Value": {"DataType": "urn:example:t", "Value": dict(data)}},
            {"AttributeDesignator": {"AttributeId": "urn:example:a", "Category": "subject",
                                     "DataType": "urn:example:t"}}]}}}}]}}
    import copy
    original = copy.deepcopy(doc)
    doc, _ = qualify_shared_ids(doc)
    doc, _ = qualify_policy_ids(doc)  # the PolicyId in the data is not taken as already in use
    doc, _ = qualify_attribute_ids(doc, full_uris=True)
    value = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][0]
    assert value == original["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][0]
    designator = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1]
    assert designator["AttributeDesignator"]["Category"] == DEFAULT_CATEGORY_BASE + "subject"
    assert doc["Policy"]["PolicyId"] == "https://github.com/acal-community/tools/id/policy/p"


def test_xpath_expression_value_category_is_still_qualified():
    from acal_core.readers._shared_ids import DEFAULT_CATEGORY_BASE, qualify_shared_ids
    policy_value = {"Value": {"XPathCategory": "resource", "XPath": "/a"}}
    request = {"Request": {"RequestEntity": [{"Category": "urn:example:c", "RequestAttribute": [{
        "AttributeId": "urn:example:x", "Value": [{"XPathCategory": "resource", "XPath": "/a"}]}]}]}}
    _, mapping = qualify_shared_ids({"Policy": {"X": policy_value}})
    assert policy_value["Value"]["XPathCategory"] == DEFAULT_CATEGORY_BASE + "resource"
    qualify_shared_ids(request)
    assert request["Request"]["RequestEntity"][0]["RequestAttribute"][0]["Value"][0][
        "XPathCategory"] == DEFAULT_CATEGORY_BASE + "resource"


_VENDOR_POLICY = (
    '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
    'Version="1.0" RuleCombiningAlgId="{alg}"><Target/>'
    '<Rule RuleId="a" Effect="Permit"><Condition>{cond}</Condition></Rule>'
    '<Rule RuleId="b" Effect="Deny"><Condition>{cond}</Condition></Rule></Policy>')
_VENDOR_CALL = ('<Apply FunctionId="urn:example:vendor:fn">'
                '<AttributeDesignator AttributeId="urn:example:attr" '
                'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
                'DataType="http://www.w3.org/2001/XMLSchema#string" MustBePresent="false"/></Apply>')
_DENY = "urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"


def _vendor_notes(tmp_path, alg=_DENY, **kw):
    path = tmp_path / "p.xml"
    path.write_text(_VENDOR_POLICY.format(alg=alg, cond=_VENDOR_CALL), encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_xacml(str(path), **kw)
    return doc, [str(w.message) for w in caught]


def test_vendor_function_is_carried_across_with_a_note_naming_each_use(tmp_path):
    """A function in a vendor's own namespace is kept as written, which assumes the deployment
    defines it the same way for ACAL; that assumption is noted, never silent."""
    doc, notes = _vendor_notes(tmp_path)
    cond = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert cond["FunctionId"] == "urn:example:vendor:fn"
    vendor = [n for n in notes if n.startswith("urn:example:vendor:fn")]
    assert len(vendor) == 1
    assert "(2 uses: rule 'a' in policy 'urn:example:p'; rule 'b' in policy 'urn:example:p')" in vendor[0]
    assert "assumes the deployment defines it the same way" in vendor[0]
    # An attribute id outside the XACML namespace names data, not an operation: no note.
    assert not any(n.startswith("urn:example:attr") for n in notes)


def test_vendor_combining_algorithm_is_noted(tmp_path):
    _, notes = _vendor_notes(tmp_path, alg="urn:example:vendor:alg")
    assert any(n.startswith("urn:example:vendor:alg (1 use: policy 'urn:example:p')") for n in notes)


def test_strict_refuses_a_vendor_operation(tmp_path):
    """Under --strict every XACML combining algorithm is refused first, so the vendor identifier
    is the algorithm here."""
    with pytest.raises(XACMLUnsupportedFeatureError,
                       match="urn:example:vendor:alg is not an XACML or ACAL identifier.*--strict"):
        _vendor_notes(tmp_path, alg="urn:example:vendor:alg", strict=True)
