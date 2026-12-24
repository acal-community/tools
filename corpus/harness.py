"""Convert each AuthzForce XACML 3.0 test policy to XACML 4.0, JACAL and YACAL, and judge it.

For every case: read the policy with acal-core, write it in the three hub serializations,
validate each with its own validator (with the case's referenced policies, converted the same
way, as includes), and read the three outputs back. They must mean the same thing as each other
and as what was read from the source (``acal_core.compare.normalize``): converting between hub
serializations is lossless. A referenced policy is also validated on its own, since a case can
put its defect there.

The result is an ``Outcome``; ``test_authzforce.py`` compares it with ``expectations.toml``.
"""
from __future__ import annotations

import json
import os
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path

from acal_core.compare import normalize
from acal_core.readers import load
from acal_core.writers import write_to_string

FORMATS = {"xacml": ".xml", "jacal": ".json", "yacal": ".yaml"}
_REPO = Path(__file__).resolve().parents[1]
SPEC_DIR = Path(os.environ.get("ACAL_SPEC_DIR", _REPO.parent / "acal-spec"))


@dataclass(frozen=True)
class Case:
    """One test case: its id (path under the resources), root policy and referenced ones."""

    id: str
    root: Path | None  # None for a request-syntax case, whose policy the suite does not use
    references: tuple[Path, ...]
    # The suite's own verdict on the policy: True if it expects the policy to be rejected
    # (Request.xml.ignore, or no request at all), False if it evaluates a request against it.
    suite_expects_invalid: bool
    request: Path | None = None
    # The suite expects the request itself rejected (its policy is Policy.xml.ignore).
    suite_expects_invalid_request: bool = False


@dataclass
class Outcome:
    refused: str | None = None  # the reader's refusal, if it refused
    verdicts: dict[str, str] = field(default_factory=dict)  # format -> PASS/FAIL/INCOMPLETE
    rules: dict[str, list[str]] = field(default_factory=dict)  # format -> error rule ids, unprefixed
    reference_failures: dict[str, list[str]] = field(default_factory=dict)  # file -> rule ids
    agree: bool | None = None  # the three serializations read back the same
    matches_source: bool | None = None  # and the same as the source as read

    def describe(self) -> str:
        if self.refused:
            return f"refused: {self.refused}"
        parts = [f"{f}={v}{'(' + ','.join(self.rules[f]) + ')' if self.rules.get(f) else ''}"
                 for f, v in self.verdicts.items()]
        if self.reference_failures:
            parts.append(f"references failing: {self.reference_failures}")
        parts.append(f"agree={self.agree} matches_source={self.matches_source}")
        return "; ".join(parts)


def cases(resources: Path) -> list[Case]:
    """Every case under *resources*, in a stable order.

    A case is a directory holding Policy.xml, or a policies/ (Policies/) directory with
    policy.xml or root-policy.xml beside the policies it references. Cases whose policy the
    suite does not judge (request-syntax tests, Policy.xml.ignore) are left out.
    """
    found: list[Case] = []
    seen: set[Path] = set()
    for directory in sorted({p.parent for p in resources.rglob("*.xml")}):
        case = directory.parent if directory.name.lower() == "policies" else directory
        if case in seen:
            continue
        names = {p.name for p in case.iterdir()}
        request = next((case / n for n in ("Request.xml", "request.xml") if (case / n).is_file()), None)
        policy_dir = next((case / n for n in ("policies", "Policies") if (case / n).is_dir()), None)
        candidates = [case / "Policy.xml", case / "policy.xml"]
        if policy_dir:
            candidates += [policy_dir / n for n in ("Policy.xml", "policy.xml", "root-policy.xml")]
        root = next((c for c in candidates if c.is_file()), None)
        request_syntax_case = "Policy.xml.ignore" in names
        if root is None and not (request_syntax_case and request):
            continue
        seen.add(case)
        if request_syntax_case:
            root = None
        # samefile: on a case-insensitive filesystem Policy.xml and policy.xml are one file.
        references = tuple(sorted(
            p for p in (policy_dir.glob("*.xml") if policy_dir else [])
            if root is None or not p.samefile(root))) if root else ()
        invalid = "Request.xml.ignore" in names or request is None
        found.append(Case(str(case.relative_to(resources)), root, references, invalid,
                          request, request_syntax_case))
    return found


