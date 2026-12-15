---
{
  "date": "2026-12-15",
  "id": "spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-2",
  "index": "An identifier a spoke supplies or a reader invents stays if valid (RFC 8141 syntax for urn:); otherwise attribute, policy, category and notice ids are qualified with a base, issuers encoded as XML Names, others refused",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "spoke-identifiers-stay-if-valid-and-are-qualified-otherwise"
  ]
}
---
## spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-2 (December 15, 2026)

An identifier in converted output stays exactly as the source or the reader wrote it if it is
valid: an absolute URI (RFC 3986) and, for the `urn` scheme, one whose namespace identifier has
RFC 8141 syntax and a non-empty namespace-specific string. Registration is not checked. Only an
identifier that fails is modified.

So the readers' own `urn:cedar:…` and `urn:custom:…` identifiers stay. An unknown ALFA
combining algorithm becomes `urn:custom:combining-algorithm:<name>`, as an unknown ALFA function
already became `urn:custom:function:<name>`, with a warning (an error under `--strict`).

A value an XACML 2.0/3.0 policy shares with requests, PEPs or other documents, in a form ACAL does
not allow, is rewritten so the output conforms, as a content change (reported old → new, refused
under `--strict`):

- AttributeId: `<id-base><name>` (→ attribute-ids-are-qualified-with-a-base);
- PolicyId and policy references: `<policy-id-base><name>`
  (→ spoke-policy-ids-are-qualified-with-a-base);
- Category and XPathCategory: `<category-base><name>`, default
  `https://github.com/acal-community/tools/id/category/`;
- ObligationId and AdviceId (a NoticeExpression's Id): `<notice-id-base><name>`, default
  `https://github.com/acal-community/tools/id/notice/`;
- Issuer (an XML Name in ACAL, any string in XACML): each character a Name forbids at its
  position becomes `_xHHHH_`, and an `_` that would begin such a sequence is itself encoded, so
  the rule is one-to-one and reversible (`readers/_shared_ids.py`).

Names are percent-encoded as for attribute ids. A relative `DataType` or `FunctionId` is still
refused: there is no request-side value to keep in step with, and no conforming rewrite means
the same.

**Why:** identifiers that pass may already be in use elsewhere and must not change underneath
their users; identifiers must still be valid by URN standards, not merely by the project's
choices. Conversion must yield conformance or failure: for a value the outside world shares,
a one-to-one rewrite applied identically to requests keeps decisions unchanged, where refusing
left the AuthzForce corpus's URL issuers, relative categories and notice ids unconvertible.
