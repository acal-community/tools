---
{
  "date": "2026-06",
  "id": "supplementary-shortidset-check-dead-for-bundles",
  "kind": "lesson",
  "level": "principle",
  "retired": {
    "date": "2026-12-06",
    "reason": "The supplementary ShortIdSet checks are removed: the CSD-02 catalog's own rules reach every ShortIdSet form."
  }
}
---
## supplementary-shortidset-check-dead-for-bundles (June 2026)

**Rule**: When adding a supplementary Python check that mirrors a catalog-level rule, verify that the path filter (`if sid_path != "ShortIdSet": continue`) actually matches real documents — otherwise the supplementary check is silently skipped on every input.

**Why**: The `_check_shortidset_reference_graph` supplementary check has `if sid_path != "ShortIdSet": continue`. Since `_find_all(document, "ShortIdSet")` returns `("Bundle.ShortIdSet", ...)` for Bundle documents, the filter never matches and the check never runs. The catalog-level `_graph_no_repeat` (at `$.Bundle.ShortIdSet[]`) is the real enforcement path. The backtracking bug in the supplementary `walk()` went unnoticed for this reason. Discovering it required tracing the path string construction in `_find_all` — the mismatch between `"ShortIdSet"` and `"Bundle.ShortIdSet"` is easy to miss.