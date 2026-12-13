"""Where the schemas come from: a local checkout read in place, or the pinned release."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from jacal_validator.cli import main
from jacal_validator.schemas import SCHEMA_FILES, SchemaStore

POLICY = Path(__file__).parent / "fixtures" / "valid" / "ex01-rule-simple-permit.json"
PINNED_COMMIT = "4313f0fa80af8a0be3ba14b1f47491d51bfa5c03"


def test_a_local_source_is_read_in_place_not_copied(spec_dir):
    store = SchemaStore(source=str(spec_dir), branch="local")
    path = store.resolve(SCHEMA_FILES["core_structure"])
    assert path == spec_dir / SCHEMA_FILES["core_structure"]


def test_a_local_source_is_reported(spec_dir, tmp_path, monkeypatch):
    (tmp_path / "jacal-validator.toml").write_text(
        f'[schemas]\nsource = "{spec_dir.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, [str(POLICY)])
    assert result.exit_code == 0, result.output
    assert f"Schemas: {spec_dir.as_posix()} (local)" in result.output


@pytest.mark.parametrize("branch, shown, fetched, warned", [
    ("v1.0-csd02", f"v1.0-csd02 (commit {PINNED_COMMIT[:12]})", PINNED_COMMIT, False),
    ("main", "main", "main", True),
])
def test_the_pinned_release_is_fetched_by_commit_and_others_warn(
    spec_dir, tmp_path, monkeypatch, branch, shown, fetched, warned
):
    """No network: resolve() serves files from the checkout and records the reference."""
    refs = []

    def resolve(self, name):
        refs.append(self.branch)
        path = spec_dir / name
        if not path.exists():
            raise FileNotFoundError(name)
        return path

    monkeypatch.setattr(SchemaStore, "resolve", resolve)
    (tmp_path / "jacal-validator.toml").write_text(
        f'[schemas]\nsource = "https://github.com/oasis-tcs/xacml-spec"\nbranch = "{branch}"\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, ["--json", str(POLICY)])
    data = json.loads(result.output)
    assert data["schema_source"] == f"https://github.com/oasis-tcs/xacml-spec @ {shown}"
    assert set(refs) == {fetched}
    assert ("schemas:unpinned-reference" in [i["rule_id"] for i in data["issues"]]) is warned


def test_a_missing_profile_schema_is_a_tool_error(spec_dir, tmp_path, monkeypatch):
    """A local checkout without the JSONPath profile schema: exit 2, naming the file."""
    partial = tmp_path / "spec"
    partial.mkdir()
    for key, name in SCHEMA_FILES.items():
        if key != "jsonpath_structure" and (spec_dir / name).exists():
            (partial / name).write_bytes((spec_dir / name).read_bytes())
    (tmp_path / "jacal-validator.toml").write_text(
        f'[schemas]\nsource = "{partial.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, [str(POLICY)])
    assert result.exit_code == 2
    assert SCHEMA_FILES["jsonpath_structure"] in result.output
    assert "--refresh-schemas" not in result.output  # a local source has nothing to refresh


@pytest.mark.parametrize("name, content, command", [
    ("policy.json", '<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema"/>', "xacml-validate"),
    ("policy.yaml", "Policy:\n  PolicyId: x\n", "yacal-validate"),
])
def test_another_serialization_is_refused_by_content(tmp_path, name, content, command):
    doc = tmp_path / name
    doc.write_text(content, encoding="utf-8")
    result = CliRunner().invoke(main, [str(doc)])
    assert result.exit_code == 2
    assert command in result.stderr


def test_the_policy_is_accepted_whatever_its_extension(spec_dir, tmp_path, monkeypatch):
    (tmp_path / "jacal-validator.toml").write_text(
        f'[schemas]\nsource = "{spec_dir.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    doc = tmp_path / "policy.txt"
    doc.write_bytes(POLICY.read_bytes())
    result = CliRunner().invoke(main, [str(doc)])
    assert result.exit_code == 0, result.output


def test_json_with_a_leading_comment_is_reported_as_json(spec_dir, tmp_path, monkeypatch):
    """A leading // comment is JSON written with comments, not YAML: the JSON validator
    reports the comment instead of refusing the file as another serialization."""
    (tmp_path / "jacal-validator.toml").write_text(
        f'[schemas]\nsource = "{spec_dir.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    doc = tmp_path / "commented.json"
    doc.write_text("// a comment\n" + POLICY.read_text(encoding="utf-8"), encoding="utf-8")
    result = CliRunner().invoke(main, ["--json", str(doc)])
    assert result.exit_code == 1, result.output
    assert "json:comment" in [i["rule_id"] for i in json.loads(result.stdout)["issues"]]
