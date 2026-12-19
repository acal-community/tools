---
{
  "date": "2026-12-19",
  "id": "profile-request-values-convert-to-what-acal-allows",
  "index": "A Multiple Decision scope of Immediate is dropped, and an Issuer on a content-selector or multiple:content-selector request attribute is dropped, each reported as a content change and refused under --strict; any other scope ACAL does not allow is refused",
  "kind": "decision",
  "level": "detail"
}
---
## profile-request-values-convert-to-what-acal-allows (December 19, 2026)

Two request values that XACML 3.0's profiles allowed are errors in ACAL's. The converter rewrites
each to what ACAL allows, reports it as a content change, and refuses it under `--strict`:

- **`scope` of `Immediate`.** The Multiple Decision Profile's `scope` attribute
  (`…:resource:scope`) with the value `Immediate`, XACML's default, is dropped. ACAL's Multiple
  Decision Profile drops the value and makes any value other than `Children` or `Descendants` an
  error; a resource with no `scope` attribute is processed as it stands, which is what
  `Immediate` meant. Only an attribute whose every value is `Immediate` is dropped; any other
  `scope` ACAL does not allow (another value, a mix, or a category other than the resource) is
  refused.
- **`Issuer` on `content-selector` and `multiple:content-selector`.** ACAL's XPath Profile says
  `content-selector` has no `Issuer`, and its Multiple Decision Profile says the same of
  `multiple:content-selector`. The Issuer is dropped. XACML 3.0 selected the context node by the
  attribute's identifier alone, so the selection is unchanged; only a policy that read the
  attribute through a designator naming that Issuer would see it differently.

**Why:** copied through unchanged, both produce a request that validates but that an ACAL PDP
answers with an error, which a conversion must not leave unreported. Each rewrite keeps what the
source meant, so it is converted and reported rather than refused.
