---
{
  "date": "2026-06",
  "id": "lark-keyword-discard-prefix",
  "kind": "decision",
  "level": "principle"
}
---
## lark-keyword-discard-prefix (June 2026)

All ALFA grammar keyword terminals whose string value is not needed by the transformer use the `_` prefix (e.g., `_POLICY_KW`, `_CONDITION_KW`) so Lark auto-discards them from the transformer's item lists.

**WHY**: Without `_` prefix, Lark includes named keyword terminals as `Token` objects in the children list passed to each transformer method. This makes position-based access to actual content unreliable — `policy_decl` receives `[Token('_POLICY_KW','policy'), Token('IDENTIFIER','DocAccess'), ...]` instead of `[Token('IDENTIFIER','DocAccess'), ...]`. Every method needs to filter or skip tokens, which is error-prone and verbose. The `_` prefix is idiomatic Lark for "structural glue — don't pass to transformer." Value-carrying terminals that the transformer needs (PERMIT_KW, DENY_KW, CMP_OP, etc.) keep their names.