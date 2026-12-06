---
{
  "date": "2026-07",
  "id": "capability-matrix-is-the-delta-list",
  "kind": "decision",
  "level": "principle"
}
---
## capability-matrix-is-the-delta-list (July 2026) (→ ADR-0005)

Each non-native source language gets a machine-readable capability matrix at
`acal-core/capabilities/<lang>.yaml`, keyed by **ACAL feature** (not by source construct),
declaring which ACAL features that language can express. It is authored in Phase 3 of
`/import-model`, before any reader code exists.

**WHY**: The plan for the eventual ACAL *export* tool was to audit each language for what it
can and cannot export, and write the result down as prose. Prose cannot gate an export tool,
so the audit would have been redone — a third time, after the reader and the doc — when
export was finally built, and by then the three would have drifted.

Keying by ACAL feature rather than source construct is the whole point. "What does this
source construct become in ACAL?" is the *import* question, and the reader's own code already
answers it. "What can this language say *about* ACAL?" is the *export* question, and nothing
in the codebase answers it — yet three separate consumers need it: the reader (warn vs.
error), `acal-explain` (report what a target language could never express), and the future
export tool (its precondition gate). Authoring it once per language is what makes export
tractable later; auditing three times in three places is what makes it not.