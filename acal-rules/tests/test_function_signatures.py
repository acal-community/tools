"""The signature table covers exactly the functions the specifications define."""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from acal_rules.functions import BAG, FUNCTION, SIGNATURES, SINGLE, Signature

_DEFAULT_SPEC_DIR = Path(__file__).resolve().parents[3] / "xacml-spec"
SPEC_DIR = Path(os.environ.get("ACAL_SPEC_DIR", _DEFAULT_SPEC_DIR))

# Every function identifier the spec publishes, in the YAML identifier files (the JSON and
# XML files carry the same set; one serialization is enough to compare against).
IDENTIFIER_FILES = (
    "acal-core-yaml-v1.0-identifiers.yaml",
    "acal-xpath-yaml-v1.0-identifiers.yaml",
)
_FUNCTION_ID = re.compile(r'"(urn:oasis:names:tc:acal:1\.0:function:[^"]+)"')


def _spec_function_ids() -> set[str]:
    if not SPEC_DIR.is_dir():
        pytest.skip(f"Spec directory not found: {SPEC_DIR}  (set ACAL_SPEC_DIR to override)")
    ids: set[str] = set()
    for name in IDENTIFIER_FILES:
        path = SPEC_DIR / name
        assert path.is_file(), f"identifier file missing from the spec: {path}"
        ids |= set(_FUNCTION_ID.findall(path.read_text(encoding="utf-8")))
    assert ids, "no function identifiers found; has the identifier file format changed?"
    return ids


def test_every_spec_function_has_a_signature():
    missing = sorted(_spec_function_ids() - set(SIGNATURES))
    assert not missing, f"functions the spec defines with no signature: {missing}"


def test_no_signature_for_a_function_the_spec_does_not_define():
    invented = sorted(set(SIGNATURES) - _spec_function_ids())
    assert not invented, f"signatures for functions the spec does not define: {invented}"


@pytest.mark.parametrize("name, low, high", [
    ("string-equal", 2, 2),
    ("integer-add", 2, None),
    ("and", 0, None),
    ("n-of", 1, None),
    ("string-bag", 0, None),
    ("string-union", 2, None),
    ("integer-maximum", 1, 2),
    ("any-of", 2, None),
    ("all-of-all", 3, 3),
    ("string-substring", 3, 3),
])
def test_arity(name, low, high):
    sig = SIGNATURES[f"urn:oasis:names:tc:acal:1.0:function:{name}"]
    assert (sig.min_args, sig.max_args) == (low, high)


@pytest.mark.parametrize("name, kinds, returns", [
    ("string-one-and-only", (BAG,), SINGLE),
    ("string-is-in", (SINGLE, BAG), SINGLE),
    ("string-bag", (SINGLE, SINGLE), BAG),
    ("string-intersection", (BAG, BAG), BAG),
    ("double-sum", (BAG, SINGLE), SINGLE),
    ("all-of-any", (FUNCTION, BAG, BAG), SINGLE),
    ("xpath-node-match", (SINGLE, SINGLE), SINGLE),
])
def test_argument_kinds(name, kinds, returns):
    sig: Signature = SIGNATURES[f"urn:oasis:names:tc:acal:1.0:function:{name}"]
    assert tuple(sig.kind_at(i) for i in range(len(kinds))) == kinds
    assert sig.returns == returns
