"""The OASIS conformance tests for XACML 1.0/1.1 and 2.0, converted to XACML 4.0, JACAL and YACAL.

Each suite's tests give the outcome expectations-oasis.toml says (one table for both: the suites
expect the same responses), or by default convert, pass all three validators, and read back the
same in each serialization and as the source. Each test's 1.x and 2.0 documents, where both
convert, must also read the same in ACAL: the two versions are an oracle for each other's reader.

Skipped unless the suites have been fetched (python corpus/fetch.py) and the spec is checked out.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

import pytest

import fetch
from harness import SPEC_DIR, Case, Judge, check, cross_version_form, oasis_cases

EXPECTATIONS = tomllib.loads(
    (Path(__file__).parent / "expectations-oasis.toml").read_text(encoding="utf-8"))
CROSS_VERSION = EXPECTATIONS.pop("cross-version")
SUITES = {"1.x": fetch.suite("oasis-xacml1"), "2.0": fetch.suite("oasis-xacml2")}
CASES = {v: oasis_cases(d) if d.is_dir() else [] for v, d in SUITES.items()}

POLICIES = [(v, c) for v, cases in CASES.items() for c in cases]
# One request per test, though several initial policies may share it.
REQUESTS = [(v, c) for v, cases in CASES.items()
            for c in {c.id.split("/")[0]: c for c in cases if c.request}.values()]


@pytest.fixture(scope="module")
def judge() -> Judge:
    if not SPEC_DIR.is_dir():
        pytest.skip(f"spec not found under {SPEC_DIR}")
    return Judge()


@pytest.mark.parametrize("version", sorted(SUITES))
def test_suite_is_fetched(version):
    if not CASES[version]:
        message = (f"XACML {version} conformance suite not fetched: python corpus/fetch.py "
                   f"(looked in {SUITES[version]})")
        if os.environ.get("CORPUS_REQUIRED"):
            pytest.fail(message)
        pytest.skip(message)
    assert len(CASES[version]) > 370


def test_every_listed_test_exists():
    if not all(CASES.values()):
        pytest.skip("suites not fetched")
    ids = {c.id for _, c in POLICIES} | {c.id.split("/")[0] + "#request" for _, c in REQUESTS}
    assert sorted(set(EXPECTATIONS) - ids) == []


@pytest.mark.parametrize("version, case", POLICIES, ids=[f"{v}:{c.id}" for v, c in POLICIES])
def test_policy(version: str, case: Case, judge: Judge):
    expected = EXPECTATIONS.get(case.id) or EXPECTATIONS.get(case.id.split("/")[0])
    if expected is None:
        assert not case.suite_expects_invalid, (
            "the suite says this policy is defective: list it in expectations-oasis.toml with "
            "what ACAL makes of it and why")
        expected = {"expect": "pass"}
    check(judge.judge(case), expected)
    if "accepted" in expected:
        check(judge.judge(case, accept_semantic_changes=True), {"expect": expected["accepted"]})


@pytest.mark.parametrize("version, case", REQUESTS,
                         ids=[f"{v}:{c.id.split('/')[0]}#request" for v, c in REQUESTS])
def test_request(version: str, case: Case, judge: Judge):
    expected = EXPECTATIONS.get(case.id.split("/")[0] + "#request", {"expect": "pass"})
    check(judge.judge_request(case), expected)


def _documents() -> list[str]:
    if not all(d.is_dir() for d in SUITES.values()):
        return []
    names = {p.name for p in SUITES["1.x"].glob("I*.xml")} & {p.name for p in SUITES["2.0"].glob("I*.xml")}
    return sorted(n for n in names if not n.endswith("Response.xml"))


DOCUMENTS = _documents()


@pytest.mark.parametrize("name", DOCUMENTS)
def test_versions_agree(name: str):
    """A test's 1.x and 2.0 documents mean the same, so they must read the same in ACAL."""
    forms = []
    for suite in SUITES.values():
        try:
            forms.append(cross_version_form(suite / name))
        except ValueError:
            forms.append(None)  # refused; the policy and request tests judge refusals
    if None in forms:
        assert forms == [None, None], f"{name} converts from one version and not the other"
        return
    if name in CROSS_VERSION:
        assert forms[0] != forms[1], f"{name} is listed as differing, but now agrees"
        return
    assert forms[0] == forms[1], name


def test_every_listed_difference_exists():
    if not DOCUMENTS:
        pytest.skip("suites not fetched")
    assert sorted(set(CROSS_VERSION) - set(DOCUMENTS)) == []
