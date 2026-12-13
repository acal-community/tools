"""Exit codes and output of the xacml-validate command."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from xacml_validator.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def run(spec_dir, tmp_path, monkeypatch):
    (tmp_path / "xacml-validator.toml").write_text(
        f'[schemas]\nsource = "{spec_dir.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    def invoke(*args: str):
        return CliRunner().invoke(main, ["--refresh-schemas", *args])

    return invoke


def test_valid_document_exits_0_pass(run):
    result = run(str(FIXTURES / "valid" / "policy-simple.xml"))
    assert result.exit_code == 0, result.output
    assert result.output.startswith("PASS  XACML 4.0 (XML)")


def test_include_completes_a_document(run):
    doc = str(FIXTURES / "incomplete" / "external-shared-variable.xml")
    assert run(doc).exit_code == 2
    result = run("--include", str(FIXTURES / "include" / "shared-variable.xml"), doc)
    assert result.exit_code == 0, result.output


def test_invalid_document_exits_1(run):
    result = run(str(FIXTURES / "invalid" / "key-duplicate-rule-id.xml"))
    assert result.exit_code == 1, result.output
    assert result.output.startswith("FAIL  XACML 4.0 (XML)")


def test_json_output(run):
    result = run("--json", str(FIXTURES / "invalid" / "assert-policy-issuer-empty.xml"))
    data = json.loads(result.output)
    assert data["valid"] is False
    assert data["format"] == "xacml"
    assert [i["rule_id"] for i in data["issues"]] == ["xsd:assert:EntityType"]


@pytest.mark.parametrize("name, content, command", [
    ("policy.json", '{"Policy": {}}', "jacal-validate"),
    ("policy.yaml", "Policy:\n  PolicyId: x\n", "yacal-validate"),
    ("policy.xml", '{"Policy": {}}', "jacal-validate"),
])
def test_another_serialization_is_refused_by_content(run, tmp_path, name, content, command):
    doc = tmp_path / name
    doc.write_text(content, encoding="utf-8")
    result = run(str(doc))
    assert result.exit_code == 2
    assert command in result.output


def test_xml_is_accepted_whatever_its_extension(run, tmp_path):
    doc = tmp_path / "policy.json"
    doc.write_text((FIXTURES / "valid" / "policy-simple.xml").read_text(encoding="utf-8"),
                   encoding="utf-8")
    result = run(str(doc))
    assert result.exit_code == 0, result.output
    assert result.output.startswith("PASS  XACML 4.0 (XML)")


def test_local_schema_source_is_reported(run, spec_dir):
    result = run(str(FIXTURES / "valid" / "policy-simple.xml"))
    assert f"Schemas: {spec_dir.as_posix()} (local)" in result.output
    assert "schemas:unpinned-reference" not in result.output


@pytest.mark.parametrize("branch, shown, fetched, warned", [
    ("v1.0-csd02", "v1.0-csd02 (commit 4313f0fa80af)", "4313f0fa80af8a0be3ba14b1f47491d51bfa5c03", False),
    ("main", "main", "main", True),
])
def test_a_moving_reference_draws_a_warning(
    spec_dir, tmp_path, monkeypatch, branch, shown, fetched, warned
):
    """The pinned release is fetched by its commit; anything else warns. Files come from the
    checkout, so no network is used."""
    from xacml_validator.schemas import SchemaStore

    refs = []
    monkeypatch.setattr(
        SchemaStore, "resolve", lambda self, name: (refs.append(self.branch), spec_dir / name)[1]
    )

    (tmp_path / "xacml-validator.toml").write_text(
        f'[schemas]\nsource = "https://github.com/oasis-tcs/xacml-spec"\nbranch = "{branch}"\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, ["--json", str(FIXTURES / "valid" / "policy-simple.xml")])
    data = json.loads(result.output)
    assert data["schema_source"] == f"https://github.com/oasis-tcs/xacml-spec @ {shown}"
    assert set(refs) == {fetched}
    assert ("schemas:unpinned-reference" in [i["rule_id"] for i in data["issues"]]) is warned
