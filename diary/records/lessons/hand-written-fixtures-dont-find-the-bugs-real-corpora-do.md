---
{
  "date": "2026-07",
  "id": "hand-written-fixtures-dont-find-the-bugs-real-corpora-do",
  "kind": "lesson",
  "level": "principle"
}
---
## hand-written-fixtures-dont-find-the-bugs-real-corpora-do (July 2026)

**Rule**: A reader with 200+ passing tests and only hand-written fixtures has proven it handles
the constructs someone thought to write a fixture for — nothing about constructs nobody
thought of. Before trusting that green, run it against a real third-party corpus of the
language, not more fixtures in the same style as the existing ones.

**Why**: acal-core's Cedar reader had a full green suite and looked solid. Running it against
AWS's own cedar-examples repo (20 real policies, including their tinytodo reference app) before
writing a single new fixture found that 19 of 20 failed — one with a raw, unhandled `KeyError`
crash (`action in [Action::"A", Action::"B"]`, the multi-entity scope form, which no hand-written
fixture had ever exercised because the existing one only covered single-entity `in`), and the
rest on an operator — expression-position `in`/`is` — that had no handler at all despite being
core, constantly-used Cedar syntax. The gap wasn't a rare edge case; it was the reader's own
test corpus reflecting what its author had thought to write rather than what the language's
users actually write. (→ cedar-expr-in-is-reuse-scope-entity-designators)