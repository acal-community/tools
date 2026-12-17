---
{
  "date": "2026-12-17",
  "id": "readers-reorder-the-functions-acal-swapped",
  "index": "Every reader of a language that writes the 14 swapped functions (and xpath-node-match) in XACML's order reorders their arguments, on every route: XACML 1.x-3.0, ALFA's named calls, Cedar's like; one shared list",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-reader-reorders-functions-acal-swapped-2"
  ]
}
---
## readers-reorder-the-functions-acal-swapped (December 17, 2026)

ACAL Core swapped the arguments of 14 functions relative to XACML so that the candidate comes
first and the pattern second: `string`/`anyURI`-`starts-with`, `-ends-with` and `-contains`,
`x500Name-match`, `rfc822Name-match`, and the six `*-regexp-match` functions. The XPath profile did
the same to `xpath-node-match`. The XACML 1.x-3.0 reader reorders the arguments wherever one of
these functions is applied:

- a direct `<Apply>`, and an XACML 2.0 `<Condition>` (read by the same code): reversed;
- a `<Match>`: lifted with the attribute's values first and the AttributeValue second;
- the function argument of a higher-order function: `any-of`, `all-of`, `any-of-any`,
  `all-of-all` and `map` treat their two value arguments alike, so those two are exchanged.
  `all-of-any` and `any-of-all` are each the other with the bags exchanged: XACML
  `all-of-any(f, A, B)` holds when every `a` has some `b` with the XACML `f(a, b)`, which is the
  ACAL `f(b, a)`, and that is ACAL `any-of-all(f, B, A)`. Exact, so no note.

The other readers do the same, because their languages write these functions in XACML's order:

- **ALFA** compiles to XACML. Its own standard library (`system.alfa`) declares, for example,
  `anyURIStartsWith : string anyURI -> boolean` and `stringRegexpMatch : string string`, the
  pattern first. A named call to one of these functions, or to `xpathNodeMatch`, is reversed.
  ALFA's grammar here has no other route to them (no function references, no regexp operator).
- **Cedar's `like`** becomes `string-regexp-match` with the attribute first and the regular
  expression second.

The list lives once, in `readers/_swapped.py`, which every reader imports; a test compares it
with the spec's list. Tests evaluate the converted ALFA and Cedar calls with ACAL's own
definitions, and fail without the reordering.

**Why:** Without the reorder the converted call tests the opposite thing, and for the
string-to-string functions nothing else notices. The ALFA and Cedar readers had the same inversion after the XACML
reader was fixed; two ALFA tests had been written in ACAL's order and encoded it. The first version rewrote `all-of-any` and
`any-of-all` as quantified expressions using a recalled definition of `any-of-all` (some value of
the first bag against all of the second). XACML 3.0 and ACAL both define it the other way round
(every value of the second bag has some value of the first), so the rewrite of `any-of-all` was
wrong; the conformance case that uses it gave the same decision either way and could not show it.
