---
{
  "date": "2026-12-18",
  "id": "xacml-requests-convert-grouped-by-attribute-key-3",
  "index": "XACML 1.x-3.0 requests convert to ACAL requests; XACML 2.0/1.x subjects of one category merge into one entity, other repeated categories stay separate; values group by (AttributeId, DataType, Issuer); disagreeing IncludeInResult is a results-tier change; shared values follow the policies' rules",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-requests-convert-grouped-by-attribute-key-2"
  ]
}
---
## xacml-requests-convert-grouped-by-attribute-key-3 (December 18, 2026)

The XACML 1.x–3.0 reader converts a `<Request>`:

- each XACML 3.0 `<Attributes>`, and each XACML 2.0/1.x Subject, Resource, Action or Environment,
  becomes a RequestEntity of its category (Annex D.2 for the XACML 2.0 sections), except that
  XACML 2.0/1.x `<Subject>` elements of one category become **one** entity: XACML 2.0 section 5.38
  says they "SHALL be treated as if they were one categorized subject", and ACAL Core 7.33 makes
  repeated categories a syntax error (or, under its Multiple Decision profile, separate
  decisions). A defaulted SubjectCategory is access-subject. Repeated XACML 2.0 `<Resource>`
  elements stay separate (XACML 2.0 leaves them to its Multiple Resources profile), and so do
  repeated XACML 3.0 `<Attributes>` of one category, which XACML 3.0 itself allows only under its
  Multiple Decision Profile and otherwise calls a syntax error, as ACAL does;
- values group into one RequestAttribute per (AttributeId, DataType, Issuer), in order, within an
  entity and when subjects merge. A designator selects by those three, so for evaluation it sees
  the same bag. `IncludeInResult` is per XACML `<Attribute>` and per ACAL RequestAttribute, so if
  merged occurrences disagree on it, in either order, the merged attribute would return values
  the source did not ask for: a results-tier change (→ xacml-semantic-changes-are-tiered-2),
  refused unless semantic changes are accepted;
- `IncludeInResult`, `ReturnPolicyIdList`, `CombinedDecision`, `xml:id`, `MultiRequests` and
  `<Content>`/`<ResourceContent>` (canonical XML, MediaType `application/xml`) carry across;
  `RequestDefaults` is judged as a policy's XPath declaration is; XACML 2.0's `IssueInstant` is
  dropped with a note (refused under `--strict`);
- attribute ids, categories and issuers follow the policies' rules (content changes), so a
  converted request matches its converted policy. A request cannot hold the short identifier
  set, so a qualified attribute id is written in full.

**Why:** a policy is of no use without requests its PDP can evaluate, and the values they share
must stay in step. Splitting same-category XACML 2.0 subjects turned one subject into an ACAL
request that is invalid, or that a Multiple-profile PDP answers as several decisions; the
2.0-versus-3.0 corpus comparison exposed it (→ two-readers-of-one-test-are-each-others-oracle).
