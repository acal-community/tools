---
{
  "date": "2026-12-10",
  "id": "hub-fixtures-must-pass-the-published-schemas",
  "index": "A hand-written hub fixture is a claim about the spec; check it against the published schemas or it teaches the code the wrong rule",
  "kind": "lesson",
  "level": "detail"
}
---
## hub-fixtures-must-pass-the-published-schemas (December 10, 2026)

**Rule**: A hand-written fixture in a hub serialization (XACML 4.0, YACAL, JACAL) is a claim
about what the specification allows. Check it against the published schemas, in a test, or
the code will be built to match the fixture instead of the spec. A fixture meant to be
invalid should fail those schemas for the reason it was written for.

**Why**: Two of acal-core's XACML 4.0 fixtures used elements that XACML 4.0 had removed: a
Rule `<Target>`, and `<Obligations>` in a Result. The reader's tests passed against them for
months, and the reader accepted those elements in 4.0 input. Nothing compared the fixtures
with the schemas until `xacml-validator` existed and was run over them by hand. Reader and
schemas are now tested against each other over every XACML 4.0 fixture
(→ xacml4-input-must-conform-to-xacml4).
