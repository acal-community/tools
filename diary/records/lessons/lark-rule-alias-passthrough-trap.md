---
{
  "date": "2026-06",
  "id": "lark-rule-alias-passthrough-trap",
  "kind": "lesson",
  "level": "principle"
}
---
## lark-rule-alias-passthrough-trap (June 2026)

**Rule**: In a Lark rule with alternation aliases (`rule: A -> alias_a | B`), the alternative WITHOUT an alias (`| B`) still invokes the method named after the RULE, not after B. Check for the distinguishing token in the items list rather than assuming the method is only called for the primary alternative.

**Why**: `not_expr: NOT_OP not_expr -> not_expr | cmp_expr` — when `| cmp_expr` matches (no `NOT_OP`), Lark still calls the `not_expr()` transformer method with `items = [cmp_expr_result]`. The method was unconditionally wrapping the result in `{"Apply": {"FunctionId": "not", ...}}`, producing `not(not(string-equal(...)))` for any comparison expression. The bug was invisible until inspecting the full output dict because parse and transform both completed without error. Fix: `has_not = any(isinstance(i, Token) and i.type == "NOT_OP" for i in items)`.