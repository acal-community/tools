"""Test configuration.

Tests that read the specification's files (schemas, constraint catalog, predefined short
identifier sets) look for a checkout of the specification beside this repository
(../xacml-spec), or ACAL_SPEC_DIR. Use a checkout at the pinned release tag (v1.0-csd02), as CI
does; tests that need it are skipped when it is absent.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

_DEFAULT_SPEC_DIR = Path(__file__).resolve().parents[2].parent / "xacml-spec"
SPEC_DIR = Path(os.environ.get("ACAL_SPEC_DIR", _DEFAULT_SPEC_DIR))


@pytest.fixture
def spec_dir() -> Path:
    if not (SPEC_DIR / "acal-core-json-v1.0-schema.json").is_file():
        pytest.skip(f"Spec directory not found: {SPEC_DIR} (set ACAL_SPEC_DIR)")
    return SPEC_DIR
