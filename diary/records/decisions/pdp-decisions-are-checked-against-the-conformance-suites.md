---
{
  "date": "2026-12-20",
  "id": "pdp-decisions-are-checked-against-the-conformance-suites",
  "index": "corpus/test_decisions.py evaluates every converted OASIS and AuthzForce case through acal-evaluate's loader, in all three serializations, and compares the Decision with the suite's expected response; every difference is a gap, an unsupported feature, or listed with its reason",
  "kind": "decision",
  "level": "detail"
}
---
## pdp-decisions-are-checked-against-the-conformance-suites (December 20, 2026)

`corpus/test_decisions.py` converts each case of the OASIS XACML 1.x and 2.0 conformance suites
and of AuthzForce's XACML 3.0 tests. It writes the converted documents as JACAL, YACAL and
XACML 4.0 and evaluates them through `acal-pdp`'s own loader: detection, validation of the JACAL,
reading. The three serializations must give the same result. The Decision is compared with the
case's expected response. A difference is accepted only when:

- the evaluation reached a gap or an unsupported optional feature, and the decision is then
  Indeterminate; or
- the case is listed in `EXPLAINED` with its reason. A listed case that agrees fails, so the list
  cannot go stale.

A case the converter refuses, or whose conversion is not valid ACAL, is not evaluated. Only the
Decision is compared.

**Why:** tests written from one reading of the text share its blind spots. The suites' expected
responses were written independently of this project.
