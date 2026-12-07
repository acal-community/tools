---
{
  "date": "2026-12-07",
  "id": "capability-matrices-are-keyed-by-document-keys",
  "index": "A capability-matrix entry is matched against document keys, so a spec key rename leaves the entry matching nothing, silently.",
  "kind": "lesson",
  "level": "detail"
}
---
## capability-matrices-are-keyed-by-document-keys (December 7, 2026)

**Rule:** When the spec renames a document key, or makes one abstract, check every capability
matrix for an entry under the old key, and prove the new key with an `export_gaps` test on a
converted document that uses it.

**Why:** `used_features` collects the keys a document contains and `export_gaps` matches matrix
entries against them. CSD-02 made the core `AttributeSelector` abstract: a document only ever
carries a profile's key, such as `XPathAttributeSelector`. Every matrix still described
selectors under `AttributeSelector`, so for every language the selector gap was never reported,
and nothing failed or warned. It surfaced only because the reader change put the new key into
converted output and someone grepped for the old one.
