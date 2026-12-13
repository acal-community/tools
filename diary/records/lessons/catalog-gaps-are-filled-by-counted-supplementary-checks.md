---
{
  "date": "2026-12-12",
  "id": "catalog-gaps-are-filled-by-counted-supplementary-checks",
  "index": "Where the constraint catalog is wrong or incomplete, add a supplementary check and count it; never document a silent false negative as a known gap",
  "kind": "lesson",
  "level": "principle",
  "supersedes": [
    "yacal-catalog-gaps-must-be-patched-locally"
  ]
}
---
## catalog-gaps-are-filled-by-counted-supplementary-checks (December 12, 2026)

**Rule:** When the upstream constraint catalog is wrong or incomplete, implement a
supplementary check in the validators' model layer, and count it in `constraints_total` and
`constraints_evaluated`. Never document a silent false negative as a "known gap." Where a
supplementary check overlaps a catalog rule, the catalog's own finding is the one kept
(→ supplementary-checks-yield-to-overlapping-catalog-findings).

**Why:** The validators are meant to be the gold-standard reference implementation. The
catalog has repeatedly fallen short:

- There is no rule for duplicate Rule ids within a Policy.
- An earlier catalog path for ShortId-name uniqueness matched no real document form. It was
  checked locally until upstream fixed the path.
- The catalog's data-type agreement rules compare only explicit DataTypes, so a bare string
  `"42"` under an integer attribute passed (→ bare-values-must-denote-their-datatype).

Each gap became a counted check, so coverage reporting stays accurate
(→ constraint-coverage-is-always-reported).
