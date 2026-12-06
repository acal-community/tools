---
{
  "date": "2026-06",
  "id": "alfa-system-decl-discard",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-system-decl-discard (June 2026)

System.alfa-style declarations (`ruleCombinator`, `policyCombinator`, `type`, `category`, `function`, `infix`) are parsed by the grammar and silently discarded by the transformer — they are not collected into the symbol table.

**WHY**: These declarations are PDP runtime configuration (mapping short names to XACML URNs for combining algorithms, types, and operators). They have no ACAL equivalent — ACAL uses fixed combining algorithm URNs and does not need type or operator declarations. The grammar must accept them so `system.alfa` can be passed as an `--include` file without parse errors; the transformer discards them because they contribute nothing to the ACAL output. The `infix` body grammar uses `INFIX_BODY: /[^}]+/` (a single regex terminal matching everything except `}`) to avoid writing a full type-signature sub-grammar that will never be used.