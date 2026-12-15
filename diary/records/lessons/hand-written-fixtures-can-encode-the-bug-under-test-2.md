---
{
  "date": "2026-12-15",
  "id": "hand-written-fixtures-can-encode-the-bug-under-test-2",
  "index": "A hand-written fixture can encode the bug it should catch, an invalid source policy or the reader's own mistake; check fixtures against the model rules and real documents, not only the schemas",
  "kind": "lesson",
  "level": "detail",
  "supersedes": [
    "hand-written-fixtures-can-encode-the-bug-under-test"
  ]
}
---
## hand-written-fixtures-can-encode-the-bug-under-test-2 (December 15, 2026)

**Rule**: A hand-written source fixture for a reader is a policy, and it can be an invalid one,
or one shaped to the reader's own mistake. Before reading a failure as a reader bug, check whether
the source itself is wrong; before trusting a passing fixture, check it against the model rules
and against documents nobody here wrote.

**Why**: Issue #28 listed fixtures whose converted output passed a bag to a single-value function.
For the Cedar fixtures and XACML 2.0/3.0 `<Match>` elements the reader was at fault, but the XACML
2.0 and 3.0 Conditions and three XACML 4.0 fixtures passed a designator straight into
`string-equal` in the source; a faithful reader converts what the source says, so those fixtures
needed correcting. The reverse also happened: the XACML 2.0 reader recognised only
`urn:oasis:names:tc:xacml:2.0:core:schema:os`, a namespace XACML 2.0 does not have (its policies
use `…:2.0:policy:schema:os`), and both XACML 2.0 fixtures had been written in it. Every test
passed while no real XACML 2.0 document could be read.
