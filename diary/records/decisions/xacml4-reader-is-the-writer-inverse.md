---
{
  "date": "2026-12-12",
  "id": "xacml4-reader-is-the-writer-inverse",
  "index": "XACML 4.0 is read by the exact inverse of the writer, from the same element table; 2.0 and 3.0 keep their own path",
  "kind": "decision",
  "level": "principle"
}
---
## xacml4-reader-is-the-writer-inverse (December 12, 2026)

XACML 4.0 is read by a table-driven reader (`readers/xacml4.py`) that inverts the XACML 4.0
writer, using the same element table, including which children repeat and which attributes
and children are required. An element's children are matched to the table's slots in schema
order. An element, attribute or child out of place, or a required one missing, raises
`XACML4ConformanceError`. Identifiers are never rewritten, and values keep their types.

- **Explicit DataTypes are kept.** A `<Value>` with its own DataType attribute is read in the
  typed form (Boolean and String excepted, which the model never writes typed), because the
  model rules compare that DataType with the parent's, a parameter's, or what an iterant must
  be. Dropping it once let a mismatch pass in XML that failed in JSON.
- **Content.** A JSON body is read as its parsed value. An XML body is read as canonical XML
  text, its original prefixes kept.
- **Two forms beyond the core schema.** The XPath profile's `xpathExpression` value is read
  from the attributes of `<Value>`, its namespace bindings carried as `Namespaces`. The
  unadopted `Metadata` proposal's XML form is read in its slot, with Attribute children only. The XACML 2.0 and 3.0 paths of the existing reader are unchanged: they
are spokes, and they map foreign constructs, which the hub reader never has to do.

This reader is also the exact XML-to-document mapping that the shared model layer needs to run
the constraint catalog over XACML 4.0 (→ one-validator-per-serialization-sharing-model-code).

**Why:** Owner decision. Writing every valid YACAL and JACAL fixture as XML and reading it back
showed the hub reader to be incomplete. It refused standard XACML 4.0 elements, and it silently
dropped `MultiRequests`, `IncludeInResult`, `StatusDetail`, `PolicyIssuer` and the function
named by `<Function Id>`. The new reader then refused the specification's own XPath examples,
which exposed one more silent loss: the old reader had turned every `xpathExpression` value
into an empty string. Patching it would keep the three versions interleaved in one code
path. A single table for both directions makes the round trip complete by construction.
