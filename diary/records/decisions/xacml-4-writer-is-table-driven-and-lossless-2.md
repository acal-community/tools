---
{
  "date": "2026-12-21",
  "id": "xacml-4-writer-is-table-driven-and-lossless-2",
  "index": "The XACML 4.0 writer is driven by one element table, writes values with their types, and refuses what XACML 4.0 cannot hold",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "xacml-4-writer-is-table-driven-and-lossless"
  ]
}
---
## xacml-4-writer-is-table-driven-and-lossless-2 (December 21, 2026)

`acal-core` writes XACML 4.0 (`acal-convert --to xacml`, always 4.0) from the document model.
One table lists every element: its attributes, and its children in the schema's sequence
order, each with how it is written.

**How the document model maps to XML:**
- Scalar properties become attributes.
- Text properties (`Description`, `StatusMessage`, `ShortIdSetReference`,
  `RequestEntityReference`) become elements.
- `Condition` and `Target` wrap their expression.
- The JSON-only wrappers (`CombinerInput`, `Argument`, `Expression`, `Domain`, `Iterant`,
  `PolicyDefaults`, `RequestDefaults`) disappear, and their contents become direct children.

**Values carry their types:**
- The typed form writes both its DataType and its value.
- A bare value under a parent that declares the type is written as text alone.
- A bare value in an expression gets the type its form denotes: a boolean, an integer or a
  non-integral number gets the Boolean, Integer or Double DataType, and a string is a String.
  The exception is an integer whose inherited data type is Double (a function argument that
  takes a Double, a Double parameter's default, or an argument for a Double parameter of a
  definition in the same document): it gets the Double DataType, as JACAL 5.2.2.1 item 3 makes it
  a Double. An argument for a Double parameter of a definition in another document cannot be
  typed this way (→ xacml-writer-types-an-integer-that-inherits-double-as-double).

**Namespaces.** An XPath selector's `Namespaces` become `xmlns:` declarations on the selector.
The writer's own profile prefixes reuse a prefix the document already binds to that namespace,
and otherwise avoid every prefix it binds. That keeps the output a fixed point under
read-then-write.

**Two forms beyond the core schema.**
- *The XPath profile's `xpathExpression` value* (`XPathCategory`, `XPath`, an optional
  `XPathVersion`, and `Namespaces`) is written as attributes of `<Value>`, with xmlns
  declarations and no DataType.
- *The unadopted `Metadata` proposal* takes the XML form in its own fragment: after
  `Description` in a Policy, first in a Bundle, with Attribute children only. Output that
  carries it is valid only with that proposal applied.

**Refusals and requirements.** An unknown property, any other structured value, `Content` in
`Metadata`, or anything else XACML 4.0 cannot hold raises `XACMLWriterError`. So does a bare
value that cannot denote its parent's DataType (the string `"42"` under Integer). That defect
of the JSON/YAML form has no XML form, since in XML every value is text, and writing it would
silently turn an invalid value into a valid one. So does an
object missing an attribute or child the schema requires. Nothing is dropped, and nothing
incomplete is written.

**Tested against two oracles:**
- *The published schemas.* Every valid YACAL and JACAL fixture in the repo writes as
  schema-valid XACML 4.0, and the XACML 4.0 fixtures and spec examples reach a fixed point.
- *The reader.* All 39 valid YACAL and JACAL fixtures, written as XML, read back to the same
  document (→ xacml4-reader-is-the-writer-inverse).
- *The schema itself.* A test compares the table with the XSDs: attributes, child order,
  repetition, and required attributes and children.

**Why:** Hub serialization is lossless by definition (→ acal-is-a-hub-not-a-xacml-dialect).
The table keeps the writer small and checkable against the schema. Compared with encoding
through `xmlschema`, it keeps acal-core free of the validator's vendored libraries, and the
schema stays the test oracle rather than the engine.
