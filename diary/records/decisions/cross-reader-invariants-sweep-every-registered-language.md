---
{
  "date": "2026-07",
  "id": "cross-reader-invariants-sweep-every-registered-language",
  "kind": "decision",
  "level": "principle"
}
---
## cross-reader-invariants-sweep-every-registered-language (July 2026)

Invariants that every reader must satisfy are asserted by parametrised sweeps over *all* fixtures,
with the fixture list derived from the language registry (`EXT_TO_FORMAT`) and dispatched by
extension rather than by content sniffing.

**Why:** Per-reader tests assert on the intermediate dict, so a reader can pass everything it owns
while emitting a document the schema or the type system rejects. Sweeps catch the class rather than
the instance: one reader's fix cannot silently regress in another.

Both details in that sentence were paid for. The previous sweep matched a hardcoded extension set
that omitted `.cedar`, so every Cedar fixture was silently excluded from the only cross-reader test
that existed — deriving from the registry means registering a language sweeps its fixtures
automatically. And dispatch is by extension because these are *reader* invariants: a content-sniff
miss routes a fixture to the wrong reader and asserts against the wrong code, which is not
hypothetical (two Cedar fixtures currently sniff as YACAL). Detection has its own dedicated tests.

Each sweep must be verified to have teeth by reverting its fix and confirming exactly the expected
fixtures fail; a sweep that passes because it never looks at anything is worse than none.