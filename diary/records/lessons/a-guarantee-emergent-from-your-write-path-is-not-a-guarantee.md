---
{
  "date": "2026-07",
  "id": "a-guarantee-emergent-from-your-write-path-is-not-a-guarantee",
  "kind": "lesson",
  "level": "principle"
}
---
## a-guarantee-emergent-from-your-write-path-is-not-a-guarantee (July 2026)

**Rule**: When a module both writes and reads a structure, check the invariants on the *read*
side too. An invariant that holds because your own writer maintains it is not enforced — it is
merely true so far, for documents you happened to produce.

**Why**: `acal_core.metadata` guaranteed every property of `MetadataType` — non-empty,
attributes unique, `Metadata` an object — entirely through `attach()`. Nothing checked a
document that arrived from anywhere else, and the YACAL reader is a bare YAML load with no
schema check. So a hand-written `Metadata: {}` or a duplicated `AttributeId` passed straight
through a conversion and back out into the written document, and `attribute_values()` resolved
the duplicate by silently returning whichever came first. Worse, the asymmetry was already
visible in the code and read as caution: `read()` defensively `isinstance`-checked the field
while `attach()` called `.setdefault()` on it and crashed with a bare `AttributeError` on
`Metadata: [...]`. Two functions, same field, opposite assumptions.

The fix that made it stick was drawing the line explicitly rather than hardening everything:
**structural defects raise, opaque content degrades.** A malformed `Metadata` shape is the
thing being proposed and emitting it wrongly is a bug worth surfacing; a conversion-report blob
that will not parse is opaque by design and the enclosing policy is unaffected either way.
Without that line the choice keeps getting relitigated per-function, which is how the asymmetry
got there in the first place. (→ ADR-0002, and
unadopted-spec-changes-are-applied-by-name-never-by-leniency)