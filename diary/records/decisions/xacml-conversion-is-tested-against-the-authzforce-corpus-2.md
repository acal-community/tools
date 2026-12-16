---
{
  "date": "2026-12-16",
  "id": "xacml-conversion-is-tested-against-the-authzforce-corpus-2",
  "index": "XACML 3.0 conversion is tested on AuthzForce's ~500 test policies, fetched at a pinned commit (never committed), against an expectations table that justifies every non-default outcome; cases refused by default because they change results are judged again with --accept-semantic-changes",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-conversion-is-tested-against-the-authzforce-corpus"
  ]
}
---
## xacml-conversion-is-tested-against-the-authzforce-corpus-2 (December 16, 2026)

`corpus/` converts AuthzForce core's test resources (pdp-testutils conformance and custom
cases; Apache License 2.0, the conformance originals MIT) to XACML 4.0, JACAL and YACAL, validates
each with its own validator, and compares the three read back by meaning (`acal_core.compare`)
with each other and with the source.

- **Fetched, not committed:** `corpus/fetch.py` sparse-checks-out two folders at a pinned commit
  into `corpus/.cache/` (git-ignored). CI fetches it and runs `pytest -q corpus` with
  `CORPUS_REQUIRED`, so a missing corpus fails rather than skips.
- **Default:** every case the suite evaluates a request against converts, passes all three
  validators and reads back identically.
- **Expectations table** (`corpus/expectations.toml`): every case the suite expects rejected,
  with ACAL's outcome (pass, fail with rule ids, incomplete, refused with a reason) and why,
  citing the spec. AuthzForce's verdict is not ACAL's: duplicate ids among nested policies are
  valid ACAL (7.4), and a negative substring index is an evaluation-time result. An unlisted
  expected-invalid case, or a listed case the corpus lacks, fails the test. A case refused by
  default because it changes results in normal evaluation (→ xacml-semantic-changes-are-tiered)
  is listed as refused with `accepted = "pass"`, and is judged again with
  `--accept-semantic-changes`, where it must convert and pass: the 12 x500Name cases.
- **Referenced policies** are converted the same way and passed as includes, and validated on
  their own, since a case can put its defect there.

**Why:** hand-written fixtures had encoded the bugs they should have caught (a nonexistent XACML
2.0 namespace, type errors in "valid" fixtures). A corpus nobody here wrote found the swapped
arguments, the blanket identifier remap and the YAML writer's string corruption. Fetching at a
pinned commit keeps third-party material out of the repository while keeping the expectations
exact. The harness cannot show that a conversion decides as its source did; there is no ACAL PDP
here, so semantic differences are checked against the specifications directly.
