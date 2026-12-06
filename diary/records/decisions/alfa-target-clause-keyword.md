---
{
  "date": "2026-06",
  "id": "alfa-target-clause-keyword",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-target-clause-keyword (June 2026)

The `target_clause` rule accepts an optional `_CLAUSE_KW` ("clause") after the `target` keyword, matching the full Axiomatics ALFA syntax `target clause <expr>`.

**WHY**: Axiomatics ALFA consistently uses `target clause <expr>`. The ALFA spec grammar uses the two-word form. Our synthetic test fixtures were written without `clause` and happened to work (because `clause` was parsed as a DOTTED_ID attr_path, leaving the expression to follow — which happened to parse correctly for simple fixtures). Real-world policy files expose the gap immediately. Adding `_CLAUSE_KW?` preserves backward compatibility with either form.