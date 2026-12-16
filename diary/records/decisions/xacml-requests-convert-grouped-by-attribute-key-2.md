---
{
  "date": "2026-12-16",
  "id": "xacml-requests-convert-grouped-by-attribute-key-2",
  "index": "XACML 2.0/3.0 requests convert to ACAL requests; values group by (AttributeId, DataType, Issuer); disagreeing IncludeInResult is a results-tier change; shared values follow the policies' rules; request attribute ids are written in full",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-requests-convert-grouped-by-attribute-key"
  ]
}
---
## xacml-requests-convert-grouped-by-attribute-key-2 (December 16, 2026)

The XACML 2.0/3.0 reader converts a `<Request>`:

- each XACML 3.0 `<Attributes>`, and each XACML 2.0 Subject, Resource, Action or Environment,
  becomes a RequestEntity of its category (Annex D.2 for the XACML 2.0 sections);
- values group into one RequestAttribute per (AttributeId, DataType, Issuer), in order. XACML
  gave each value its DataType and allowed an attribute twice; a designator selects by those
  three, so for evaluation it sees the same bag. `IncludeInResult` is per XACML `<Attribute>` and
  per ACAL RequestAttribute, so if the merged occurrences disagree on it, in either order, the
  merged attribute would return values the source did not ask for: a results-tier change
  (→ xacml-semantic-changes-are-tiered), refused unless semantic changes are accepted;
- `IncludeInResult`, `ReturnPolicyIdList`, `CombinedDecision`, `xml:id`, `MultiRequests` and
  `<Content>`/`<ResourceContent>` (canonical XML, MediaType `application/xml`) carry across;
  `RequestDefaults` is judged as a policy's XPath declaration is; XACML 2.0's `IssueInstant` is
  dropped with a note (refused under `--strict`);
- attribute ids, categories and issuers follow the policies' rules (content changes), so a
  converted request matches its converted policy. A request cannot hold the short identifier
  set, so a qualified attribute id is written in full.

The corpus suite judges every case's request (489) as it judges policies.

**Why:** converting XACML 3.x to the three ACAL serializations includes requests: a policy is
of no use without requests its PDP can evaluate, and the values they share must stay in step.
The earlier rule merged disagreeing `IncludeInResult` with a note that fired in one order only;
it changes the response, so it is gated like any other normal-evaluation difference.
