"""How JACAL text is read: RFC 8259 JSON (JACAL 5)."""
from __future__ import annotations

import pytest

from jacal_validator.schemas import SCHEMA_FILES
from jacal_validator.validator import validate

_REQUEST = (
    '{"Request": {"RequestEntity": [{"Category": "urn:oasis:names:tc:acal:1.0:attribute-category:resource",'
    ' "RequestAttribute": [{"AttributeId": "urn:example:jacal:resource:x",'
    ' "DataType": "urn:oasis:names:tc:acal:1.0:data-type:%s", "Value": [%s]}]}]}}'
)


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
        path = tmp_path / "doc.json"
        path.write_text(text, encoding="utf-8")
        return validate(
            path,
            core_structure_path=schema_paths["structure"],
            core_constraints_path=schema_paths["constraints"],
            xpath_structure_path=schema_paths["xpath"],
            jsonpath_structure_path=schema_paths["jsonpath"],
        )
    return _run


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_bare_nan_and_infinity_are_not_json(run, token):
    # RFC 8259 has no such tokens; JACAL 5.2.2.1 item 3 requires the typed object form.
    result = run(_REQUEST % ("double", token))
    assert any(i.rule_id == "json:non-standard-number" for i in result.issues)
    assert not result.valid


def test_typed_infinity_is_valid(run):
    result = run(_REQUEST % ("double", '{"DataType": "urn:oasis:names:tc:acal:1.0:data-type:double", "Value": "INF"}'))
    assert result.valid, [i.message for i in result.issues]


def test_integer_beyond_conversion_limit_leaves_the_run_incomplete(run):
    result = run(_REQUEST % ("integer", "9" * 5000))
    assert not any(i.rule_id.startswith("parse:") for i in result.issues)
    assert result.incomplete


def test_nesting_beyond_the_parser_leaves_the_run_incomplete(run):
    # An input acceptance limit of this validator (ACAL 2.1.2), not a fault of the document.
    # Deep enough for every supported Python's parser: 3.15's json follows nesting until the C
    # stack runs out (20,000 levels parse there), where earlier versions stop at the recursion
    # limit.
    body = "[" * 1_000_000 + "]" * 1_000_000
    result = run('{"Request": {"RequestEntity": [{"Category": "urn:example:c", '
                 '"Content": {"Body": ' + body + '}}]}}')
    assert result.incomplete
    assert any(i.rule_id == "json:nesting-not-evaluated" for i in result.issues)
