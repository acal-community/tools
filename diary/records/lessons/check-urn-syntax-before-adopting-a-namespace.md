---
{
  "date": "2026-12-07",
  "id": "check-urn-syntax-before-adopting-a-namespace",
  "index": "A urn: identifier can be a valid URI and an invalid URN; check RFC 8141 namespace syntax before adopting one.",
  "kind": "lesson",
  "level": "detail"
}
---
## check-urn-syntax-before-adopting-a-namespace (December 7, 2026)

**Rule:** Before adopting a `urn:` namespace for identifiers, check its namespace identifier
against RFC 8141: 2-32 letters, digits and hyphens, not starting or ending with a hyphen. A URI
check is not enough.

**Why:** The provenance metadata used `urn:com.github.acal-community.tools:1.0:…` for months, and
it was nearly reused as the default attribute base. It is a valid URI, so the schemas and
validators accept it, but the dots make it an invalid URN. It surfaced only when the owner asked
for identifiers to be valid "by URN standards" and the rule was applied to our own namespace.
