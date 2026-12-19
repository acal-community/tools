---
{
  "date": "2026-12-19",
  "id": "dsl-vs-format-is-the-first-fork-for-new-readers-2",
  "index": "When adding a source language, settle first whether it is a structured data format or a DSL: that decides the dependency and parsing strategy before semantic mapping is worth doing",
  "kind": "lesson",
  "level": "principle",
  "supersedes": [
    "dsl-vs-format-is-the-first-fork-for-new-readers"
  ]
}
---
## dsl-vs-format-is-the-first-fork-for-new-readers-2 (December 19, 2026)

**Rule**: When adding a reader for a new source language, the first question is "is this a
structured data format or a DSL?" Settle it before any gap analysis or semantic mapping.

**Why**: Structured formats (XML, JSON, YAML) delegate parsing to a standard library, and the
reader's job is purely semantic mapping. A DSL needs a real parser (tokenizer and grammar), which
brings a new dependency, a new error type and a different implementation shape: a grammar and a
transformer rather than a few library calls. A DSL reader outside the XACML family and ACAL is
an optional importer, so its parser goes behind an extra, as ALFA's does. Starting with semantic
coverage before settling this produces a mapping that then has to be rebuilt around whichever
parser is chosen.
