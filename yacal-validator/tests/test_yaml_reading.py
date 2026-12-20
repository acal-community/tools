"""How YACAL text is read: YAML 1.2.2 under the Core Schema (YACAL 5.1) and the native Body
rules (YACAL 5.4.11). Each test states the sentence it rests on."""
from __future__ import annotations

from pathlib import Path

import pytest

from yacal_validator.schemas import SCHEMA_FILES
from yacal_validator.validator import validate

_POLICY = """\
Policy:
  PolicyId: "urn:example:yacal:policy:reading"
  Version: "1.0"
  CombiningAlgId: "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"
{extra}  CombinerInput:
    - Rule:
        Id: r1
        Effect: Permit
"""

_REQUEST = """\
Request:
  RequestEntity:
    - Category: "urn:oasis:names:tc:acal:1.0:attribute-category:resource"
{entity}"""


@pytest.fixture(scope="module")
def schema_paths(store):
    return {
        "structure": store.resolve(SCHEMA_FILES["core_structure"]),
        "constraints": store.resolve(SCHEMA_FILES["core_constraints"]),
        "xpath": store.resolve(SCHEMA_FILES["xpath_structure"]),
        "jsonpath": store.resolve(SCHEMA_FILES["jsonpath_structure"]),
    }


@pytest.fixture
def run(tmp_path, schema_paths):
    def _run(text: str):
        path = tmp_path / "doc.yaml"
        path.write_text(text, encoding="utf-8")
        return validate(
            path,
            core_structure_path=schema_paths["structure"],
            core_constraints_path=schema_paths["constraints"],
            xpath_structure_path=schema_paths["xpath"],
            jsonpath_structure_path=schema_paths["jsonpath"],
        )
    return _run


def _errors(result) -> list[str]:
    return [i.rule_id for i in result.issues if i.severity.value == "error"]


def _body(lines: str) -> str:
    return _REQUEST.format(entity="      Content:\n        Body:\n" + lines)


# --- 5.1.2 Core Schema ---------------------------------------------------------------------

def test_unquoted_date_is_a_string_not_a_date(run):
    # 5.1.2: "unquoted scalars like 2026-03-23 are resolved as strings (not dates)".
    result = run(_REQUEST.format(entity=(
        "      RequestAttribute:\n"
        "        - AttributeId: \"urn:example:yacal:resource:d\"\n"
        "          DataType: \"urn:oasis:names:tc:acal:1.0:data-type:date\"\n"
        "          Value: [2026-03-23]\n")))
    assert result.valid, _errors(result)


def test_octal_integer_is_an_integer(run):
    # 5.1.2 table: 0o[0-7]+ resolves to an integer; 5.3.2: it "denotes the ACAL integer of its
    # value" (a generator SHOULD write decimal, which is not a validity rule).
    result = run(_POLICY.format(extra="  MaxDelegationDepth: 0o7\n"))
    assert result.valid, _errors(result)


def test_leading_zero_decimal_is_an_integer(run):
    # 5.1.2: "010 is resolved as the integer 10 (not octal 8)".
    result = run(_POLICY.format(extra="  MaxDelegationDepth: 010\n"))
    assert result.valid, _errors(result)


def test_keys_are_compared_as_yaml_values(run):
    # YAML 1.2.2 requires mapping keys to be unique; 0x10 and 16 are the same integer.
    result = run(_body("          0x10: a\n          16: b\n"))
    assert "yaml:duplicate-key" in _errors(result)


def test_plain_and_quoted_spellings_of_one_string_key_are_duplicates(run):
    result = run(_body("          a: 1\n          \"a\": 2\n"))
    assert "yaml:duplicate-key" in _errors(result)


# --- 5.4.11 native Body --------------------------------------------------------------------

def test_null_below_body_root_is_content(run):
    # 5.4.11: "Below the root, a YACAL processor SHALL accept a null in any Core Schema spelling".
    result = run(_body("          a: null\n          b: ~\n          c:\n          d: [1, ~]\n"))
    assert result.valid, _errors(result)


def test_non_string_keys_below_body_root_are_content_and_distinct(run):
    # 5.4.11: "... and a non-string key". 1 and true are different YAML values.
    result = run(_body("          1: one\n          true: yes\n          ~: nothing\n"))
    assert result.valid, _errors(result)


def test_merge_key_spelling_below_body_root_is_a_string_key(run):
    # 5.1.4 / 5.4.11: "a key spelled << is a string key".
    result = run(_body("          <<: {k: 1}\n          other: 1\n"))
    assert result.valid, _errors(result)


def test_tag_in_body_is_rejected(run):
    # 5.4.11: a native Body "SHALL NOT contain an explicit YAML tag, an anchor or an alias".
    result = run(_body("          blob: !!binary \"aGVsbG8=\"\n"))
    assert "yaml:disallowed-tag" in _errors(result)


def test_anchor_in_body_is_rejected(run):
    result = run(_body("          a: &x 1\n          b: *x\n"))
    assert "yaml:disallowed-anchor" in _errors(result)


def test_null_outside_body_is_rejected(run):
    # 5.1.4: nulls are prohibited "except below the root of a native application/yaml Body".
    result = run(_POLICY.format(extra="  Description: ~\n"))
    assert "yaml:null-value" in _errors(result)


def test_non_string_key_outside_body_is_rejected(run):
    result = run(_POLICY.format(extra="  1: one\n"))
    assert "yaml:non-string-key" in _errors(result)


# --- Limits of this validator --------------------------------------------------------------

def test_integer_beyond_conversion_limit_leaves_the_run_incomplete(run):
    # Not a syntax error: the document is valid YAML; this validator cannot convert the value.
    result = run(_POLICY.format(extra=f"  MaxDelegationDepth: {'9' * 5000}\n"))
    assert "parse:yaml-syntax" not in _errors(result)
    assert result.incomplete
    assert any(i.rule_id == "yaml:integer-not-evaluated" for i in result.issues)


def test_folded_block_scalar_body_is_its_folded_text(run):
    # YAML 1.2.2 folding: line breaks become spaces; the document text is well-formed XML.
    result = run(_REQUEST.format(entity=(
        "      Content:\n        MediaType: \"application/xml\"\n        Body: >\n"
        "          <record id=\"P-1\">\n          <ward>cardiology</ward></record>\n")))
    assert result.valid, _errors(result)


def test_float_max_delegation_depth_is_not_an_integer(run):
    # YACAL 5.4.4.5: "A YAML float scalar SHALL NOT represent LiteralIntegerType".
    assert "yacal:integer-scalar" in _errors(run(_POLICY.format(extra="  MaxDelegationDepth: 3.0\n")))


def test_nesting_beyond_the_reader_leaves_the_run_incomplete(run):
    result = run(_body("          x: " + "[" * 3000 + "]" * 3000 + "\n"))
    assert result.incomplete and result.valid
