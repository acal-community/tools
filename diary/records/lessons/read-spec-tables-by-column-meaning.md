---
{
  "date": "2026-12-19",
  "id": "read-spec-tables-by-column-meaning",
  "index": "A generator that finds spec table columns by exact header text drops a whole table when one document words the header differently; match the column by meaning, and test with an independent reading of the spec",
  "kind": "lesson",
  "level": "detail"
}
---
## read-spec-tables-by-column-meaning (December 19, 2026)

**Rule**: Code that reads the specification's tables finds each column by what it means, not by
its exact header text, and a test reads the same tables independently, by a looser match, and
fails if anything it finds is missing from the generated output.

**Why**: The identifier-equivalents generator required a header cell equal to "Deprecated
Identifier". The Hierarchical Resource Profile's profile-identifier table says "Deprecated
Identifier(s)", so all twelve of its deprecated identifiers were silently left out. The
generated-module test passed, because it ran the same parser, and the roadmap explained the gap
wrongly, as identifiers listed only in prose. A scan that only looked for "deprecated
identifier" in a header found the table at once. The same looser scan also matched a "Deprecated
Value" table, which is not an identifier mapping, so the independent reading has to tell the two
apart.
