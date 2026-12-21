---
{
  "date": "2026-12-21",
  "id": "xacml-writer-types-an-integer-that-inherits-double-as-double",
  "index": "The XACML 4.0 writer writes a bare integer whose inherited data type is Double with the Double DataType, wherever the document shows that type; a reference into another document cannot",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-writer-types-an-integer-that-inherits-double-as-double (December 21, 2026)

A JSON or YAML integer whose inherited data type is Double is a Double (JACAL 5.2.2.1 item 3), so
the XACML 4.0 writer gives its `<Value>` the Double `DataType`, not the Integer one its form
alone would give. It knows the inherited type:

- for a function argument, from the function signature table;
- for a parameter's default value, from the parameter's `DataType`;
- for a `PolicyReference` or `SharedVariableReference` argument, positional or named, from the
  referenced definition's parameter, when that definition is in the document being written
  (selected by version as Section 8.13 does).

For a reference to a definition in another document the writer cannot know the parameter's type;
such an argument keeps the Integer `DataType`, and the validator rejects the output when the
parameter is a Double. The source has to state the type there. The converter README's reconvert
advisory says so.

**Why:** a valid JACAL policy converted to an XACML 4.0 policy that the validator rejected, so one
hub-to-hub conversion was not lossless (→ acal-is-a-hub-not-a-xacml-dialect).
