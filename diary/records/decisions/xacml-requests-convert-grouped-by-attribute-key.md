---
{
  "date": "2026-12-15",
  "id": "xacml-requests-convert-grouped-by-attribute-key",
  "index": "XACML 2.0/3.0 requests convert to ACAL requests; values group by (AttributeId, DataType, Issuer); shared values follow the policies' rules; request attribute ids are written in full",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-requests-convert-grouped-by-attribute-key (December 15, 2026)

The XACML 2.0/3.0 reader converts a `<Request>`:

- each XACML 3.0 `<Attributes>`, and each XACML 2.0 Subject, Resource, Action or Environment,
  becomes a RequestEntity of its category (Annex D.2 for the XACML 2.0 sections);
- values group into one RequestAttribute per (AttributeId, DataType, Issuer), in order. XACML
  gave each value its DataType and allowed an attribute twice; a designator selects by those
  three, so it sees the same bag. If one occurrence had `IncludeInResult` and another not, the
  merged attribute has it, with a note;
- `IncludeInResult`, `ReturnPolicyIdList`, `CombinedDecision`, `xml:id`, `MultiRequests` and
  `<Content>`/`<ResourceContent>` (canonical XML, MediaType `application/xml`) carry across;
  `RequestDefaults` is judged as a policy's XPath declaration is; XACML 2.0's `IssueInstant` is
  dropped with a note (refused under `--strict`);
- attribute ids, categories and issuers follow the policies' rules (content changes), so a
  converted request matches its converted policy. A request cannot hold the short identifier
  set, so a qualified attribute id is written in full, the URI the policy's `{attr}<name>`
  expands to.

The corpus suite judges every case's request (489) as it judges policies. It found that the
XACML 4.0 reader declared an embedded document's namespaces only on its root, so content
declaring a prefix below the root could not be read back; each element now declares what its
scope adds.

**Why:** converting XACML 3.x to the three ACAL serializations includes requests: a policy is
of no use without requests its PDP can evaluate, and the values they share must stay in step.
The old reader warned that ACAL dropped `IncludeInResult`; ACAL keeps it, and the warning was
wrong.
