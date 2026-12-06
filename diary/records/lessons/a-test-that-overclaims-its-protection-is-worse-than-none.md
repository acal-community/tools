---
{
  "date": "2026-07",
  "id": "a-test-that-overclaims-its-protection-is-worse-than-none",
  "kind": "lesson",
  "level": "principle"
}
---
## a-test-that-overclaims-its-protection-is-worse-than-none (July 2026)

**Rule:** Verify a regression test by breaking the thing it claims to protect. If it still passes,
fix the test or its docstring — do not leave a claim the test does not deliver.

**Why:** A test was written asserting it "pins the ordering" of a datatype-normalization post-pass
against the type logic that consumes short names. Deliberately moving normalization earlier left the
test green: the type logic runs inside the transformer, so no post-pass reordering could break it,
and the only real hazard (normalizing at the point of emission) was covered by *different* tests
entirely. The docstring was corrected to state what the test actually guarantees and the real
constraint moved into a comment at the call site. Every invariant sweep added this session was
verified the same way — revert the fix, confirm exactly the expected fixtures fail, restore.