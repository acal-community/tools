---
{
  "date": null,
  "id": "two-layer-two-exit-code-design",
  "kind": "decision",
  "level": "principle"
}
---
## two-layer-two-exit-code-design (prior session)

The validator uses a two-layer architecture (JSON Schema structural pass → constraint catalog pass) with three exit codes (0=valid+complete, 1=fail, 2=incomplete).

**WHY**: Constraint evaluation is expensive and meaningless on structurally broken documents. Separating layers allows constraints to assume a well-formed document and focus only on semantic rules. The third exit code (incomplete) models the case where a cross-document reference can't be resolved without `--include`; silently passing would hide real gaps.