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
    ("integer-sum", 1, 1),
    ("double-sum", 1, 1),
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
    ("double-average", (BAG, SINGLE), SINGLE),
    ("all-of-any", (FUNCTION, BAG, BAG), SINGLE),
    ("xpath-node-match", (SINGLE, SINGLE), SINGLE),
])
def test_argument_kinds(name, kinds, returns):
    sig: Signature = SIGNATURES[f"urn:oasis:names:tc:acal:1.0:function:{name}"]
    assert tuple(sig.kind_at(i) for i in range(len(kinds))) == kinds
    assert sig.returns == returns


FN = "urn:oasis:names:tc:acal:1.0:function:"

# Families whose value types the spec leaves open: the higher-order functions take their
# types from the applied function, and is-empty takes a bag of any type.
_OPEN = {"any-of", "all-of", "any-of-any", "all-of-any", "any-of-all", "all-of-all", "map",
         "is-empty", "is-not-empty"}


def test_every_value_position_has_a_type_unless_the_spec_leaves_it_open():
    for fid, sig in SIGNATURES.items():
        name = fid[len(FN):]
        if name in _OPEN:
            continue
        positions = len(sig.required) + len(sig.optional) + (1 if sig.rest else 0)
        assert all(sig.type_at(i) for i in range(positions)), name
        assert sig.return_type, name


@pytest.mark.parametrize("name, types, returns", [
    ("integer-add", ("integer", "integer", "integer"), "integer"),
    ("anyURI-starts-with", ("anyURI", "string"), "boolean"),
    ("string-regexp-match", ("string", "string"), "boolean"),
    ("ipAddress-regexp-match", ("ipAddress", "string"), "boolean"),
    ("dateTime-add-dayTimeDuration", ("dateTime", "dayTimeDuration"), "dateTime"),
    ("integer-average", ("integer", "double"), "double"),
    ("n-of", ("integer", "boolean", "boolean"), "boolean"),
    ("string-bag-size", ("string",), "integer"),
    ("access-permitted", ("anyURI", "entity"), "boolean"),
    ("xpath-node-count", ("xpathExpression",), "integer"),
])
def test_data_types(name, types, returns):
    sig = SIGNATURES[FN + name]
    assert tuple(sig.type_at(i) for i in range(len(types))) == types
    assert sig.return_type == returns
