"""Schema loading: a local spec checkout, read in place, or a GitHub URL, cached.

Downloads are cached at ~/.cache/xacml-validator/schemas/{source_hash}/.
Refresh them with --refresh-schemas.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlparse

import httpx

_CACHE_ROOT = Path.home() / ".cache" / "xacml-validator" / "schemas"

SCHEMA_FILES: dict[str, str] = {
    "core_structure": "acal-core-xml-v4.0-schema.xsd",
    "xpath_structure": "acal-xpath-xml-v4.0-schema.xsd",
    "jsonpath_structure": "acal-jsonpath-xml-v4.0-schema.xsd",
    "core_constraints": "acal-core-yaml-v1.0-constraints.yaml",
    # The predefined short identifier sets, as XACML 4.0 ShortIdSet documents.
    "core_identifiers": "acal-core-xml-v4.0-identifiers.xml",
    "xpath_identifiers": "acal-xpath-xml-v4.0-identifiers.xml",
}

# The predefined short identifier sets the specification ships, by the set Id each file
# declares. They apply only to documents that reference them; one that cannot be loaded makes
# a document that references it incomplete, naming the file.
PREDEFINED_SHORT_ID_SETS: dict[str, str] = {
    "urn:oasis:names:tc:acal:1.0:core:identifiers": SCHEMA_FILES["core_identifiers"],
    "urn:oasis:names:tc:acal:1.0:xpath:identifiers": SCHEMA_FILES["xpath_identifiers"],
}


def resolve_predefined_sets(store: "SchemaStore") -> None:
    """Fetch the predefined set files beside the schemas, where validate() looks for them. A
    file that cannot be fetched is left absent; it is reported only if a document needs it."""
    for filename in PREDEFINED_SHORT_ID_SETS.values():
        try:
            store.resolve(filename)
        except (FileNotFoundError, httpx.HTTPError):
            pass


class SchemaStore:
    def __init__(self, source: str, branch: str, refresh: bool = False) -> None:
        self.source = source.rstrip("/")
        self.branch = branch
        self._is_url = _is_http(source)
        cache_key = hashlib.sha256(f"{source}@{branch}".encode()).hexdigest()[:16]
        self._cache = _CACHE_ROOT / cache_key
        self._refresh = refresh

    @property
    def is_url(self) -> bool:
        return self._is_url

    @property
    def description(self) -> str:
        """Where the schemas come from, as reported with every result."""
        if not self._is_url:
            return f"{self.source} (local)"
        from .config import PINNED_COMMIT, PINNED_TAG

        if self.branch == PINNED_COMMIT:
            return f"{self.source} @ {PINNED_TAG} (commit {PINNED_COMMIT[:12]})"
        return f"{self.source} @ {self.branch}"

    @property
    def cache_dir(self) -> Path:
        return self._cache

    def resolve(self, filename: str) -> Path:
        """Return a local path to *filename*, fetching it if needed.

        A local source is read in place, never cached: a cached copy of a spec checkout
        goes stale silently the moment the checkout moves, and nothing re-reads it.
        """
        if not self._is_url:
            src = Path(self.source) / filename
            if not src.exists():
                raise FileNotFoundError(f"Schema not found: {src}")
            return src
        dest = self._cache / filename
        if dest.exists() and not self._refresh:
            return dest
        _download(_raw_url(self.source, self.branch, filename), dest)
        return dest


def _is_http(source: str) -> bool:
    return urlparse(source).scheme in ("http", "https")


def _raw_url(repo_url: str, branch: str, filename: str) -> str:
    """Convert a GitHub repo URL to a raw content URL for *filename*."""
    parsed = urlparse(repo_url)
    parts = parsed.path.strip("/").split("/", 1)
    if len(parts) != 2:
        raise ValueError(f"Cannot parse GitHub URL: {repo_url!r}")
    owner, repo = parts
    return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{filename}"


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=30) as client:
        r = client.get(url)
        r.raise_for_status()
        dest.write_bytes(r.content)
