---
{
  "date": "2026-06",
  "id": "yacal-spec-schema-has-three-yaml-bugs",
  "kind": "lesson",
  "level": "principle",
  "retired": {
    "date": "2026-12-06",
    "reason": "The three YAML authoring bugs are fixed in the CSD-02 schema, and the patch that worked around them is removed."
  }
}
---
## yacal-spec-schema-has-three-yaml-bugs (June 2026)

**Rule:** Patch `acal-core-yaml-v1.0-structure.schema.yaml` before handing it to the `referencing` library. Three YAML authoring bugs cause crashes:
1. `ExactMatchIdReferenceType.allOf[1]` has `properties: null` — strip the key
2. `$defs.QuantifiedExpressionTypeTree` is a bare YAML list — wrap it in `{"oneOf": [...]}`
3. `ArgumentTypeTree.oneOf[1].required` is a scalar string — promote to `[string]`

**Why:** These bugs exist in the upstream spec repo. The `referencing` library raises `AttributeError: 'NoneType' object has no attribute 'values'` (or similar) when it encounters them during schema resolution. The fix lives in `_patch_schema()` in `validator.py`. These have been filed upstream; remove the patches when the spec repo fixes them.