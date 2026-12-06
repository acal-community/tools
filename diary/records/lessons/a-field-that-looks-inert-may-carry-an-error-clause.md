---
{
  "date": "2026-07",
  "id": "a-field-that-looks-inert-may-carry-an-error-clause",
  "kind": "lesson",
  "level": "principle"
}
---
## a-field-that-looks-inert-may-carry-an-error-clause (July 2026)

**Rule**: Before reusing an existing spec field as a place to park metadata, read its *own*
normative paragraph, not just its type. A field whose type is a plain attribute bag can still
carry a rule that makes populating it a hard error.

**Why**: `PolicyIssuer` is an `EntityType` — an attribute/content bag, structurally perfect for
provenance, and it was proposed as the home for exactly that. Its normative paragraph (§7.4)
requires a PDP that does not implement the Administration and Delegation profile to report an
error or return `Indeterminate` on encountering the object at all. The trigger is the field being
populated, regardless of content. Stamping conversion notes there would have made every ordinary
PDP reject or fail the policy — a converter output that breaks evaluation, which is far worse
than the reporting gap it was meant to close. The shape of a field tells you what it can hold;
only its prose tells you what happens when you hold something in it.

The same reading turned up two more constraints that shaped the design: `ContentType` support
is *optional* (§7.34, and the JSON schema tells implementers to delete the subschema if they
do not support it), so metadata carried in `Content` is metadata a conforming implementation
may drop. (→ provenance-rides-a-metadata-property-behind-an-opt-in-flag)