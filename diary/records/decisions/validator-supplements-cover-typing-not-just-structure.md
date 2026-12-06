---
{
  "date": "2026-07",
  "id": "validator-supplements-cover-typing-not-just-structure",
  "kind": "decision",
  "level": "principle"
}
---
## validator-supplements-cover-typing-not-just-structure (July 2026)

Supplementary constraint checks in the validators may enforce *typing* rules, not only structural
and uniqueness ones, and a rule belonging to the ACAL model is implemented identically in every
serialization's validator.

**Why:** The upstream catalog does not type-check function arguments at all, so a document that
passes every catalog rule can still be unevaluatable. Cardinality — bag versus single value — is the
first such rule implemented (`no-bag-in-single-value-function`), and it lives in both
`yacal-validator` and `jacal-validator` with identical wording because it constrains the model, not
a serialization of it. The tools share no library by design, so this is duplicated deliberately.

Scope is an **allow-list** of function families verified to take single values, not a deny-list of
known bag consumers. The validators resolve no ShortIdSets, so a function may appear as a short
identifier whose meaning is not knowable; an allow-list leaves anything unrecognised alone instead
of guessing, which keeps false positives at zero. Remaining limits are documented in the check's
docstring rather than left silent: `VariableReference` is not resolved to its definition, and a
short identifier is read as the core name.