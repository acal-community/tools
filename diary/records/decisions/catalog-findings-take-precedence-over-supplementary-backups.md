---
{
  "date": "2026-12-06",
  "id": "catalog-findings-take-precedence-over-supplementary-backups",
  "index": "A supplementary check that backs up a catalog rule yields to the catalog's own finding",
  "kind": "decision",
  "level": "detail"
}
---
## catalog-findings-take-precedence-over-supplementary-backups (December 6, 2026)

Several supplementary checks exist only because an earlier catalog rule could not reach
real documents: ShortId-name uniqueness, ShortIdSet reference graphs, and variable-id
scoping. When the catalog rule reaches the same node, `evaluate()` keeps the catalog's
finding and drops the supplementary one. Findings match on bare rule id plus normalized
path. A supplementary finding that survives takes its section reference from the
catalog's `Provenance` for that rule id, not from a hardcoded section number.

Fixtures for a rule that first appears in a newer catalog are skipped, not failed, when
the loaded catalog does not define it (`CATALOG_RULES_SINCE_CSD02` in each validator's
`test_fixtures.py`).

**WHY**: Both catalogs have to pass while CI is pinned to a pre-CSD-02 spec. Against the
old catalog the backups are the only coverage. Against CSD-02 they would report every
defect twice. Deleting them would lose coverage at the pin; keeping them unconditionally
doubles the output. Deferring by node keeps both correct, and it lets each backup be
deleted once no supported catalog needs it. The variable-scoping checks stay regardless:
their "must not override an enclosing policy's variable" half has no catalog equivalent
the evaluator reads (`ScopeModel`).
