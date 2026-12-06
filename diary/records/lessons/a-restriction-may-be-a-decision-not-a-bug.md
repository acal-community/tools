---
{
  "date": "2026-07",
  "id": "a-restriction-may-be-a-decision-not-a-bug",
  "kind": "lesson",
  "level": "principle"
}
---
## a-restriction-may-be-a-decision-not-a-bug (July 2026)

**Rule**: Before calling a narrow allowlist "drift" and widening it, search the diary for a
decision that put it there. Reversing a deliberate decision is fine; reversing it while
believing it was an accident means the original reasoning never gets addressed.

**Why**: `acal-explain` accepted XACML/YACAL/JACAL but not ALFA, even though
`acal_core.readers.load()` supported ALFA. This looked exactly like registry drift — one of
five declaration sites had been missed — and it was reported as such. It was not: it was
`acal-explain-acal-only-input`, a deliberate decision with a written rationale.

The decision was still worth reversing (the user's feature request overturned it), and the
central registry was still worth building. But the diary entry needed to be *superseded* with
an explanation of which premise was wrong, not silently contradicted by code. The tell was
that the rejection had a helpful, hand-written error message pointing at `acal-convert` —
drift does not write itself a good error message.