"""Fetch the test corpora at their pinned commits.

    python corpus/fetch.py [SOURCE ...]

With no SOURCE, every source is fetched. Each goes to corpus/.cache/<source> (git-ignored), or
to the directory its environment variable names. Only the listed paths are checked out, and
nothing from any corpus is committed to this repository: the suite fetches them, as CI fetches
the spec.

| Source | What | Where |
|---|---|---|
| authzforce | AuthzForce core's XACML 3.0 test resources (the OASIS 2.0 conformance tests upgraded to 3.0, and AuthzForce's own) | github.com/authzforce/core (Apache-2.0) |
| oasis-xacml1 | the OASIS Conformance Tests for XACML 1.0 and 1.1 | github.com/apache/casbin-xacml-to-casbin-translator (Apache-2.0) |
| oasis-xacml2 | the OASIS XACML 2.0 conformance tests, in the 2.0 namespaces | github.com/policy4j/xacml4j (LGPL-3.0) |
"""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

_CACHE = Path(__file__).resolve().parent / ".cache"


@dataclass(frozen=True)
class Source:
    repository: str
    commit: str  # pinned: the expectations describe the corpus at this commit
    paths: tuple[str, ...]  # sparse checkout
    resources: str  # the directory the tests read, inside the checkout
    env: str  # overrides the checkout directory

    def dest(self, name: str) -> Path:
        return Path(os.environ.get(self.env, _CACHE / _DIRECTORY.get(name, name)))


SOURCES: dict[str, Source] = {
    "authzforce": Source(
        "https://github.com/authzforce/core.git",
        "5f7ad9988a827c2938f55b1f5f5323187d710bab",
        ("pdp-testutils/src/test/resources/conformance",
         "pdp-testutils/src/test/resources/custom"),
        "pdp-testutils/src/test/resources",
        "AUTHZFORCE_CORPUS",
    ),
    "oasis-xacml1": Source(
        "https://github.com/apache/casbin-xacml-to-casbin-translator.git",
        "97ce1d4634a025146a0e73bf1b6fc98d6d8816c8",
        ("ConformanceTests",),
        "ConformanceTests",
        "OASIS_XACML1_CORPUS",
    ),
    "oasis-xacml2": Source(
        "https://github.com/policy4j/xacml4j.git",
        "02f21e452abb7f4f05a22bf5c00d75cee33351ff",
        ("xacml-conformance-tests/src/test/resources/oasis-xacml20-compat-test",),
        "xacml-conformance-tests/src/test/resources/oasis-xacml20-compat-test",
        "OASIS_XACML2_CORPUS",
    ),
}
# The AuthzForce checkout keeps the directory name it has always had.
_DIRECTORY = {"authzforce": "authzforce-core"}


def suite(name: str) -> Path:
    """Where the named source's fetched test files are."""
    return SOURCES[name].dest(name) / SOURCES[name].resources


def resources(dest: Path | None = None) -> Path:
    """Where the fetched AuthzForce test resources are."""
    return (dest or SOURCES["authzforce"].dest("authzforce")) / SOURCES["authzforce"].resources


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, text=True,
                          capture_output=True).stdout.strip()


def fetch(name: str, dest: Path | None = None) -> None:
    source = SOURCES[name]
    dest = dest or source.dest(name)
    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").is_dir():
        _git("init", "-q", cwd=dest)
        _git("remote", "add", "origin", source.repository, cwd=dest)
        _git("config", "core.sparseCheckout", "true", cwd=dest)
    _git("sparse-checkout", "set", *source.paths, cwd=dest)
    _git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", source.commit, cwd=dest)
    _git("checkout", "-q", "--detach", source.commit, cwd=dest)
    head = _git("rev-parse", "HEAD", cwd=dest)
    if head != source.commit:
        raise SystemExit(f"{name}: checked out {head}, expected {source.commit}")
    print(f"{name} at {source.commit[:12]} in {dest / source.resources}")


if __name__ == "__main__":
    names = sys.argv[1:] or list(SOURCES)
    unknown = sorted(set(names) - set(SOURCES))
    if unknown:
        raise SystemExit(f"unknown source(s) {unknown}; known: {sorted(SOURCES)}")
    for n in names:
        fetch(n)
