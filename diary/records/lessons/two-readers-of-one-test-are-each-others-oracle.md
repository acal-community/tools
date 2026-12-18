---
{
  "date": "2026-12-17",
  "id": "two-readers-of-one-test-are-each-others-oracle",
  "index": "When one test set exists in two source versions read by separate code, require both to convert to the same ACAL; it found a Target joined with OR in the XACML 3.0 reader that validity and round trips had passed for months",
  "kind": "lesson",
  "level": "detail"
}
---
## two-readers-of-one-test-are-each-others-oracle (December 17, 2026)

**Rule**: Where the same test exists in two source versions that separate reader code handles,
require both to convert to the same ACAL, and list every exception with the source difference
that causes it. The corpus does this for the OASIS XACML 2.0 conformance tests against
AuthzForce's XACML 3.0 copies of them (`cross-version-3` in `corpus/expectations-oasis.toml`), as
it already did for 1.x against 2.0. Comparing two versions read by the same code proves less:
that check compared 1.x with 2.0, which share a reader, so it could not see a fault in either.

**Why**: The XACML 3.0 reader joined a Target's `<AnyOf>` elements with OR, where XACML 3.0
requires all of them. Every affected conversion was valid, identical across XACML 4.0, JACAL and
YACAL, and matched, so could permit, requests its source did not match; it was in the code from
the first converter on.
Nothing failed until IIA001 was converted for a walkthrough and the output was read. The 2.0
reader, written separately and correctly, gave a different answer for 47 tests. Listing why the
remaining differences exist found a second fault: XACML 2.0 requests with two `<Subject>`
elements of one category, which XACML 2.0 treats as one subject, were split into two ACAL
entities. Both are fixed: the Target fix with tests that evaluate the converted expressions
rather than check their shape, the request fix with tests of which values share an entity and an
attribute. This is the cheapest oracle available until a decision harness exists
(→ `valid-and-lossless-is-not-the-same-decision`).
