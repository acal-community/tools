---
{
  "date": "2026-07",
  "id": "borrowing-a-type-borrows-its-whole-identity-key",
  "kind": "lesson",
  "level": "principle"
}
---
## borrowing-a-type-borrows-its-whole-identity-key (July 2026)

**Rule**: When a new construct reuses an existing type, its uniqueness key must account for
every field that type carries — not just the one field the new use case cares about.

**Why**: `MetadataType` was first specified as `Attribute: AttributeType [*]` with
`isUnique(AttributeId)`, which reads correctly and is wrong. `AttributeType` also carries an
`Issuer`, and everywhere else in ACAL two attributes sharing an `AttributeId` while differing
in `Issuer` are meaningful. Keying on `AttributeId` alone would have made a metadata container
the one place that is forbidden, rejecting an author stamp from two issuers — an ordinary
document. It would also have made a converter re-stamping its own `tool` attribute clobber
somebody else's attribute of the same name.

The corrected key is `(AttributeId, Issuer)`, which then exposed *where* the rule can live. No
structural schema can express it: JSON Schema 2020-12 has no uniqueness-by-key (the published
schema already carries a TODO saying so on `EntityType.Attribute`), and XSD's `xs:unique` skips
any tuple with an absent field — which is every `Attribute` that omits `Issuer`, i.e. almost
all of them. The constraint catalog's existing `uniqueByProperty` takes a multi-field key list
and treats an absent field as a distinct `None`, so it expressed the amended rule with no new
machinery. Worth checking which layer can actually state a constraint before writing it into
the layer you were already editing.