---
{
  "date": "2026-12-15",
  "id": "conversions-report-content-changes-apart",
  "index": "A value changed so the output conforms is a content change, reported as kind, old and new, apart from the notes about how the source's meaning was carried across",
  "kind": "decision",
  "level": "detail"
}
---
## conversions-report-content-changes-apart (December 15, 2026)

A conversion separates two kinds of change. A **content change** alters a value, not only its
form: an attribute, policy, rule, variable, category or notice id, or an issuer, rewritten so the
output conforms. Whoever submits the converted policy must make the same change wherever the old
value is used, in requests, PEPs and other documents. Every other note says how the source's
meaning was carried across (a redefined algorithm, a lifted function, a converted XPath version).

- Readers raise `ContentChangeWarning` (in `acal_core/report.py`), carrying kind, old and new;
  the qualify steps' rewrites are content changes too.
- `ConversionReport.content_changes()` lists them all, from the mappings and from those
  warnings; `as_dict()` has them as `content_changes`, and `--provenance` stamps the mappings.
- `acal-convert` always collects the report and prints content changes first, old → new, under
  their own heading, then the other notes. Notes collected before a conversion fails are
  re-emitted rather than lost.

**Why:** a person submitting a converted policy needs to see at a glance where *content* had to
change for conformity, as well as syntax and semantics, because those changes reach beyond the
document. Mixed into one list of warnings, an issuer or id rewrite read like any other note.
