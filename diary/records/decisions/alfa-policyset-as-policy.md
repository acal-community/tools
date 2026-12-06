---
{
  "date": "2026-06",
  "id": "alfa-policyset-as-policy",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-policyset-as-policy (June 2026)

A `policyset_decl` that appears at the namespace level is surfaced in the ACAL neutral dict as a `"Policy"` key, not a `"PolicySet"` key.

**WHY**: The neutral dict top-level schema only has `{"Policy": ...}` and `{"Bundle": {"Policy": [...]}}` forms. A `policyset` in ALFA is structurally equivalent to a `policy` in ACAL — both have `PolicyId`, `CombiningAlgId`, `Target`, and `CombinerInput`. Emitting a `"PolicySet"` wrapper that no writer or downstream consumer handles would cause silent data loss. The writers (YACAL, JACAL) treat the neutral dict as pass-through, so the key name matters at the output level, not the ALFA source level.