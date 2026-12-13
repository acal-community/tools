---
{
  "date": "2026-12-12",
  "id": "a-differential-test-across-serializations-finds-what-each-misses",
  "index": "Validating the same policy in every serialization and comparing the verdicts finds conversion losses no single suite sees",
  "kind": "lesson",
  "level": "detail"
}
---
## a-differential-test-across-serializations-finds-what-each-misses (December 12, 2026)

**Rule**: When several serializations share one set of rules, validate the same policy in each
and require the same verdict and the same findings. Each serialization's own suite proves only
that the rules run. The comparison proves that conversion between serializations keeps what
the rules look at.

**Why**: The first run of the differential test (every YACAL and JACAL fixture written as
XACML 4.0 and validated both ways) disagreed on 13 of them, and every disagreement was a real
defect:

- **The XACML 4.0 reader dropped a value's explicit DataType** whenever it did not need it to
  recover the value. The agreement rules compare that explicit DataType, so mismatches that
  failed in JSON passed in XML.
- **Some JSON and YAML defects have no XML form.** A bare string under an Integer is one; the
  writer was silently turning such defects into valid values.
- **A regression from content sniffing.** A JSON file opening with a comment was being
  classified as YAML.

The reader's round-trip tests had passed throughout, because they compare values by meaning,
and the explicit DataType carries no meaning beyond the type
(→ a-writer-is-the-strongest-test-of-a-reader).
