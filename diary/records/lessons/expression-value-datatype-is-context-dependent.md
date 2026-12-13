---
{
  "date": "2026-06",
  "id": "expression-value-datatype-is-context-dependent",
  "kind": "lesson",
  "level": "principle",
  "retired": {
    "date": "2026-12-12",
    "reason": "Since CSD-02 no JACAL container forbids a typed Value under a parent that declares a DataType; the DataType-agreement rules fire, and jacal-never-errors-datatype-constraints was retired for the same reason."
  }
}
---
## expression-value-datatype-is-context-dependent (June 2026)

**Rule**: In JACAL, whether `Expression.Value.DataType` is allowed depends on WHERE in the schema the expression appears, not on the ExpressionTypeTree definition itself. Always test the specific container type before assuming TypedValueType works.

**Why**: `ExpressionTypeTree` includes `TypedValueType` as a valid option at the schema level. But many container types add `dependentSchemas` that forbid `DataType` in the Value when the parent already declares DataType. Affected containers: `ParameterType.Expression`, `AttributeType.Value[]`, `SharedVariableReferenceType.Argument.Value`, `PolicyReferenceType.Argument.Value`. Writing fixtures with `{Value: {DataType: "...", Value: ...}}` in these containers produces top-level `jsonschema:anyOf` errors that give no direct hint about which nested `dependentSchemas.DataType: {not: true}` triggered.