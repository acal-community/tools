"""Where the schemas come from: a local checkout read in place, or the pinned release."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from yacal_validator.cli import main
from yacal_validator.schemas import SCHEMA_FILES, SchemaStore

POLICY = Path(__file__).parent / "fixtures" / "valid" / "ex01-rule-simple-permit.yaml"
PINNED_COMMIT = "4313f0fa80af8a0be3ba14b1f47491d51bfa5c03"


def test_a_local_source_is_read_in_place_not_copied(spec_dir):
    store = SchemaStore(source=str(spec_dir), branch="local")
    path = store.resolve(SCHEMA_FILES["core_structure"])
    assert path == spec_dir / SCHEMA_FILES["core_structure"]


def test_a_local_source_is_reported(spec_dir, tmp_path, monkeypatch):
    (tmp_path / "yacal-validator.toml").write_text(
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
    (tmp_path / "yacal-validator.toml").write_text(
        f'[schemas]\nsource = "https://github.com/oasis-tcs/xacml-spec"\nbranch = "{branch}"\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, ["--json", str(POLICY)])
    data = json.loads(result.output)
    assert data["schema_source"] == f"https://github.com/oasis-tcs/xacml-spec @ {shown}"
    assert set(refs) == {fetched}
    assert ("schemas:unpinned-reference" in [i["rule_id"] for i in data["issues"]]) is warned
