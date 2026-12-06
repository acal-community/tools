---
{
  "date": "2026-06",
  "id": "dsl-vs-format-is-the-first-fork-for-new-readers",
  "kind": "lesson",
  "level": "principle"
}
---
## dsl-vs-format-is-the-first-fork-for-new-readers (June 2026)

**Rule**: When adding a new source language to `acal-converter`, the first question must be "is this a structured data format or a DSL?" — this determines the entire dependency and parsing strategy before any semantic analysis is useful.

**Why**: Structured formats (XML, JSON, YAML) delegate parsing to a standard library and the reader's job is purely semantic mapping. DSLs require an actual parser (tokenizer + grammar), which introduces a new dependency, a new error type, and a fundamentally different implementation shape (grammar file + Transformer class vs. a few library calls). Starting the gap analysis with semantic coverage questions before settling this produces a detailed mapping that then needs to be rebuilt around whichever parser is chosen. The `import-model` skill now explicitly surfaces this as Phase 2's first question and branches the interview accordingly.