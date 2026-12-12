---
{
  "date": "2026-12-12",
  "id": "a-writer-is-the-strongest-test-of-a-reader",
  "index": "Round-tripping every fixture through a writer and back finds the reader's silent drops that its own tests cannot",
  "kind": "lesson",
  "level": "detail"
}
---
## a-writer-is-the-strongest-test-of-a-reader (December 12, 2026)

**Rule**: Test a reader by writing a broad corpus out and reading it back: every valid fixture
of every hub serialization, compared after the round trip. A reader's own tests check only the
constructs someone thought to test. A round trip checks every construct the corpus holds,
including the ones the reader quietly skips.

**Why**: The XACML 4.0 reader passed all of its tests. The first round trip of 39 YACAL and
JACAL fixtures through the new writer showed it silently dropping five things:

- `MultiRequests`;
- `IncludeInResult`;
- `StatusDetail`;
- `PolicyIssuer`;
- the function named by `<Function Id>`, which it read from 3.0's `FunctionId` attribute.

It also refused a dozen standard XACML 4.0 elements. None of it was visible before, because
the reader's fixtures were written to exercise what the reader already did
(→ hub-fixtures-must-pass-the-published-schemas).
