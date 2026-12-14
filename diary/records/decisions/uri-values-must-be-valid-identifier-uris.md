---
{
  "date": "2026-12-13",
  "id": "uri-values-must-be-valid-identifier-uris",
  "index": "Every validator checks URI-typed properties against the readers' own identifier-URI rule, which lives once in acal-rules",
  "kind": "decision",
  "level": "detail"
}
---
## uri-values-must-be-valid-identifier-uris (December 13, 2026)

Every validator runs the supplementary check `uri-values-are-valid`, from `acal-rules`. Each
property the ACAL model types as URI must be a valid identifier URI:

- `PolicyId`;
- the `Id` of a ShortIdSet, SharedVariableDefinition, PolicyReference, SharedVariableReference
  or ApplicablePolicyReference;
- every `ShortIdSetReference`.

The rule is the readers' own: an absolute URI (RFC 3986), and for `urn:`, RFC 8141 syntax
(→ spoke-identifiers-stay-if-valid-and-are-qualified-otherwise). It lives once, in
`acal_rules.uris`, and acal-core's readers import it from there, so readers and validators
cannot disagree about what a valid identifier is. A test derives the list of URI-typed
properties from the JSON schema.

**Why:** Nothing checked these values. The JSON schema marks them `"format": "uri"`, which JSON
Schema validators skip unless format checking is turned on. Even when it is on, a URN with a
malformed namespace identifier, such as `urn:x:p`, is accepted. The XACML 4.0 schema types them
`xs:anyURI`, which admits relative references. So the ALFA reader's `axiomatics.demo.root`
passed all three validators as a PolicyId. One check in the shared model rules covers every
serialization identically (→ catalog-gaps-are-filled-by-counted-supplementary-checks).
