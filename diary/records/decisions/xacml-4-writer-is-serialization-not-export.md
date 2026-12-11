---
{
  "date": "2026-12-10",
  "id": "xacml-4-writer-is-serialization-not-export",
  "index": "An XACML 4.0 writer is hub serialization, unblocked; it comes after acal-validate and before the XML catalog layer",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "xacml-writer-is-not-blocked"
  ]
}
---
## xacml-4-writer-is-serialization-not-export (December 10, 2026)

An XACML 4.0 writer is a hub serialization. It sits beside the YACAL and JACAL writers, is not
part of the hard `acal-export` problem, and nothing blocks it. Generating XACML 4.0 XML uses
`ElementTree`, as reading it does. Its output can be validated in pure Python with
`xacml-validator`.

Priority (owner): after `acal-validate`, before the XML catalog layer.

**WHY**: The writer was long believed blocked because XSD 1.1 seemed to need commercially
licensed Saxon EE. That was wrong twice over. Writing XML never needed a schema processor.
And XSD 1.1 validation does not need Saxon either: `xmlschema` does it, with one fix to
`elementpath` (→ xacml-validator-validates-xsd11-with-xmlschema).

The payoffs:

- `XACML 4.0 → YACAL → XACML 4.0` round-trip tests, the strongest correctness check
  available to this codebase.
- GitHub issue #1 (XACML 3.0 → XACML 4.0) closes, since it is only import-a-spoke then
  serialize-the-hub.
- An XACML 3.0 user can vet a policy *as XACML 4.0 XML*, which is the use case
  `xacml-validator` exists for.
