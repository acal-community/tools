---
{
  "date": "2026-12-12",
  "id": "hand-written-fixtures-can-encode-the-bug-under-test",
  "index": "A fixture written to exercise a reader can itself be an invalid source policy; check fixtures against the model rules, not only the schemas",
  "kind": "lesson",
  "level": "detail"
}
---
## hand-written-fixtures-can-encode-the-bug-under-test (December 12, 2026)

**Rule**: A hand-written source fixture for a reader is a policy, and it can be an invalid one.
Before reading a failure as a reader bug, check whether the source itself is wrong. Check
fixtures against the model rules as well as the schemas.

**Why**: Issue #28 listed fixtures whose converted output passed a bag to a single-value
function. For the Cedar fixtures and the XACML 2.0/3.0 `<Match>` elements, the reader was at
fault. But the XACML 2.0 and 3.0 Conditions, and all three XACML 4.0 fixtures, passed a
designator straight into `string-equal` in the source. That is invalid in XACML 2.0, 3.0 and
4.0 alike. A faithful reader converts what the source says, so those fixtures needed
correcting; "fixing" the reader would have made it rewrite the hub. The schemas could not tell
the two apart; only the model rules could
(→ hub-fixtures-must-pass-the-published-schemas).
