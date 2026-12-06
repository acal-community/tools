---
{
  "date": "2026-07",
  "id": "acal-spec-has-no-rule-level-target",
  "kind": "lesson",
  "level": "principle"
}
---
## acal-spec-has-no-rule-level-target (July 2026)

**Rule**: In the ACAL 1.0 spec, `RuleType` has no `Target` property — only `PolicyType` does.
A Rule-level Target (XACML's own `<Rule><Target>...`) must be AND'd into the Rule's
`Condition`, never emitted as its own `Target` key on the converted Rule.

**Why**: A July 13 session fixed `_rule()` silently dropping XACML's Rule-level `<Target>`
(turning "permit doctors" into "permit everyone") by reading it and setting `rule["Target"]` —
correct impulse, wrong shape. Nobody checked the output against yacal-validator, so the
document being spec-invalid went unnoticed for a full session plus everything after it, until
issue #5 work ran the fixture through the validator and got "Additional properties are not
allowed ('Target' was unexpected)". The fix: `_and_exprs(target_expr, condition_expr)` folds
the Target's boolean expression into Condition, the same way Cedar's `_scope_and_conditions`
folds scope into Condition — a Rule applies iff Target matches AND Condition holds, which is a
conjunction regardless of which key the source language happened to spell it with.