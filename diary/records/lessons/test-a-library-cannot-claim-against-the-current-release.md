---
{
  "date": "2026-12-09",
  "id": "test-a-library-cannot-claim-against-the-current-release",
  "index": "A recorded 'library X cannot do Y' is a snapshot: re-test it on the current release, with real inputs, before it blocks work",
  "kind": "lesson",
  "level": "principle",
  "supersedes": [
    "saxon-he-schema-not-licensed",
    "xml-parsing-vs-xml-schema-validation"
  ]
}
---
## test-a-library-cannot-claim-against-the-current-release (December 9, 2026)

**Rule:** A recorded claim that a library *cannot* do something is a snapshot. Before it
blocks work or shapes a roadmap, re-test it against the current release, using the real
inputs: the published schemas, not a toy example. The reverse also holds: before building
around a capability, check that the specific API exists in the edition actually installed.

Two facts still hold:

- Parsing XML and validating it against an XSD are separate operations. Converters parse with
  stdlib `ElementTree` and need no schema processor.
- `saxonche`, which is Saxon HE, has no schema validation; `new_schema_validator()` raises a
  licence error.

**Why:** In June the records said that `xmlschema` had "partial or no XSD 1.1 support" and
that XSD 1.1 needed commercial Saxon EE. That kept XML validation off the roadmap for six
months. One test of `xmlschema` 4.3 against the CSD-02 schemas showed it handles XSD 1.1. The
only failure was a single `elementpath` bug, which could be fixed
(→ xacml-validator-validates-xsd11-with-xmlschema). The earlier Saxon HE lesson was the mirror
image of the same mistake: an API was assumed present and turned out not to be.
