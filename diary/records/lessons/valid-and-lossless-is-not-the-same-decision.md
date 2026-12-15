---
{
  "date": "2026-12-15",
  "id": "valid-and-lossless-is-not-the-same-decision",
  "index": "A conversion that validates and round-trips identically across the hub can still decide differently from its source; only a type clash or a decision oracle shows it",
  "kind": "lesson",
  "level": "detail"
}
---
## valid-and-lossless-is-not-the-same-decision (December 15, 2026)

**Rule**: Validity of the output, and identity across the three hub serializations, say nothing
about whether the converted policy decides as its source did. Where a source language and ACAL
give one identifier different behaviour, check every such difference against the spec's own list,
and use cases that carry an expected decision (a conformance suite's responses) as the oracle.

**Why**: Every XACML 3.0 conversion that used one of the 14 functions whose arguments ACAL swapped
was valid, identical across XACML 4.0, JACAL and YACAL, and testing the reverse of what its source
tested. The corpus harness reported 467 clean conversions with that inversion inside them. It was
found only because some of those functions take arguments of different types, which the data-type
check then rejected; the string-to-string ones would never have been noticed.
