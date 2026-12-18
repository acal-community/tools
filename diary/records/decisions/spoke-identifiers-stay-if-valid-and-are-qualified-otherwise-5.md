---
{
  "date": "2026-12-17",
  "id": "spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-5",
  "index": "An identifier a spoke supplies or a reader invents stays if valid (RFC 8141 syntax for urn:); otherwise attribute, policy, category and notice ids are qualified with a base, every issuer is encoded one-to-one as an XML Name keeping a URL's scheme (scheme:// becomes scheme::, a literal :: escaped), rewrites never land on an id in use or reach into data, others refused",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-4"
  ]
}
---
## spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-5 (December 17, 2026)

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
- Issuer (an XML Name in ACAL, any string in XACML): **every** issuer is encoded, not only those
  that are not Names, one-to-one. A URL's `scheme://` becomes `scheme::`, which a Name allows, so
  `https://directory.hospital.example` becomes `https::directory.hospital.example`; the scheme
  stays, so `http` and `https` issuers stay distinct. `::` is reserved for that marker: a `:`
  that another `:` follows, or that begins what follows a URL's `//`, is written `_x003A_`, so
  `https:idp.example` stays as written and distinct from `https::idp.example`. Each other
  character a Name forbids at its position becomes `_xHHHH_` (eight digits above U+FFFF), and an
  `_` that would begin such a sequence is itself encoded; a Name with neither `::` nor a literal
  `_xHHHH_` sequence encodes to itself. `decode_issuer` inverts it. An empty Issuer is refused (`readers/_shared_ids.py`).

Two limits on every rewrite:

- **No rewrite lands on an identifier already in use.** Each qualify step collects the absolute
  identifiers the document already uses in that domain and refuses a rewrite equal to one,
  naming the option to change. One conversion cannot see other documents, so bases must be ones
  no other source uses; documents converted together take the same bases.
- **Data is not identifiers.** The walks stop at `Value` and `Content`, which may hold any keys,
  except to qualify the `XPathCategory` of an xpathExpression value.

Names are percent-encoded as for attribute ids. A relative `DataType` or `FunctionId` is still
refused: there is no request-side value to keep in step with, and no conforming rewrite means
the same.

**Why:** identifiers that pass may already be in use elsewhere and must not change underneath
their users. The issuer encoding gave every URL issuer an `_x002F__x002F_` that no one would
choose to configure in a PEP; `scheme::` keeps the result readable. Keeping the
scheme, and reserving `::`, keeps it one-to-one: the issuer is a trust boundary, and policies and
requests are converted separately, so no per-document check can catch two issuers merging.
Removing `scheme://` altogether would merge `http://idp.example`, `https://idp.example` and
`idp.example`; turning it into a single `:` (version 4 of this record) merged
`https://idp.example` with an issuer written `https:idp.example`, which an outside review caught. For a value the outside world shares, only a one-to-one rewrite applied identically
to requests keeps decisions unchanged. Encoding only non-Name issuers was not one-to-one (`/` and
a literal `_x002F_` both became `_x002F_`); a rewrite onto an id already present merged two
identifiers; and walking into structured values rewrote, or refused because of, data.
