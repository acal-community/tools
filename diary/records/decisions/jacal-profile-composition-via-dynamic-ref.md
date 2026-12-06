---
{
  "date": "2026-06",
  "id": "jacal-profile-composition-via-dynamic-ref",
  "kind": "decision",
  "level": "principle"
}
---
## jacal-profile-composition-via-dynamic-ref (June 2026)

Profile activation (XPath, JSONPath) is implemented by constructing an in-memory "composed root" schema with `$dynamicAnchor` entries in `$defs`, registered in the `referencing` registry alongside the core and profile schemas.

**Why:** The JACAL core schema uses `$dynamicRef`/`$dynamicAnchor` (JSON Schema 2020-12) as extension points. The spec provides a reference example (`jacal-root-schema-example-using-xpath-and-jsonpath-profiles.json`) showing the intended composition pattern. Auto-detecting profiles from document content and composing the root at runtime avoids requiring users to supply a root schema file — the tool handles it transparently.