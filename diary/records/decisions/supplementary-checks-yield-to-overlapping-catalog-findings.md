---
{
  "date": "2026-12-06",
  "id": "supplementary-checks-yield-to-overlapping-catalog-findings",
  "index": "Where a supplementary check and a catalog rule report the same node, the catalog's finding is kept",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "catalog-findings-take-precedence-over-supplementary-backups"
  ]
}
---
## supplementary-checks-yield-to-overlapping-catalog-findings (December 6, 2026)

A supplementary check can overlap a catalog rule. The variable-scope checks report a
duplicate `VariableId`, which the catalog's uniqueness rules also report. Where both report
the same node, `evaluate()` keeps the catalog's finding. Findings match on bare rule id plus
normalized path. A surviving supplementary finding takes its section reference from the
catalog's `Provenance` for that rule id where the catalog has one.

The validators support the CSD-02 catalog and no earlier one. Supplementary checks exist only
for what the catalog does not state or cannot check:

- Rule-id uniqueness within a policy.
- A variable overriding an enclosing policy's variable. The catalog's `ScopeModel` states
  this, but its uniqueness rule cannot check it.
- Bag versus single value.
- Short-identifier resolution.
- Supported XPath versions.

**WHY**: The earlier version of this decision also kept backups for catalog rules whose
paths reached nothing before CSD-02, and skipped fixtures for rules newer than the loaded
catalog. That machinery existed so that both catalogs could pass while CI was pinned to a
pre-CSD-02 spec. CI now pins the CSD-02 draft (→ ci-pins-a-published-spec-draft), so it
was removed. Removing the ShortIdSet backup also settled a parity question in the spec's
favour. A set "SHALL NOT directly or indirectly reference any other set more than once", so
a diamond is a violation. The catalog's checker says so; yacal's backtracking backup did not.
