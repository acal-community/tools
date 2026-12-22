"""Decisions of converted policies, judged against the suites' own expected responses.

Each case's policy, referenced policies and request are converted with acal-core, then evaluated
by acal-pdp, and the Decision is compared with the case's expected Response: the OASIS XACML 1.x
and 2.0 conformance suites' and AuthzForce's XACML 3.0 tests. Their expected responses were
written independently of this project, so they check the evaluator's reading of the
specification, and the conversion, where tests written from the same reading could not.

A case agrees, or its difference is accounted for:

- the evaluation reached a function or object type the evaluator does not implement yet (a gap)
  or an optional one it does not support; the decision must then be Indeterminate, so a gap
  never passes for a result;
- or it is listed in ``EXPLAINED`` with the reason. A listed case that agrees fails the test, so
  the list cannot go stale.

A case the converter refuses is not evaluated (test_oasis.py and test_authzforce.py judge
conversion).
"""
from __future__ import annotations

import os
import re
import sys
import warnings
from pathlib import Path

import pytest

import fetch
from harness import SPEC_DIR, oasis_cases

# Differences that are not the evaluator's, each with its reason.
EXPLAINED = {
    # The test needs a context handler that fetches an attribute the request does not carry
    # (a PIP); this evaluator has none.
    "IIA002": "attribute from an external source",
    # XACML 1.0's policy-combining deny-overrides counts an Indeterminate child as Deny; ACAL's
    # deny-overrides does not (Annex E.2). The converter reports the difference.
    "IID008": "legacy deny-overrides, reported by the converter",
    "IIIA016": "legacy deny-overrides, reported by the converter",
    # AuthzForce expects NaN to equal NaN; ACAL Section 8.6 makes double-equal false when either
    # argument is NaN.
    "conformance/xacml-3.0-from-2.0-ct/mandatory/IIC350": "NaN is not equal to itself (Section 8.6)",
    "conformance/xacml-3.0-from-2.0-ct/mandatory/IIC358": "NaN is not equal to itself (Section 8.6)",
    # The request's x500Name values ("  cn=Anne,OU=Sun Labs, o=Sun, c=US") are outside the
    # RFC 4514 syntax that ACAL Annex C.2.1 makes the lexical space (spaces before the name and
    # after the separators), so reading them is a syntax error; the converter carries them over
    # unchanged, and the validators do not check x500Name values.
    "IIC158": "x500Name values outside RFC 4514 syntax (Annex C.2.1)",
    "IIC160": "x500Name values outside RFC 4514 syntax (Annex C.2.1)",
    "conformance/xacml-3.0-from-2.0-ct/mandatory/IIC158": "x500Name values outside RFC 4514 syntax (Annex C.2.1)",
    "conformance/xacml-3.0-from-2.0-ct/mandatory/IIC160": "x500Name values outside RFC 4514 syntax (Annex C.2.1)",
}

SUITES = {
    "oasis-xacml1": fetch.suite("oasis-xacml1"),
    "oasis-xacml2": fetch.suite("oasis-xacml2"),
    "authzforce": fetch.suite("authzforce"),
}


def _expected(response: Path) -> str | None:
    text = response.read_text(encoding="utf-8", errors="replace")
    found = re.findall(r"<Decision>\s*(\w+)\s*</Decision>", text)
    return found[0] if len(found) == 1 else None


def _oasis(directory: Path) -> list[tuple[str, Path, tuple[Path, ...], Path, str]]:
    out = []
    for case in oasis_cases(directory) if directory.is_dir() else []:
        if "/" in case.id or case.request is None:
            continue  # several initial policies (IID029, IID030): no single entry point
        response = directory / f"{case.id}Response.xml"
        expected = _expected(response) if response.is_file() else None
        if expected:
            out.append((case.id, case.root, case.references, case.request, expected))
    return out


def _authzforce(directory: Path) -> list[tuple[str, Path, tuple[Path, ...], Path, str]]:
    out = []
    for response in sorted(directory.rglob("Response.xml")) if directory.is_dir() else []:
        case = response.parent
        root, request = case / "Policy.xml", case / "Request.xml"
        expected = _expected(response)
        if not (root.is_file() and request.is_file() and expected):
            continue
        refs = tuple(sorted(p for p in case.glob("*.xml")
                            if p.name not in ("Policy.xml", "Request.xml", "Response.xml")))
        out.append((str(case.relative_to(directory)), root, refs, request, expected))
    return out


