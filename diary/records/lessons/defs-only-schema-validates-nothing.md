---
{
  "date": "2026-07",
  "id": "defs-only-schema-validates-nothing",
  "kind": "lesson",
  "level": "principle"
}
---
## defs-only-schema-validates-nothing (July 2026)

**Rule**: A JSON Schema file that is `$defs`-only — no root `type`/`$ref`/keywords, just a bag of
named definitions — accepts *any* instance when you validate directly against it. Before trusting
"the examples validate," confirm the schema you pointed the validator at actually has root
constraints; profile/fragment schemas usually don't, and must be composed onto a root schema
first.

**Why**: A set of profile example instances appeared to validate cleanly while carrying real
schema violations — `Apply` using `Expression` instead of `Argument` in 27 places, against
`additionalProperties: false`, and `PolicyDefaults`/`RequestDefaults` given as objects where an
array is required — and had gone unnoticed through a prior merge. The profile schema they were
checked against is `$defs`-only with no root constraints, so validating an instance against it is
a no-op that passes anything: the examples looked validated while nothing was being checked. A
partial fix applied to one occurrence only left a file internally inconsistent without revealing
the scale. The defects surfaced only when the instances were validated against the *composed*
core + XPath + JSONPath root schema — which is what jacal-validator assembles at runtime, and why
it catches this class of error when a direct check against a fragment does not. A check that runs
clean isn't evidence unless you've confirmed it was actually looking.