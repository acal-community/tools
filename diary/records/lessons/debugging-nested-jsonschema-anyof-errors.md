---
{
  "date": "2026-06",
  "id": "debugging-nested-jsonschema-anyof-errors",
  "kind": "lesson",
  "level": "principle"
}
---
## debugging-nested-jsonschema-anyof-errors (June 2026)

**Rule**: When a JACAL document fails with `jsonschema:anyOf` at `$`, always inspect `err.context` sub-errors to find the real failure path — the top-level message just says "not valid under any of the given schemas."

**Why**: The JACAL top-level schema is `anyOf: [PolicyWrapper, BundleWrapper, RequestWrapper, ResponseWrapper]`. ANY structural error anywhere in the document surfaces as a top-level `anyOf` failure because all four branches fail. The actual error (e.g., `dependentRequired: Policy required when PolicyReference present`) is buried several levels deep in `err.context`. The `validate()` function currently only reports the top-level error; investigating requires either `--output json` with post-processing, or direct `jsonschema` API usage with `err.context` traversal.
Anti-patterns, failure modes, and hard-won rules. Most recent at top. Add an entry only when
a lesson is non-obvious — if it's standard practice or documented in the framework, skip it.

Cross-references use (→ slug-name) notation.