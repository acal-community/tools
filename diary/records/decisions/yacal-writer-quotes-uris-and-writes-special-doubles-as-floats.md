---
{
  "date": "2026-12-20",
  "id": "yacal-writer-quotes-uris-and-writes-special-doubles-as-floats",
  "index": "The YACAL writer double-quotes every URI-like string and every Version, and writes infinity and not-a-number as .inf, -.inf, .nan",
  "kind": "decision",
  "level": "detail"
}
---
## yacal-writer-quotes-uris-and-writes-special-doubles-as-floats (December 20, 2026)

Before dumping, the YACAL writer double-quotes every string that begins with a URI scheme and every
`Version` value, and writes a typed Double whose value is not finite as the YAML float `.inf`,
`-.inf` or `.nan`. The comparison normalizer treats the two spellings of a non-finite Double as
the same value.

**Why:** YACAL requires URIs and versions quoted (5.1.3, 5.3.3) and SHALL NOT accept a typed Double
whose value is not finite (5.4.4.3). The 0.3.0 writer did neither, so its output was not
conforming YACAL; the README's reconvert advisory says so. Quoting a string that only looks like a
URI changes nothing it denotes.