CASES = {
    "oasis-xacml1": _oasis(SUITES["oasis-xacml1"]),
    "oasis-xacml2": _oasis(SUITES["oasis-xacml2"]),
    "authzforce": _authzforce(SUITES["authzforce"]),
}
PARAMS = [(source, *case) for source, cases in CASES.items() for case in cases]


@pytest.fixture(scope="module")
def spec():
    pytest.importorskip("acal_pdp")
    if not (SPEC_DIR / "acal-core-json-v1.0-identifiers.json").is_file():
        pytest.skip(f"spec not found under {SPEC_DIR}")
    from acal_pdp.loader import Spec
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    return Spec(str(SPEC_DIR))


@pytest.mark.parametrize("source", sorted(SUITES))
def test_suite_is_present(source):
    if not CASES[source]:
        message = f"{source} not fetched: python corpus/fetch.py"
        if os.environ.get("CORPUS_REQUIRED"):
            pytest.fail(message)
        pytest.skip(message)


FORMATS = {"jacal": ".json", "yacal": ".yaml", "xacml": ".xml"}


@pytest.mark.parametrize("source,case_id,root,refs,request_file,expected", PARAMS,
                         ids=[f"{p[0]}:{p[1]}" for p in PARAMS])
def test_decision(spec, tmp_path, source, case_id, root, refs, request_file, expected):
    """The case through acal-evaluate's own path: each converted document is written out, then
    detected, validated and read by acal-pdp's loader, as the command does. JACAL is validated
    (test_oasis.py and test_authzforce.py validate all three serializations); YACAL and XACML
    4.0 are read the same way and must give the same decision."""
    from acal_core.readers import load_with_report
    from acal_core.writers import write_to_string
    from acal_pdp.config import Config
    from acal_pdp.loader import load
    from acal_pdp.pdp import assemble, evaluate, request_of

    models = []
    for path in (root, *refs, request_file):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model, _ = load_with_report(str(path), "xacml")
        except ValueError as exc:
            pytest.skip(f"the converter refuses {path.name}: {exc}")
        models.append(model)

    decisions: dict[str, tuple] = {}
    for fmt, ext in FORMATS.items():
        paths = []
        for i, model in enumerate(models):
            out_path = tmp_path / f"{fmt}-{i}{ext}"
            out_path.write_text(write_to_string(model, fmt), encoding="utf-8")
            paths.append(out_path)
        policy_path, ref_paths, request_path = paths[0], paths[1:-1], paths[-1]
        validate = fmt == "jacal"
        policy = load(policy_path, ref_paths, spec, validate)
        request = load(request_path, [], spec, validate)
        included = [load(p, [policy_path, *(q for q in ref_paths if q != p)], spec, validate)
                    for p in ref_paths]
        invalid = [d for d in (policy, request, *included) if d.validation.state == "invalid"]
        if invalid:
            # acal-evaluate refuses it (exit 1); test_oasis.py and test_authzforce.py hold the
            # expectation for the conversion itself.
            pytest.skip(f"the converted {invalid[0].path.name} is not valid ACAL")
        sets = spec.short_id_sets()
        bundle = assemble(policy, included, sets)
        if bundle.entry is None and bundle.policies:
            # A converted policy that needs its own short identifier set comes as a Bundle
            # without an entry point; the case's root policy is the entry point (--entry).
            bundle.entry = {"Id": bundle.policies[0]["PolicyId"]}
        out = evaluate(request_of(request, sets), bundle, Config(now="2026-12-20T10:00:00Z"))
        result = out.response["Result"][0]
        decisions[fmt] = (result["Decision"], result["Status"]["StatusCode"]["Value"],
                          tuple(out.findings.gaps), tuple(out.findings.unsupported))
    assert len(set(decisions.values())) == 1, decisions  # every hub serialization alike

    got, _, gaps, unsupported = decisions["jacal"]
    reason = EXPLAINED.get(case_id)
    if gaps or unsupported:
        assert got == "Indeterminate", (gaps, unsupported)
        return
    if reason is not None:
        assert got != expected, f"{case_id} now agrees: remove it from EXPLAINED ({reason})"
        return
    assert got == expected
