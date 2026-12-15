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
