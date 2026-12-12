---
{
  "date": "2026-12-12",
  "id": "xacml-4-writer-is-table-driven-and-lossless",
  "index": "The XACML 4.0 writer is driven by one element table, writes values with their types, and refuses what XACML 4.0 cannot hold",
  "kind": "decision",
  "level": "principle"
}
---
## xacml-4-writer-is-table-driven-and-lossless (December 12, 2026)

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

**Namespaces.** An XPath selector's `Namespaces` become `xmlns:` declarations on the selector.
The writer's own profile prefixes reuse a prefix the document already binds to that namespace,
and otherwise avoid every prefix it binds. That keeps the output a fixed point under
read-then-write.

**Refusals.** An unknown property, the unadopted `Metadata` property, a structured value, or
anything else XACML 4.0 cannot hold raises `XACMLWriterError`. Nothing is dropped.

**Tested against two oracles:**
- *The published schemas.* Every valid YACAL and JACAL fixture in the repo writes as
  schema-valid XACML 4.0, and the XACML 4.0 fixtures and spec examples reach a fixed point.
- *The reader.* Written XML must read back to the same document. Fixtures the reader cannot
  yet read back are listed with their gap, as strict expected failures, until the table-driven
  reader closes them (→ xacml4-reader-is-the-writer-inverse).

**Why:** Hub serialization is lossless by definition (→ acal-is-a-hub-not-a-xacml-dialect).
The table keeps the writer small and checkable against the schema. Compared with encoding
through `xmlschema`, it keeps acal-core free of the validator's vendored libraries, and the
schema stays the test oracle rather than the engine.
