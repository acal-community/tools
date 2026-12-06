---
{
  "date": "2026-06",
  "id": "yacal-two-layer-validation",
  "kind": "decision",
  "level": "principle"
}
---
## yacal-two-layer-validation (June 2026)

YACAL validation runs in two layers: JSON Schema Draft 2020-12 structural validation first, then the machine-readable constraint catalog (`acal-core-yaml-v1.0-constraints.yaml`) only if structural validation passes.

**Why:** The constraint catalog enforces higher-order rules (uniqueness, reference integrity, graph acyclicity) that JSON Schema cannot express. Running catalog checks against a structurally invalid document produces confusing cascading errors. The two-layer gate keeps error messages actionable.