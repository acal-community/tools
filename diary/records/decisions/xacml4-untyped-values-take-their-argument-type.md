---
{
  "date": "2026-12-15",
  "id": "xacml4-untyped-values-take-their-argument-type",
  "index": "An untyped XACML 4.0 <Value> in a function argument is read as that argument's type; the writer states DataType String where a string sits under an Integer, Double or Boolean argument",
  "kind": "decision",
  "level": "detail"
}
---
## xacml4-untyped-values-take-their-argument-type (December 15, 2026)

In XML every value is text, and an untyped `<Value>` takes the type its context expects
(ACAL §7.15); for a function argument, the parameter's type. The XACML 4.0 reader reads such a
value as that type: `<Value>5</Value>` under `integer-add` is the integer 5, `1` under
`boolean-equal` is true. An explicit `DataType` is kept as written, so a mismatch stays for the
validators to report. A value outside its type's lexical space is a FAIL from `xacml-validator`.

The writer is the inverse. A bare string in the document model cannot denote an Integer,
Double or Boolean, so under such an argument it is a String literal, and the writer writes
`DataType="…:string"`; elsewhere a bare string is written untyped, since it takes the argument's
type in both forms. The argument types come from one helper, `acal_core/_signatures.py`, over the
validators' signature table, with `{name}` function ids resolved where the nearest scope
references the core set.

**Why:** Reading every untyped value as a string made valid XACML 4.0 fail and its JACAL
conversion invalid. Typing it on read then showed the writer dropping a String literal's type:
the AuthzForce case with a string "5" under `integer-add` came back from XML as an integer and
passed, while its JACAL and YACAL forms failed.
