---
{
  "date": "2026-12-10",
  "id": "xacml4-input-must-conform-to-xacml4",
  "index": "The XACML reader refuses XACML 2.0/3.0-only elements in an XACML 4.0 document, and its acceptance is tested against the published schemas",
  "kind": "decision",
  "level": "detail"
}
---
## xacml4-input-must-conform-to-xacml4 (December 10, 2026)

In an XACML 4.0 document, the XACML reader refuses any child element that only XACML 2.0 or
3.0 defines, raising `XACML4ConformanceError`. The message names the element, and suggests
declaring the earlier version's namespace if the document is really 2.0 or 3.0. The refused
elements are:

| Parent | Refused children |
|---|---|
| `<Policy>` | `Obligations`, `ObligationExpressions`, `AdviceExpressions` |
| `<Rule>` | `Target`, `Obligations`, `ObligationExpressions`, `AdviceExpressions` |
| `<Result>` | `Obligations`, `AssociatedAdvice`, `Attributes`, `PolicyIdentifierList` |

The same elements in a 2.0 or 3.0 document are read as before. An XACML 4.0 element that the
reader does not convert yet still raises `XACMLUnsupportedFeatureError`, because the two cases
mean different things: invalid input versus a gap in the tool
(→ unconverted-constructs-raise-they-do-not-vanish).

A test holds the reader to the published XACML 4.0 schemas, through `xacml-validator`. Every
XACML 4.0 fixture the reader converts must pass the schemas, and every one it refuses as
non-conforming must fail them.

**Why:** XACML 4.0 is the hub and is read faithfully, and anything that does not conform to
the full specification is an error (→ validators-report-nonconformance-as-an-error). Allowlists
shared across versions had let a Rule `<Target>`, and the 3.0 obligation and advice elements,
pass through 4.0 documents as if they were 4.0.
