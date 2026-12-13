"""The XACML 4.0 reader agrees with the published XACML 4.0 schemas.

XACML 4.0 is the hub, so the reader must accept exactly what the schemas accept. For every
XACML 4.0 fixture:

- a document the reader converts must pass the schemas;
- a document the reader refuses as not XACML 4.0 must fail them.

Before this test existed, two fixtures used elements that XACML 4.0 had removed, and the
reader converted them without complaint.

Needs xacml-validator, installed in CI, and a spec checkout: ACAL_SPEC_DIR, or
../xacml-spec beside the repo. Skipped without either, like the validators' own spec tests.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from acal_core.readers.xacml import XACML4ConformanceError, load as load_xacml

xacml_validator = pytest.importorskip("xacml_validator.validator")

FIXTURES = Path(__file__).parent / "fixtures" / "xacml4"
SPEC_DIR = Path(os.environ.get(
    "ACAL_SPEC_DIR", Path(__file__).resolve().parents[2].parent / "xacml-spec"
))


@pytest.fixture(scope="module")
def schema_paths():
    if not SPEC_DIR.is_dir():
        pytest.skip(f"Spec directory not found: {SPEC_DIR}  (set ACAL_SPEC_DIR to override)")
    from xacml_validator.schemas import SCHEMA_FILES

    return {
        "core_structure_path": SPEC_DIR / SCHEMA_FILES["core_structure"],
        "xpath_structure_path": SPEC_DIR / SCHEMA_FILES["xpath_structure"],
        "jsonpath_structure_path": SPEC_DIR / SCHEMA_FILES["jsonpath_structure"],
        "core_constraints_path": SPEC_DIR / SCHEMA_FILES["core_constraints"],
    }


@pytest.mark.parametrize("fixture", sorted(p.name for p in FIXTURES.glob("*.xml")))
def test_reader_and_schemas_agree(fixture, schema_paths):
    path = FIXTURES / fixture
    try:
        load_xacml(str(path))
        refused = None
    except XACML4ConformanceError as exc:
        refused = exc
    except ValueError:
        pytest.skip("refused for a reason other than conformance; covered by its own test")

    result = xacml_validator.validate(path, **schema_paths)
    # The schema layer only: these are reader fixtures, and the question is whether the reader
    # accepts what the XACML 4.0 schemas accept. The model rules are the validators' concern.
    errors = [i.message for i in result.issues
              if i.severity.value == "error" and (i.rule_id or "").startswith(("xsd:", "xml:"))]
    if refused is None:
        assert not errors, f"the reader accepts {fixture}, but the schemas reject it: {errors}"
    else:
        assert errors, (
            f"the reader refuses {fixture} as not XACML 4.0 ({refused}), "
            "but the schemas accept it"
        )
