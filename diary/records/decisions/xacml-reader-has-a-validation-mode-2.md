---
{
  "date": "2026-12-21",
  "id": "xacml-reader-has-a-validation-mode-2",
  "index": "The XACML 4.0 reader's for_validation mode keeps what the model rules still check; xacml-validator uses it, converters do not",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xacml-reader-has-a-validation-mode"
  ]
}
---
## xacml-reader-has-a-validation-mode-2 (December 21, 2026)

`acal_core.readers.xacml.load(..., for_validation=True)` makes the XACML 4.0 reader keep what the
model rules must still check:

- an untyped `<Value>` whose position gives it no type the reader can see (a policy or shared
  variable parameter's argument) is an `UntypedText` string, checked later against the type it
  takes as a lexical form;
- the character content of a non-XML `<Body>` stays text, for the Content rules (ACAL 7.36);
- an entity value (`<Value>` holding `<Content>` and `<Attribute>`) is read as an EntityType object;
- a `<Value>` that states the String or Boolean `DataType` stays in the typed form, so a stated type
  that disagrees with its position is reported as a data type error
  (→ xacml-validation-mode-keeps-a-stated-string-or-boolean-type).

`xacml-validator` reads with it; converters read without it. A form XACML 4.0 forbids that the
schemas cannot see (`XACML4ConformanceError`, for example a `<Body>` in the wrong form for its media
type) is reported as an error, while a form the reader does not implement yet stays INCOMPLETE.

**Why:** The YAML writer cannot represent the `UntypedText` subclass, and JACAL and YACAL have no
form for an entity value yet, so a converter keeps refusing one instead of writing a document their
schemas reject.
