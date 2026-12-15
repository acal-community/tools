---
{
  "date": "2026-12-15",
  "id": "xacml-reader-reorders-functions-acal-swapped-2",
  "index": "The XACML 2.0/3.0 reader reorders the arguments of the 14 functions (and xpath-node-match) whose arguments ACAL swapped, on every route; all-of-any and any-of-all exchange with their bags",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-reader-reorders-functions-acal-swapped"
  ]
}
---
## xacml-reader-reorders-functions-acal-swapped-2 (December 15, 2026)

ACAL Core swapped the arguments of 14 functions relative to XACML so that the candidate comes
first and the pattern second: `string`/`anyURI`-`starts-with`, `-ends-with` and `-contains`,
`x500Name-match`, `rfc822Name-match`, and the six `*-regexp-match` functions. The XPath profile did
the same to `xpath-node-match`. The XACML 2.0/3.0 reader reorders the arguments wherever one of
these functions is applied:

- a direct `<Apply>`, and an XACML 2.0 `<Condition>` (read by the same code): reversed;
- a `<Match>`: lifted with the attribute's values first and the AttributeValue second;
- the function argument of a higher-order function: `any-of`, `all-of`, `any-of-any`,
  `all-of-all` and `map` treat their two value arguments alike, so those two are exchanged.
  `all-of-any` and `any-of-all` are each the other with the bags exchanged: XACML
  `all-of-any(f, A, B)` holds when every `a` has some `b` with the XACML `f(a, b)`, which is the
  ACAL `f(b, a)`, and that is ACAL `any-of-all(f, B, A)`. Exact, so no note.

`_SWAPPED_FUNCTIONS` lives in `readers/xacml.py`, and a test compares it with the spec's list.

**Why:** Without the reorder the converted call tests the opposite thing, and for the
string-to-string functions nothing else notices. The first version rewrote `all-of-any` and
`any-of-all` as quantified expressions using a recalled definition of `any-of-all` (some value of
the first bag against all of the second). XACML 3.0 and ACAL both define it the other way round
(every value of the second bag has some value of the first), so the rewrite of `any-of-all` was
wrong; the conformance case that uses it gave the same decision either way and could not show it.
