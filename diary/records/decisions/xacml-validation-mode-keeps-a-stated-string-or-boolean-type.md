---
{
  "date": "2026-12-21",
  "id": "xacml-validation-mode-keeps-a-stated-string-or-boolean-type",
  "index": "Read for validation, an XACML 4.0 <Value> that states the String or Boolean DataType stays in the typed form, so a stated type that disagrees with its position is reported as a data type error, not a value in the wrong form",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-validation-mode-keeps-a-stated-string-or-boolean-type (December 21, 2026)

In its validation mode (`for_validation=True`), the XACML 4.0 reader returns a `<Value>` with an
explicit String or Boolean `DataType` in the typed form `{"DataType": ..., "Value": text}`.
Converters still get the bare form, which the document model writes for those two types.

A String or Boolean stated where another type is expected is then a disagreement of data types
(ACAL Core 7.15 rule 3). `xacml-validator` reports it as `function-argument-datatype`, a static
type error, and `acal-evaluate --invalid indeterminate` answers processing-error for it, as
Section 8.17.2 gives for invalid static data types. A value written in a form its data type does
not have is still `value-representation-matches-datatype`, a syntax error. In JACAL and YACAL a
String cannot be stated in the typed form (JACAL 5.2.2.1 item 4); a bare string where an integer
is inherited stays a representation error there.

**Why:** read bare, a stated String could not be told from an untyped string, so the validator
reported a data type error as a value in the wrong form, and the evaluator answered syntax-error
where the text gives processing-error.
