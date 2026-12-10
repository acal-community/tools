---
{
  "date": "2026-12-09",
  "id": "validators-report-nonconformance-as-an-error",
  "index": "Anything that does not conform to the full specification is an error, not a warning; isolated spec examples are not documents",
  "kind": "decision",
  "level": "principle"
}
---
## validators-report-nonconformance-as-an-error (December 9, 2026)

The validators report anything that does not conform to the full specification as an
error, not as an advisory warning. A document that a schema accepts but that is not a
complete ACAL document is therefore an error. For example, `xacml-validator` rejects a
document element other than Policy, Bundle, Request, Response, ShortIdSet or
SharedVariableDefinition (`xml:fragment-root`), even though the XSD accepts any of its
global elements as the root.

Specification examples are a special case. An example that shows one operational point in
isolation, such as a bare Rule, is a fragment by design and not a document to validate. An
example written to represent a full policy is held to the full specification like any other
document.
