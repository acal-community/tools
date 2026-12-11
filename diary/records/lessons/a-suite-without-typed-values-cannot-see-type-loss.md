---
{
  "date": "2026-12-11",
  "id": "a-suite-without-typed-values-cannot-see-type-loss",
  "index": "Fixtures that only use strings hide every value-typing bug; test each DataType's representation explicitly",
  "kind": "lesson",
  "level": "detail"
}
---
## a-suite-without-typed-values-cannot-see-type-loss (December 11, 2026)

**Rule**: A reader or writer that maps values between serializations needs a test for each
DataType's representation: strings with whitespace, booleans in every lexical form, integers
at the JSON exactness limit, doubles with a zero fraction and the special values, a non-core
type, and values that inherit their parent's type. Fixtures whose values are all strings
prove nothing about types.

**Why**: The XACML reader dropped every value's DataType for months while 735 tests passed.
Almost every fixture value was a string, and the one shape tested in most places (`{"Value":
"doctor"}`) was exactly the shape the bug produced. The loss surfaced only when the XACML 4.0
writer was being designed, because a writer has to put the types back. The JACAL validator
also accepted the reader's old output: a string value under an integer DataType passed
(→ readers-keep-every-value-type).
