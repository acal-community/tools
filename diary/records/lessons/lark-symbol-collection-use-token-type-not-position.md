---
{
  "date": "2026-06",
  "id": "lark-symbol-collection-use-token-type-not-position",
  "kind": "lesson",
  "level": "principle"
}
---
## lark-symbol-collection-use-token-type-not-position (June 2026)

**Rule**: When walking a raw Lark parse tree (before a Transformer runs), find Token children by `.type` attribute rather than by index position.

**Why**: In the symbol collection pre-pass (`_collect_symbols`), the initial code used `node.children[0]` to get the namespace name, expecting the first child to be DOTTED_ID. But grammar terminals appear in children in definition order — `namespace_decl: _NAMESPACE_KW DOTTED_ID "{" ...` — so with `_NAMESPACE_KW` NOT yet discarded (the raw tree includes all tokens regardless of `_` prefix), `children[0]` was the keyword token `Token('_NAMESPACE_KW', 'namespace')` and `children[1]` was the DOTTED_ID. Position-based access breaks whenever the grammar is reordered. Using `next(c for c in node.children if isinstance(c, Token) and c.type == 'DOTTED_ID')` is robust to grammar changes.