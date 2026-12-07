---
{
  "date": "2026-12-07",
  "id": "spoke-identifiers-stay-if-valid-and-are-qualified-otherwise",
  "index": "An identifier a spoke supplies or a reader invents stays as it is if it is a valid URI (RFC 8141 syntax for urn:); otherwise it is modified.",
  "kind": "decision",
  "level": "detail"
}
---
## spoke-identifiers-stay-if-valid-and-are-qualified-otherwise (December 7, 2026)

An identifier in converted output stays exactly as the source or the reader wrote it if it is
valid: an absolute URI (RFC 3986) and, for the `urn` scheme, one whose namespace identifier has
RFC 8141 syntax (2-32 letters, digits and hyphens, not starting or ending with a hyphen) and a
non-empty namespace-specific string. Registration is not checked. Only an identifier that fails
is modified.

So the readers' own `urn:cedar:…` and `urn:custom:…` identifiers stay. An unknown ALFA
combining algorithm becomes `urn:custom:combining-algorithm:<name>`, as an unknown ALFA
function already became `urn:custom:function:<name>`, with a warning (an error under
`--strict`). A relative XACML 2.0/3.0 `Category`, `DataType`, `FunctionId`, `PolicyId` or
policy reference is refused; attribute ids are qualified
(→ attribute-ids-are-qualified-with-a-base).

**Why:** the owner's rule. Identifiers that pass may already be in use as entities elsewhere, or
belong to other specifications, and must not be changed underneath them; identifiers must
still be valid by URN standards, not merely by the project's own choices. Registration cannot
be checked offline, and unregistered URNs such as `urn:custom:…` are in real use.
