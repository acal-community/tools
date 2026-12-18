---
{
  "date": "2026-12-18",
  "id": "xacml-semantic-changes-are-tiered-2",
  "index": "XACML constructs ACAL defines differently are tiered: error-case differences (including a rule's Target folded into its Condition) convert with a note, normal-evaluation differences are refused unless --accept-semantic-changes, --strict refuses both",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-semantic-changes-are-tiered"
  ]
}
---
## xacml-semantic-changes-are-tiered-2 (December 18, 2026)

A construct an XACML 1.x–3.0 source uses that ACAL defines differently is handled by when the
difference can show (`readers/_xacml_identifiers.py`, tiers `ERRORS` and `RESULTS`):

| The difference shows | Constructs | Default | `--accept-semantic-changes` | `--strict` |
|---|---|---|---|---|
| never | listed equivalents; the swapped functions, reordered (except `x500Name-match`); a Target's AnyOf/AllOf/Match lowered to and/or | converted | converted | converted |
| only where a rule, policy or argument is Indeterminate (`errors`) | the combining algorithms, `or`, `and`, `n-of`, the legacy XACML 1.0/1.1 algorithms; a rule with both a Target and a Condition | converted, with a note | converted, with a note | refused |
| in normal evaluation (`results`) | the `x500Name` equality functions and `x500Name-match`, `access-permitted`, a bag passed to an XACML 3.0 XPath function, a request attribute repeated with different `IncludeInResult` | refused | converted, with a note | refused |

A rule's Target and Condition become one Condition joined with `and`, because ACAL rules have no
Target. XACML makes a rule Indeterminate whenever its Target is Indeterminate; ACAL's `and` is
false if any argument is false (ACAL Annex C.3.5), so where the Target is Indeterminate and the
Condition false, the converted rule is NotApplicable instead. A rule with only one of the two,
and a Target on its own (AnyOf joined with `and`, AllOf with `or`, Matches with `and`), converts
exactly: ACAL's three-valued `and`/`or` give XACML 3.0's target results in any argument order.

The reader gates each through one method, `_semantic_change(tier, message)`. A refusal names the
flag that would convert it. `acal-convert` and `acal-explain` both take
`--accept-semantic-changes`. Because ACAL lists no XACML combining algorithm as equivalent,
`--strict` refuses every XACML 1.x–3.0 policy: it is the mode for only what the specifications
list as equivalent.

**Why:** conversion must lead to conformance or failure. A difference confined to error cases
is reported and converted, since refusing it would refuse every policy (each has a combining
algorithm). A difference in normal evaluation can change a decision on ordinary requests, so it
needs the submitter's explicit consent, given as a migration opt-in, and is reported when given.
The Target fold was an unreported error-case difference until an outside review asked what
happens to an Indeterminate Target.
