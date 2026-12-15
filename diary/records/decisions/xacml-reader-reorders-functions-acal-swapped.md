---
{
  "date": "2026-12-15",
  "id": "xacml-reader-reorders-functions-acal-swapped",
  "index": "The XACML 2.0/3.0 reader reorders the arguments of the 14 functions (and xpath-node-match) whose arguments ACAL swapped, on every route a function is applied by",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-reader-reorders-functions-acal-swapped (December 15, 2026)

ACAL Core swapped the arguments of 14 functions relative to XACML so that the candidate comes
first and the pattern second: `string`/`anyURI`-`starts-with`, `-ends-with` and `-contains`,
`x500Name-match`, `rfc822Name-match`, and the six `*-regexp-match` functions. The XPath profile did
the same to `xpath-node-match`. The XACML identifiers remap to the ACAL ones, so the XACML 2.0/3.0
reader reorders the arguments wherever one of these functions is applied:

- a direct `<Apply>`, and an XACML 2.0 `<Condition>` (an implicit Apply, read by the same code):
  the two arguments are reversed;
- a `<Match>`: lifted with the attribute's values first and the AttributeValue (the pattern)
  second;
- the function argument of a higher-order function: `any-of`, `all-of`, `any-of-any`,
  `all-of-all` and `map` treat their two value arguments alike, so those two are exchanged;
  `all-of-any` and `any-of-all` do not, so they are written out as nested `ForAll`/`ForAny`
  quantified expressions that name each value, reported as a conversion note.

The list lives in `readers/xacml.py` as `_SWAPPED_FUNCTIONS`, and a test compares it with the
spec's own list of swapped functions in both directions.

**Why:** Without the reorder the converted call tests the opposite thing. For the string-to-string
functions nothing else notices: the output is valid, lossless across the hub serializations, and
wrong. It surfaced only because `rfc822Name-match` and the `anyURI` functions take arguments of
different types, so the new data-type check failed eight valid conformance policies. Two
conformance cases (IIC167, IIC168) combine `all-of-any`/`any-of-all` with `string-regexp-match`;
their expected decision (Permit) holds under the quantified rewrite and fails without it.
