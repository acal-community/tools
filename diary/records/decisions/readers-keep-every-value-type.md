---
{
  "date": "2026-12-11",
  "id": "readers-keep-every-value-type",
  "index": "The XACML reader writes each value in the document model so that it, with its parent's DataType, gives back the exact value and type",
  "kind": "decision",
  "level": "principle"
}
---
## readers-keep-every-value-type (December 11, 2026)

The XACML reader (2.0, 3.0 and 4.0) writes every value into the document model, the JACAL
shape, without losing its type or text.

| ACAL DataType | Representation |
|---|---|
| String | A JSON string, exactly as written. Whitespace is part of a string. |
| Boolean | A JSON boolean. XML's `1` and `0` are accepted. |
| Integer | A JSON integer, or the typed string form beyond ±(2⁵³−1), where JSON processors stop agreeing on exact values. |
| Double | Always the typed form `{"DataType", "Value": "<lexical>"}`. |
| Any other type | The typed form, with whitespace trimmed only for types whose XML form ignores it. |

- **Why Double is always typed.** A JSON number with a zero fraction reads as an integer, and
  INF and NaN have no JSON number.
- **Where the parent declares the DataType** (a RequestAttribute's values), the bare form is
  used, typed to match.
- **Only the standard full URIs count as built-in types.** A short-identifier DataType keeps
  the typed form, which is always lossless.
- **Text outside a type's lexical space** (`yes` as a boolean, `1_000` as an integer) raises
  `XACMLInvalidValueError` instead of being guessed at.

**Why:** Conversion between hub serializations must be lossless (→ acal-is-a-hub-not-a-xacml-dialect).
The reader had dropped every value's DataType. A date became a plain string, a double `1.0`
became a number that reads back as an integer, a boolean written `1` stayed a string, string
whitespace was trimmed, and request attribute values were all strings whatever their declared
type. No test had a typed value, so none of it showed. An XACML 4.0 writer cannot be lossless
on top of a reader that is not.
