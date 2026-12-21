---
{
  "date": "2026-12-21",
  "id": "xacml-conversion-is-tested-against-the-conformance-corpora-3",
  "index": "XACML conversion is tested on three corpora fetched at pinned commits (AuthzForce's 3.0 tests, the OASIS 1.0/1.1 and 2.0 conformance tests), against expectations tables that justify every non-default outcome, with the 1.x and 2.0 suites, and the 2.0 suite and AuthzForce's 3.0 copies of it, as each other's oracles",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-conversion-is-tested-against-the-conformance-corpora-2"
  ]
}
---
## xacml-conversion-is-tested-against-the-conformance-corpora-3 (December 21, 2026)

The `corpus/` suite converts real XACML policies and requests to XACML 4.0, JACAL and YACAL,
validates each with its own validator, and compares the three read back by meaning with each
other and with the source. It runs three corpora:

| Source | What | Pinned from |
|---|---|---|
| `authzforce` | AuthzForce core's XACML 3.0 test resources: the 2.0 conformance tests upgraded to 3.0, and its own | authzforce/core (Apache-2.0) |
| `oasis-xacml1` | the OASIS Conformance Tests for XACML 1.0 and 1.1 | apache/casbin-xacml-to-casbin-translator (Apache-2.0) |
| `oasis-xacml2` | the OASIS XACML 2.0 conformance tests, in the 2.0 namespaces | policy4j/xacml4j (LGPL-3.0) |

- **Fetched, not committed:** `corpus/fetch.py` sparse-checks-out each at a pinned commit into
  `corpus/.cache/` (git-ignored). CI fetches them and runs `pytest -q corpus` with
  `CORPUS_REQUIRED`, so a missing corpus fails rather than skips.
- **Default:** a case converts, passes all three validators and reads back identically; so
  does its request.
- **Expectations tables:** every case its suite calls defective, and every non-default outcome,
  is listed with ACAL's outcome and why, citing the spec. `expectations.toml` holds the
  AuthzForce cases (AuthzForce marks defective cases by file name); `expectations-oasis.toml`
  holds the OASIS tests, one table for both versions keyed by test id (a test's `Special.txt`
  marks it defective). A case refused by default as a results-tier change is listed with
  `accepted = "pass"` and judged again with `--accept-semantic-changes`. An unlisted defective
  case, or a listed case the corpus lacks, fails the test.
- **Versions as each other's oracle:** every OASIS test's 1.x and 2.0 documents, where both
  convert, must read the same in ACAL after normalising what the suites vary themselves; the few
  that differ because the suites do are listed with the reason, and one that converts from one
  version only fails. The same holds between the OASIS 2.0 suite and AuthzForce's XACML 3.0 copies of it
  (`xacml-3.0-from-2.0-ct`), which matters more: 1.x and 2.0 share a reader, 3.0 has its own. Each
  listed difference there records the JSON paths that differ and a fingerprint of both sides'
  values at each, and only those may differ; which documents pair at all is pinned by a hash of
  their names (`cross-version-3` and `cross-version-3-pairing` in `expectations-oasis.toml`).
- **Referenced policies** are converted the same way and passed as includes, and validated on
  their own, since a case can put its defect there.

**Why:** hand-written fixtures had encoded the bugs they should have caught, and a corpus
derived from another version does not exercise the original version's reader
(→ an-upgraded-corpus-hides-the-original-versions-reader-gaps). Fetching at pinned commits keeps
third-party material out of the repository while keeping the expectations exact. These
comparisons do not show that a conversion decides as its source did; the suites' expected
decisions are checked separately, for their own requests only
(→ pdp-decisions-are-checked-against-the-conformance-suites).
