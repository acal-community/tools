---
{
  "date": "2026-06",
  "id": "saxonche-for-xml-xsd11",
  "kind": "decision",
  "level": "principle"
}
---
## saxonche-for-xml-xsd11 (June 2026)

XACML v4.0 XML validation uses `saxonche` (Saxon C) rather than `lxml` or `xmlschema`.

**Why:** The XACML v4.0 schema uses XSD 1.1 `xs:assert` assertions. `lxml` and `xmlschema` have partial or no XSD 1.1 support. Saxon is the reference implementation for XSD 1.1. The companion Schematron file is explicitly documented in the spec as an alternative for XSD 1.0 environments, making it redundant when Saxon is available. **Caveat**: the `saxonche` pip package provides Saxon HE (Home Edition), which does NOT include schema-aware processing — that requires Saxon PE or EE. The XML validator degrades gracefully with a clear error rather than crashing (→ saxon-he-schema-not-licensed).