---
{
  "date": "2026-06",
  "id": "real-world-files-expose-synthetic-fixture-blind-spots",
  "kind": "lesson",
  "level": "principle"
}
---
## real-world-files-expose-synthetic-fixture-blind-spots (June 2026)

**Rule**: Import real-world source files as test fixtures as early as possible — synthetic fixtures cover only the grammar paths the writer thought of, not the ones a real tool vendor chose.

**Why**: The ALFA grammar built against synthetic fixtures had six gaps that would have failed on any real Axiomatics policy file: missing `target clause` keyword, `apply` inside body rather than before `{`, `and`/`or` as keyword operators, inline `{ }` advice blocks, bare policyset cross-references, and system.alfa-style declarations. None of these were invented by Axiomatics — they are all in the ALFA spec or common tooling conventions. Discovering them only requires running the converter on a real file. The cost of not importing real files early was building and debugging a grammar that was functionally useless on real input.