---
{
  "date": "2026-12-16",
  "id": "conversions-report-content-changes-apart-2",
  "index": "A value changed so the output conforms is a content change, reported as kind, old and new, apart from the notes about how the source's meaning was carried across; a refusal shows everything noted before it",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "conversions-report-content-changes-apart"
  ]
}
---
## conversions-report-content-changes-apart-2 (December 16, 2026)

A conversion separates two kinds of change. A **content change** alters a value, not only its
form: an attribute, policy, rule, variable, category or notice id, or an issuer, rewritten so the
output conforms. Whoever submits the converted policy must make the same change wherever the old
value is used, in requests, PEPs and other documents. Every other note says how the source's
meaning was carried across (a redefined algorithm, a lifted function, a converted XPath version).

- Readers raise `ContentChangeWarning` (in `acal_core/report.py`), carrying kind, old and new;
  the qualify steps' rewrites are content changes too.
- `ConversionReport.content_changes()` lists them all; `as_dict()` has them as
  `content_changes`, and `--provenance` stamps the mappings.
- `acal-convert` always collects the report and prints content changes first, old → new, under
  their own heading, then the other notes.
- **A refusal shows what came before it.** When a conversion fails partway, the notes and
  content changes made so far travel on the exception (`conversion_notes`), and `acal-convert`
  and `acal-explain` print them under `Conversion notes before the refusal:` beside the error,
  instead of as raw Python warnings.

**Why:** a person submitting a converted policy needs to see at a glance where *content* had to
change for conformity, as well as syntax and semantics, because those changes reach beyond the
document. A refusal is where a submitter most needs the full picture, not only the first error.
