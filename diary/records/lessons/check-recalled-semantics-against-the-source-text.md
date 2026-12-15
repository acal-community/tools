---
{
  "date": "2026-12-15",
  "id": "check-recalled-semantics-against-the-source-text",
  "index": "Before encoding what a function or algorithm means, read its definition in the source spec; a recalled definition can be wrong, and an oracle case may not tell",
  "kind": "lesson",
  "level": "detail"
}
---
## check-recalled-semantics-against-the-source-text (December 15, 2026)

**Rule**: When a conversion depends on what a source-language function or algorithm means,
read its definition in that language's specification before writing the rewrite, and quote it in
the record. Do not rely on a recalled definition, and do not take a passing oracle case as
confirmation unless the case distinguishes the alternatives.

**Why**: The `any-of-all` rewrite was written from a recalled definition (some value of the first
bag against all values of the second) and committed. XACML 3.0 defines the opposite quantifier
order. The conformance case meant to check it gave Permit under both readings, so it passed. The
error surfaced only when the XACML 3.0 text was read to answer a different question.
