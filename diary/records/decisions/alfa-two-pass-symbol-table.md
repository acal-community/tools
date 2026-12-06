---
{
  "date": "2026-06",
  "id": "alfa-two-pass-symbol-table",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-two-pass-symbol-table (June 2026)

The ALFA reader operates in two passes: a pre-pass (`_collect_symbols(tree)`) that walks the raw Lark `Tree` to populate a `_SymbolTable` (attribute declarations, obligation/advice URNs, namespace hierarchy), then a `AlfaTransformer(symbols, strict)` pass that resolves all paths and identifiers against the table.

**WHY**: ALFA allows shorthand attribute paths (`user.role`) where `user` is bound to a category via an `attribute { category = subjectCat }` declaration elsewhere in the file. A single-pass Lark Transformer visits nodes bottom-up and cannot resolve a shorthand path without first knowing all declarations. Policy-scoped variables are the one exception — they are tracked in `self._current_vars` inside the Transformer (reset per policy block) rather than in the symbol table, because they are short-lived and not referenced across blocks.