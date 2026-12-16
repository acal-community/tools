"""Fetch the AuthzForce XACML 3.0 test resources at the pinned commit.

    python corpus/fetch.py [DEST]

DEST defaults to $AUTHZFORCE_CORPUS, then corpus/.cache/authzforce-core (git-ignored). Only
pdp-testutils/src/test/resources/{conformance,custom} are checked out. Nothing from the
corpus is committed to this repository: the suite fetches it, as CI fetches the spec.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPOSITORY = "https://github.com/authzforce/core.git"
# Pinned: the expectations table describes the corpus at this commit.
COMMIT = "5f7ad9988a827c2938f55b1f5f5323187d710bab"
PATHS = (
    "pdp-testutils/src/test/resources/conformance",
    "pdp-testutils/src/test/resources/custom",
)
RESOURCES = "pdp-testutils/src/test/resources"


def default_dest() -> Path:
    return Path(os.environ.get(
        "AUTHZFORCE_CORPUS", Path(__file__).resolve().parent / ".cache" / "authzforce-core"))


def resources(dest: Path | None = None) -> Path:
    """Where the fetched test resources are."""
    return (dest or default_dest()) / RESOURCES


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, text=True,
                          capture_output=True).stdout.strip()


def fetch(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").is_dir():
        _git("init", "-q", cwd=dest)
        _git("remote", "add", "origin", REPOSITORY, cwd=dest)
        _git("config", "core.sparseCheckout", "true", cwd=dest)
    _git("sparse-checkout", "set", *PATHS, cwd=dest)
    _git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", COMMIT, cwd=dest)
    _git("checkout", "-q", "--detach", COMMIT, cwd=dest)
    head = _git("rev-parse", "HEAD", cwd=dest)
    if head != COMMIT:
        raise SystemExit(f"checked out {head}, expected {COMMIT}")
    print(f"AuthzForce test resources at {COMMIT[:12]} in {resources(dest)}")


if __name__ == "__main__":
    fetch(Path(sys.argv[1]) if len(sys.argv) > 1 else default_dest())
