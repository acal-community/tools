"""acal-validate runs the matching validator, and behaves exactly as that validator does."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from acal_validator.cli import main as acal_validate
from jacal_validator.cli import main as jacal_validate
from xacml_validator.cli import main as xacml_validate
from yacal_validator.cli import main as yacal_validate

REPO = Path(__file__).resolve().parents[2]
YACAL = REPO / "yacal-validator" / "tests" / "fixtures"
JACAL = REPO / "jacal-validator" / "tests" / "fixtures"
XACML = REPO / "xacml-validator" / "tests" / "fixtures"


def _first(directory: Path, pattern: str) -> Path:
    return sorted(directory.glob(pattern))[0]


CASES = [
    (yacal_validate, _first(YACAL / "valid", "*.yaml"), 0),
    (yacal_validate, _first(YACAL / "invalid", "*.yaml"), 1),
    (yacal_validate, YACAL / "incomplete" / "inc01-policy-external-policy-ref.yaml", 2),
    (jacal_validate, _first(JACAL / "valid", "*.json"), 0),
    (jacal_validate, _first(JACAL / "invalid", "*.json"), 1),
    (jacal_validate, _first(JACAL / "incomplete", "*.json"), 2),
    (xacml_validate, _first(XACML / "valid", "*.xml"), 0),
    (xacml_validate, _first(XACML / "invalid", "*.xml"), 1),
    (xacml_validate, XACML / "incomplete" / "external-shared-variable.xml", 2),
]


@pytest.mark.parametrize("output", [[], ["--json"]], ids=["human", "json"])
@pytest.mark.parametrize(
    "direct, policy, code", CASES, ids=[f"{c[1].parent.name}/{c[1].name}" for c in CASES]
)
def test_same_output_and_exit_code_as_the_validator_itself(local_spec, direct, policy, code, output):
    runner = CliRunner()
    expected = runner.invoke(direct, [*output, str(policy)])
    actual = runner.invoke(acal_validate, [*output, str(policy)])
    assert expected.exit_code == code, expected.output
    assert actual.exit_code == expected.exit_code
    assert actual.stdout == expected.stdout


def test_content_decides_not_the_extension(local_spec):
    """XACML 4.0 saved as .json is validated as XACML 4.0. xacml-validate alone refuses it
    by its extension; acal-validate identifies it by its content."""
    policy = local_spec / "policy.json"
    shutil.copy(XACML / "valid" / "policy-simple.xml", policy)
    result = CliRunner().invoke(acal_validate, [str(policy)])
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("PASS  XACML 4.0 (XML)")


def test_a_yaml_file_opening_with_a_brace_is_yacal(local_spec):
    policy = local_spec / "policy.yaml"
    policy.write_text('{"Policy": {}}\n', encoding="utf-8")
    result = CliRunner().invoke(acal_validate, [str(policy)])
    assert "YACAL" in result.stdout
    assert "JACAL" not in result.stdout


def test_format_option_skips_detection(local_spec):
    policy = local_spec / "policy.txt"
    shutil.copy(_first(JACAL / "valid", "*.json"), policy)
    result = CliRunner().invoke(acal_validate, ["--format", "jacal", str(policy)])
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("PASS  JACAL")


@pytest.mark.parametrize("content, language", [
    ("permit (principal, action, resource);\n", "Cedar"),
    ("namespace example {\n  policy p {\n    apply denyOverrides\n  }\n}\n", "ALFA"),
])
def test_a_foreign_language_is_pointed_at_acal_convert(local_spec, content, language):
    policy = local_spec / "policy.txt"
    policy.write_text(content, encoding="utf-8")
    result = CliRunner().invoke(acal_validate, [str(policy)])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert language in result.stderr and "acal-convert" in result.stderr


def test_an_empty_file_is_a_tool_error(local_spec):
    policy = local_spec / "empty.yaml"
    policy.write_text("", encoding="utf-8")
    result = CliRunner().invoke(acal_validate, [str(policy)])
    assert result.exit_code == 2
    assert "empty" in result.stderr


def test_proposal_is_refused_for_xml(local_spec):
    result = CliRunner().invoke(
        acal_validate, ["--proposal", "metadata", str(XACML / "valid" / "policy-simple.xml")]
    )
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "--proposal" in result.stderr


def test_include_reaches_the_xml_validator(local_spec):
    doc = str(XACML / "incomplete" / "external-shared-variable.xml")
    assert CliRunner().invoke(acal_validate, [doc]).exit_code == 2
    result = CliRunner().invoke(
        acal_validate, ["--include", str(XACML / "include" / "shared-variable.xml"), doc]
    )
    assert result.exit_code == 0, result.output


def test_one_configuration_file_serves_every_serialization(local_spec):
    """acal-validator.toml is the only file acal-validate reads; the validators' own files
    are ignored, even when they point somewhere that would fail."""
    for tool in ("yacal", "jacal", "xacml"):
        (local_spec / f"{tool}-validator.toml").write_text(
            '[schemas]\nsource = "/nonexistent/spec"\n', encoding="utf-8"
        )
    for policy in (_first(YACAL / "valid", "*.yaml"), _first(JACAL / "valid", "*.json")):
        result = CliRunner().invoke(acal_validate, [str(policy)])
        assert result.exit_code == 0, result.output
    xml = CliRunner().invoke(acal_validate, [str(XACML / "valid" / "policy-simple.xml")])
    assert xml.exit_code == 0 and xml.stdout.startswith("PASS  XACML 4.0 (XML)"), xml.output
    assert "Schemas: " in xml.stdout and "/nonexistent/spec" not in xml.stdout


def test_without_a_configuration_file_the_pinned_release_is_used(tmp_path, monkeypatch):
    """No acal-validator.toml: the default is the v1.0-csd02 release, fetched by its commit.
    The fetch itself is replaced by the local checkout, so no network is used."""
    from conftest import SPEC_DIR
    from xacml_validator.schemas import SchemaStore

    if not SPEC_DIR.is_dir():
        pytest.skip("spec checkout not found")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))  # no ~/.config/acal-validator/config.toml
    refs = []
    monkeypatch.setattr(
        SchemaStore, "resolve", lambda self, name: (refs.append(self.branch), SPEC_DIR / name)[1]
    )
    result = CliRunner().invoke(acal_validate, [str(XACML / "valid" / "policy-simple.xml")])
    assert result.exit_code == 0, result.output
    assert "v1.0-csd02 (commit 4313f0fa80af)" in result.stdout
    assert set(refs) == {"4313f0fa80af8a0be3ba14b1f47491d51bfa5c03"}


def test_json_with_a_leading_comment_goes_to_the_json_validator(local_spec):
    policy = local_spec / "commented.json"
    policy.write_text("/* note */\n" + _first(JACAL / "valid", "*.json").read_text(encoding="utf-8"),
                      encoding="utf-8")
    result = CliRunner().invoke(acal_validate, [str(policy)])
    assert result.exit_code == 1
    assert "JACAL" in result.stdout and "comments" in result.stdout


def test_a_cedar_file_with_a_long_comment_is_still_refused_as_cedar(local_spec):
    policy = local_spec / "commented.cedar"
    policy.write_text("// " + "x" * 300 + "\npermit (principal, action, resource);\n",
                      encoding="utf-8")
    result = CliRunner().invoke(acal_validate, [str(policy)])
    assert result.exit_code == 2
    assert "Cedar" in result.stderr and "acal-convert" in result.stderr
