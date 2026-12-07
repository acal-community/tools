---
{
  "date": "2026-06",
  "id": "jacal-never-errors-datatype-constraints",
  "kind": "decision",
  "level": "principle",
  "retired": {
    "date": "2026-12-06",
    "reason": "CSD-02's JACAL schema admits a typed value in these positions, so the DataType-agreement rules fire; each now has an error fixture."
  }
}
---
## jacal-never-errors-datatype-constraints (June 2026)

JACAL constraint fixtures for DataType agreement rules are categorized as "structurally prevented" rather than "constraint-level errors."

**WHY**: The JACAL JSON Schema uses `dependentSchemas` with `"not": true` on `Value.DataType` in multiple contexts (AttributeType, SharedVariableReferenceType.Argument, PolicyReferenceType.Argument, ParameterType.Expression) — making the DataType-bearing forms structurally invalid. The catalog rules evaluate on every document but can never produce constraint errors for schema-valid input. Trying to create fixture documents that trigger these constraint errors inevitably produces schema errors instead, because the only inputs that would trigger the constraint are inputs the schema rejects first.