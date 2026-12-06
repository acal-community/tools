---
{
  "date": "2026-06",
  "id": "schema-dependent-required-vs-constraint",
  "kind": "lesson",
  "level": "principle"
}
---
## schema-dependent-required-vs-constraint (June 2026)

**Rule**: When building JACAL test fixtures for constraints that the schema also enforces structurally (e.g., via `dependentRequired`, `uniqueItems`, `dependentSchemas`), the constraint catalog rule will never fire — the schema catches it first. Categorize these fixtures as "structural" in the test suite rather than "constraint."

**Why**: Several constraints from the ACAL catalog were implemented twice: once in the JSON Schema (as structural enforcement) and once in the constraint catalog (as a semantic rule). Examples: `bundle-policyreference-requires-policy` uses both `dependentRequired` in schema and a `nonEmptyWhenPresent` catalog rule; `shortidset-reference-no-repeat` (duplicate path) is caught by `uniqueItems: true`. Discovering this required validating the same fixture in multiple ways and examining sub-errors, not just top-level error messages. The fixture still demonstrates "invalid document" behavior; it just isn't a constraint-layer test.