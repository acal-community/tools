---
{
  "date": "2026-07",
  "id": "unadopted-spec-changes-are-applied-by-name-never-by-leniency",
  "kind": "decision",
  "level": "principle"
}
---
## unadopted-spec-changes-are-applied-by-name-never-by-leniency (July 2026) (→ ADR-0007)

A schema change we want but the TC has not adopted lives in `docs/proposals/<name>/` as
fragments in every serialization it touches, and the validators apply it only when asked:
`yacal-validate --proposal metadata`. The applied proposals are named on the outcome line
(`PASS ... + UNADOPTED proposal 'metadata'`), recorded on `ValidationResult`, and emitted in
`--json`. `acal-convert --provenance --validate` passes the name through, because the tool
that wrote the `Metadata` is the one that has to declare what admits it.

**WHY**: (→ provenance-rides-a-metadata-property-behind-an-opt-in-flag) left `--provenance`
output unvalidatable, which made the feature impossible to demonstrate — the one thing a
proposal to a committee needs. Three alternatives were rejected:

- **Folding it into `_patch_core_schema_shape_bugs`.** That function repairs defects in the
  published schema and runs unconditionally, which is right for defects. A proposal is the
  opposite case: the schema is behaving as intended and we are asking it to say something new.
  Hiding one among the other would make an unadopted feature indistinguishable from a
  workaround, and the validator would be lying about what ACAL admits.
- **A general `--lenient` or `--experimental` flag.** "Experimental" is the wrong word — the
  design is settled, just unadopted — and a blanket relaxation cannot say *what* it admitted.
- **Hardcoding the proposed shape in Python.** This is the important one. The fragment the TC
  reviews and the fragment the validator applies are the **same file**. A Python copy would
  drift from the written proposal the first time either moved, and the drift would be
  invisible, because the demonstration would still pass.

A fragment may only *add* — `$defs` entries and `PropertyAdditions` on named existing types.
Redefining a host type raises. That restriction is what stops a fragment silently reverting an
upstream change to a type it happens to mention, and it is why fragments carry no copy of any
published definition.