---
{
  "date": "2026-12-16",
  "id": "xacml-semantic-changes-are-tiered",
  "index": "XACML constructs ACAL defines differently are tiered: error-case differences convert with a note, normal-evaluation differences are refused unless --accept-semantic-changes, --strict refuses both",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-semantic-changes-are-tiered (December 16, 2026)

A construct an XACML 2.0/3.0 source uses that ACAL defines differently is handled by when the
difference can show (`readers/_xacml_identifiers.py`, tiers `ERRORS` and `RESULTS`):

| The difference shows | Constructs | Default | `--accept-semantic-changes` | `--strict` |
|---|---|---|---|---|
| never | listed equivalents; the swapped functions, reordered (except `x500Name-match`) | converted | converted | converted |
| only where a rule, policy or argument is Indeterminate (`errors`) | the combining algorithms, `or`, `and`, `n-of`, the legacy XACML 1.0/1.1 algorithms | converted, with a note | converted, with a note | refused |
| in normal evaluation (`results`) | the `x500Name` equality functions and `x500Name-match`, `access-permitted`, a bag passed to an XACML 3.0 XPath function, a request attribute repeated with different `IncludeInResult` | refused | converted, with a note | refused |

The reader gates each through one method, `_semantic_change(tier, message)`. A refusal names the
flag that would convert it. `acal-convert` and `acal-explain` both take
`--accept-semantic-changes`. Because ACAL lists no XACML combining algorithm as equivalent,
`--strict` refuses every XACML 2.0/3.0 policy: it is the mode for only what the specifications
list as equivalent.

**Why:** conversion must lead to conformance or failure. A difference confined to error cases
is reported and converted, since refusing it would refuse every policy (each has a combining
algorithm). A difference in normal evaluation can change a decision on ordinary requests, so it
needs the submitter's explicit consent, given as a migration opt-in, and is reported when given.
