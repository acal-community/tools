---
{
  "date": "2026-07",
  "id": "alfa-bag-type-is-cardinality-not-datatype",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-bag-type-is-cardinality-not-datatype (July 2026)

When an ALFA attribute block declares `type = bag`, the string `"bag"` sets `is_bag = True` and `attr_type` is cleared to `""`. A subsequent `datatype = <type>` clause then sets the element type.

**WHY**: `"bag"` is a cardinality modifier in Axiomatics ALFA, not an XSD or ACAL data type. Storing `DataType = "bag"` in the AttributeDesignator would produce an invalid neutral dict (no PDP recognises `"bag"` as a type) and would cause the `_TYPE_IS_IN_MAP` lookup to return `None`, silently falling back to the wrong function. The correct pattern matches what Axiomatics uses in real attribute files: `type = bag` + `datatype = integer` for a typed multi-valued integer attribute.