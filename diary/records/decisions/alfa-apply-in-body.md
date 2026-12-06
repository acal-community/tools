---
{
  "date": "2026-06",
  "id": "alfa-apply-in-body",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-apply-in-body (June 2026)

The `applying_kw` alternative is allowed both before `{` (ACAL convention) and inside `policy_body` / `policyset_body` (Axiomatics convention). The transformer checks for `str` items in the body list when no combining algorithm was provided in the pre-body position.

**WHY**: Axiomatics ALFA consistently puts `apply <algo>` inside the braces alongside `target clause` and rules. ACAL synthetic fixtures used the pre-brace form. Neither form is wrong — the ALFA spec is ambiguous on this point. Supporting both means the converter accepts real-world files without preprocessing.