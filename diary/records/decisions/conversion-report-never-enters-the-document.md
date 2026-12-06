---
{
  "date": "2026-07",
  "id": "conversion-report-never-enters-the-document",
  "kind": "decision",
  "level": "principle"
}
---
## conversion-report-never-enters-the-document (July 2026) (→ ADR-0004)

`load_with_report(path, fmt) -> (doc, ConversionReport)` returns import-fidelity information
*beside* the neutral document. Provenance, source language, and lossy-mapping notes are never
written into the document itself.

**WHY**: To report what an import lost, that information has to reach the caller. The obvious
design — stamp a `SourceLanguage` / conversion-report key into the ACAL document so it
survives any pipeline — would make `acal-convert` emit documents that **fail our own
validators**: the ACAL schemas set `additionalProperties` / `unevaluatedProperties` to false
in several places, so an extra key is a structural violation. A converter whose output its
sibling validator rejects is worse than one that reports less.

The accepted cost is that fidelity is only available when explain performs the import itself;
a YACAL file converted in an earlier process has no memory of its source. That is honest —
the alternative is a claim we cannot substantiate. Carrying provenance properly requires a
spec extension point, which is on the roadmap, not a workaround.