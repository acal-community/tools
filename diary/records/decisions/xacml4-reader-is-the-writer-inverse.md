---
{
  "date": "2026-12-12",
  "id": "xacml4-reader-is-the-writer-inverse",
  "index": "XACML 4.0 is read by the exact inverse of the writer, from the same element table; 2.0 and 3.0 keep their own path",
  "kind": "decision",
  "level": "principle"
}
---
## xacml4-reader-is-the-writer-inverse (December 12, 2026)

XACML 4.0 is read by a table-driven reader that inverts the XACML 4.0 writer, using the same
element table. Every element one side handles, the other handles too, and an element the table
does not know raises. The XACML 2.0 and 3.0 paths of the existing reader are unchanged: they
are spokes, and they map foreign constructs, which the hub reader never has to do.

This reader is also the exact XML-to-document mapping that the shared model layer needs to run
the constraint catalog over XACML 4.0 (→ one-validator-per-serialization-sharing-model-code).

**Why:** Owner decision. Writing every valid YACAL and JACAL fixture as XML and reading it back
showed the hub reader to be incomplete. It refused standard XACML 4.0 elements, and it silently
dropped `MultiRequests`, `IncludeInResult`, `StatusDetail`, `PolicyIssuer` and the function
named by `<Function Id>`. Patching it would keep the three versions interleaved in one code
path. A single table for both directions makes the round trip complete by construction.