class Judge:
    """Converts and validates cases; holds the validators' schema paths."""

    def __init__(self, spec_dir: Path = SPEC_DIR) -> None:
        from jacal_validator.schemas import SCHEMA_FILES as JF, SchemaStore as JS
        from jacal_validator.schemas import resolve_predefined_sets as jacal_sets
        from xacml_validator.schemas import SCHEMA_FILES as XF, SchemaStore as XS
        from yacal_validator.schemas import SCHEMA_FILES as YF, SchemaStore as YS
        from yacal_validator.schemas import resolve_predefined_sets as yacal_sets

        ys = YS(source=str(spec_dir), branch="local")
        yacal_sets(ys)
        js = JS(source=str(spec_dir), branch="local")
        jacal_sets(js)
        xs = XS(source=str(spec_dir), branch="local")

        def paths(store, files):
            return {k + "_path": store.resolve(files[k]) for k in (
                "core_structure", "core_constraints", "xpath_structure", "jsonpath_structure")}
        self.paths = {"yacal": paths(ys, YF), "jacal": paths(js, JF), "xacml": paths(xs, XF)}
        self.out = Path(tempfile.mkdtemp(prefix="acal-corpus-"))
        self.count = 0

    @staticmethod
    def _validate_fn(fmt: str):
        if fmt == "yacal":
            from yacal_validator.validator import validate
        elif fmt == "jacal":
            from jacal_validator.validator import validate
        else:
            from xacml_validator.validator import validate
        return validate

    @staticmethod
    def _verdict(result) -> tuple[str, list[str]]:
        errors = sorted({(i.rule_id or "").split(":", 1)[-1]
                         for i in result.issues if i.severity.value == "error"})
        if errors:
            return "FAIL", errors
        skipped = sorted({(i.rule_id or "").split(":", 1)[-1] for i in result.issues
                          if (i.rule_id or "").split(":", 1)[0].endswith("-skip")})
        return ("INCOMPLETE", skipped) if skipped else ("PASS", [])

    def judge(self, case: Case, accept_semantic_changes: bool = False) -> Outcome:
        """The case's policy, with its references."""
        return self._judge(case.root, case.references, accept_semantic_changes)

    def judge_request(self, case: Case, accept_semantic_changes: bool = False) -> Outcome:
        """The case's request, on its own."""
        return self._judge(case.request, (), accept_semantic_changes)

    def _judge(self, source: Path, references: tuple[Path, ...],
               accept: bool = False) -> Outcome:
        outcome = Outcome()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                document = load(str(source), "xacml", accept_semantic_changes=accept)
        except ValueError as exc:
            outcome.refused = f"{type(exc).__name__}: {exc}"
            return outcome
        self.count += 1
        back: dict[str, dict] = {}
        for fmt, ext in FORMATS.items():
            out = self.out / f"{self.count}{ext}"
            out.write_text(write_to_string(document, fmt), encoding="utf-8")
            includes = []
            for j, ref in enumerate(references):
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    ref_path = self.out / f"{self.count}-ref{j}{ext}"
                    ref_path.write_text(write_to_string(
                        load(str(ref), "xacml", accept_semantic_changes=accept), fmt), encoding="utf-8")
                includes.append(ref_path)
                if fmt == "yacal":
                    verdict, rules = self._verdict(self._validate_fn(fmt)(ref_path, **self.paths[fmt]))
                    if verdict == "FAIL":
                        outcome.reference_failures[ref.name] = rules
            result = self._validate_fn(fmt)(out, **self.paths[fmt], include_paths=includes or None)
            outcome.verdicts[fmt], outcome.rules[fmt] = self._verdict(result)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                back[fmt] = load(str(out), fmt)
        canonical = {f: json.dumps(normalize({k: v for k, v in d.items() if k != "$schema"}),
                                   sort_keys=True) for f, d in back.items()}
        outcome.agree = len(set(canonical.values())) == 1
        outcome.matches_source = canonical["yacal"] == json.dumps(normalize(document), sort_keys=True)
        return outcome


def check(outcome: Outcome, expected: dict) -> None:
    """Assert that *outcome* is what an expectations entry says (expectations.toml)."""
    detail = outcome.describe()

    if expected["expect"] == "refused":
        assert outcome.refused and expected["reason"] in outcome.refused, detail
        return
    assert outcome.refused is None, detail
    verdict = expected["expect"].upper()
    assert set(outcome.verdicts.values()) == {verdict}, detail
    if verdict != "PASS":
        for fmt, rules in outcome.rules.items():
            assert rules == expected.get(f"{fmt}_rules", expected["rules"]), (fmt, detail)
    reference = expected.get("reference")
    if reference:
        assert outcome.reference_failures == {reference["file"]: reference["rules"]}, detail
    else:
        assert outcome.reference_failures == {}, detail
    # Converting between hub serializations is lossless.
    assert outcome.agree and outcome.matches_source, detail


# --- The OASIS conformance suites (XACML 1.0/1.1 and 2.0) -------------------------------------

