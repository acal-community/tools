---
{
  "date": "2026-12-06",
  "id": "lint-json-outside-string-literals",
  "index": "Text-level JSON lints must skip string literals: a URL contains //",
  "kind": "lesson",
  "level": "detail"
}
---
## lint-json-outside-string-literals (December 6, 2026)

**Rule**: A lint that scans raw JSON text for comments or trailing commas must blank string
literals first. Inside a string, `//`, `/*` and `,}` are ordinary characters.

**Why**: jacal-validator rejected every document containing a URL as "JSON comments are not
allowed". The first real URL in a fixture was CSD-02's XPath version identifier
`https://www.w3.org/TR/xpath-31/`. Earlier fixtures used URNs, which contain no `//`, so the
false positive had never been triggered.
