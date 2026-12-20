---
{
  "date": "2026-12-20",
  "id": "readers-keep-every-value-type-2",
  "index": "The XACML reader writes each value in the document model so that it, with its parent's DataType, gives back the exact value and type; XACML 4.0 text is the lexical form itself",
  "kind": "decision",
  "level": "principle",
  "supersedes": ["readers-keep-every-value-type"]
}
---
## readers-keep-every-value-type-2 (December 20, 2026)

The XACML reader (2.0, 3.0 and 4.0) writes every value into the document model, the JACAL
shape, without losing its type or text.

| ACAL DataType | Representation |
|---|---|
| String | A JSON string, exactly as written. Whitespace is part of a string. |
| Boolean | A JSON boolean. XML's `1` and `0` are accepted. |
| Integer | A JSON integer, or the typed string form beyond ±(2⁵³−1), where JSON processors stop agreeing on exact values. |
| Double | Always the typed form `{"DataType", "Value": "<lexical>"}`. |
| Any other type | The typed form. |

- **Whitespace.** XACML 1.0 to 3.0 values are trimmed for the types whose XML Schema form
  collapses whitespace, as those versions defined. XACML 4.0 element content is the lexical form
  itself and is never trimmed: ACAL takes value space, lexical space and lexical mapping from XML
  Schema "only" (ACAL Core Annex C.2.6), and element content "MUST conform to the lexical ...
  representation" (XACML 4.0 5.2.3). So `" 42"` is not an XACML 4.0 integer, and an anyURI keeps
  its text. XACML 4.0 attributes typed IdentifierType, xs:anyURI or xs:Name are collapsed as XML
  Schema collapses them: "its value is that collapsed form" (XACML 4.0 5.1.2).
- **Why Double is always typed.** A JSON number with a zero fraction reads as an integer, and
  INF and NaN have no JSON number.
- **Where the parent declares the DataType** (a RequestAttribute's values), the bare form is
  used, typed to match.
- **Only the standard full URIs count as built-in types.** A short-identifier DataType keeps
  the typed form, which is always lossless.
- **Text outside a type's lexical space** (`yes` as a boolean, `1_000` as an integer, `" 42"`
  in XACML 4.0) raises `XACMLInvalidValueError` instead of being guessed at.

**Why:** Conversion between hub serializations must be lossless (→ acal-is-a-hub-not-a-xacml-dialect).
The reader had dropped every value's DataType. A date became a plain string, a double `1.0`
became a number that reads back as an integer, a boolean written `1` stayed a string, string
whitespace was trimmed, and request attribute values were all strings whatever their declared
type. No test had a typed value, so none of it showed. An XACML 4.0 writer cannot be lossless
on top of a reader that is not. The XACML 4.0 trimming was a carry-over from the XACML 3.0 reader;
the CSD-02 text gives the hub no whitespace facet.
