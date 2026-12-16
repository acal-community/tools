"""The AuthzForce XACML 3.0 test corpus, converted to XACML 4.0, JACAL and YACAL.

Every case gives the outcome expectations.toml says, or by default converts, passes all three
validators, and reads back the same in each serialization and as the source. Skipped unless the
corpus has been fetched (python corpus/fetch.py) and the spec is checked out (ACAL_SPEC_DIR or
../xacml-spec).
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

import pytest

import fetch
from harness import SPEC_DIR, Case, Judge, cases
from harness import check as _check

EXPECTATIONS = tomllib.loads((Path(__file__).parent / "expectations.toml").read_text(encoding="utf-8"))
RESOURCES = fetch.resources()
CASES = cases(RESOURCES) if RESOURCES.is_dir() else []


@pytest.fixture(scope="module")
def judge() -> Judge:
    if not SPEC_DIR.is_dir():
        pytest.skip(f"spec not found under {SPEC_DIR}")
    return Judge()


def test_corpus_is_fetched():
    if not RESOURCES.is_dir():
        message = f"corpus not fetched: python corpus/fetch.py (looked in {RESOURCES})"
        if os.environ.get("CORPUS_REQUIRED"):
            pytest.fail(message)
        pytest.skip(message)
    assert len(CASES) > 400


def test_every_listed_case_exists():
    if not CASES:
        pytest.skip("corpus not fetched")
    ids = {c.id for c in POLICY_CASES} | {c.id + "#request" for c in REQUEST_CASES}
    assert sorted(set(EXPECTATIONS) - ids) == []


POLICY_CASES = [c for c in CASES if c.root is not None]
REQUEST_CASES = [c for c in CASES if c.request is not None]


@pytest.mark.parametrize("case", POLICY_CASES, ids=[c.id for c in POLICY_CASES])
def test_case(case: Case, judge: Judge):
    expected = EXPECTATIONS.get(case.id)
    if expected is None:
        assert not case.suite_expects_invalid, (
            "the suite expects this policy to be rejected: list it in expectations.toml with "
            "what ACAL makes of it and why")
        expected = {"expect": "pass"}
    _check(judge.judge(case), expected)
    if "accepted" in expected:
        # Refused by default as a semantic change; with the opt-in it must convert as stated.
        _check(judge.judge(case, accept_semantic_changes=True), {"expect": expected["accepted"]})


@pytest.mark.parametrize("case", REQUEST_CASES, ids=[c.id + "#request" for c in REQUEST_CASES])
def test_request(case: Case, judge: Judge):
    """The case's request converts to XACML 4.0, JACAL and YACAL too, losslessly."""
    expected = EXPECTATIONS.get(case.id + "#request")
    if expected is None:
        assert not case.suite_expects_invalid_request, (
            "the suite expects this request to be rejected: list it in expectations.toml as "
            "'<case>#request' with what ACAL makes of it and why")
        expected = {"expect": "pass"}
    _check(judge.judge_request(case), expected)