# A test's Special.txt that says the policy is defective: the suite expects a PDP to reject it.
_INVALID_NOTES = ("contains a syntax error", "contains a static type error")


def oasis_cases(suite: Path) -> list[Case]:
    """Every test in a flat OASIS conformance suite (IIA001Policy.xml, IIA001Request.xml, ...).

    A test's referenced policies are its other <id>Policy*.xml files. A test with no root
    <id>Policy.xml gives the PDP several initial policies (IID029: Policy1 and Policy2, both
    considered for the request); each is its own case, <id>/<file stem>. The suite's verdict on a
    policy comes from its <id>Special.txt.
    """
    found: list[Case] = []
    ids = sorted({p.name.split("Policy", 1)[0] for p in suite.glob("I*Policy*.xml")})
    for tid in ids:
        files = sorted(suite.glob(f"{tid}Policy*.xml"))
        request = suite / f"{tid}Request.xml"
        request = request if request.is_file() else None
        special = suite / f"{tid}Special.txt"
        invalid = special.is_file() and any(
            n in special.read_text(encoding="utf-8", errors="replace") for n in _INVALID_NOTES)
        root = suite / f"{tid}Policy.xml"
        if root.is_file():
            refs = tuple(p for p in files if p != root)
            found.append(Case(tid, root, refs, invalid, request))
        else:
            for policy in files:
                found.append(Case(f"{tid}/{policy.stem[len(tid):]}", policy, (), invalid, request))
    return found


def cross_version_form(path: Path) -> str:
    """A converted document, normalised for comparison with another version's conversion of the
    same OASIS test: the suites' own test namespaces and ids (`...:1.0:conformance-test:IIA1`
    against `...:2.0:conformance-test:IIA001`), Descriptions, the empty Environment section
    XACML 2.0 requires in a request, whitespace in request content, and the URI each version
    binds its request-context prefix to, also where request content declares it: the content
    keeps the default namespace it took from the request around it (ACAL Core 7.36), which is
    each version's own context namespace.
    """
    import re

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(path), "xacml")
    test_id = re.compile(
        r"urn[:.]oasis[:.]names[:.]tc[:.]xacml[:.][12][:.]0[:.]conformance-test[:.]([A-Za-z]+?)0*(\d+)")
    namespace = re.compile(
        r"urn[:.]oasis[:.]names[:.]tc[:.]xacml[:.][12][:.]0[:.]conformance-test")
    contexts = {"urn:oasis:names:tc:xacml:1.0:context", "urn:oasis:names:tc:xacml:2.0:context:schema:os"}

    def strip(x, key=None):
        if isinstance(x, dict):
            return {k: strip(v, k) for k, v in x.items() if k != "Description"}
        if isinstance(x, list):
            return [strip(v, key) for v in x
                    if not (isinstance(v, dict) and set(v) == {"Category"})]
        if isinstance(x, str):
            if key == "Body":
                x = re.sub(r">\s+<", "><", x.strip())  # indentation between elements
                for context in contexts:
                    x = x.replace(f'"{context}"', '"CONTEXT"')
                return x
            if x in contexts:
                return "CONTEXT"
            x = test_id.sub(lambda m: f"CT:{m.group(1)}{int(m.group(2))}", x)
            return namespace.sub("CT", x)
        return x

    return json.dumps(normalize(strip(doc)), sort_keys=True)


def differences(a: str, b: str) -> dict[str, str]:
    """Where two ``cross_version_form`` results differ: {JSON path: fingerprint}. A path is a key
    present on one side only, a list of another length (the whole list), or a different value;
    its fingerprint is a hash of both sides' values there, so a different change at the same
    path, or anywhere inside a list recorded whole, gives a different fingerprint."""
    import hashlib
    import json

    out: dict[str, str] = {}

    def record(path, x, y):
        both = json.dumps([x, y], sort_keys=True, ensure_ascii=False)
        out[path or "$"] = hashlib.sha256(both.encode("utf-8")).hexdigest()[:16]

    def walk(x, y, path):
        if type(x) is not type(y):
            record(path, x, y)
        elif isinstance(x, dict):
            for key in sorted(set(x) | set(y)):
                if key not in x or key not in y:
                    record(f"{path}.{key}", x.get(key), y.get(key))
                else:
                    walk(x[key], y[key], f"{path}.{key}")
        elif isinstance(x, list):
            if len(x) != len(y):
                record(path, x, y)
            else:
                for i, (p, q) in enumerate(zip(x, y)):
                    walk(p, q, f"{path}[{i}]")
        elif x != y:
            record(path, x, y)

    walk(json.loads(a), json.loads(b), "")
    return dict(sorted(out.items()))
