"""Shared fixtures for acal-validator tests.

The spec checkout is found as in the validators' tests: ACAL_SPEC_DIR, or ../xacml-spec
beside the repo. Tests that need it are skipped when it is absent.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SPEC_DIR = Path(os.environ.get("ACAL_SPEC_DIR", REPO.parent / "xacml-spec"))


@pytest.fixture
def local_spec(tmp_path, monkeypatch):
    """Run from a directory whose config points every validator at the local checkout."""
    if not SPEC_DIR.is_dir():
        pytest.skip(f"Spec directory not found: {SPEC_DIR}  (set ACAL_SPEC_DIR to override)")
    # acal-validate reads acal-validator.toml; the direct validators it is compared with
    # read their own files.
    for tool in ("acal", "yacal", "jacal", "xacml"):
        (tmp_path / f"{tool}-validator.toml").write_text(
            f'[schemas]\nsource = "{SPEC_DIR.as_posix()}"\n', encoding="utf-8"
        )
    monkeypatch.chdir(tmp_path)
    return tmp_path
