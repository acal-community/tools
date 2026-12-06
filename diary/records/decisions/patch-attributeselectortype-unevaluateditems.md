---
{
  "date": null,
  "id": "patch-attributeselectortype-unevaluateditems",
  "kind": "decision",
  "level": "principle"
}
---
## patch-attributeselectortype-unevaluateditems (prior session)

`_patch_core_schema_shape_bugs()` removes `unevaluatedProperties: false` from `AttributeSelectorType` and `EntityAttributeSelectorType` in the JACAL core schema at runtime.

**WHY**: The JACAL core schema's abstract base types use `unevaluatedProperties: false`, which prevents the XPath profile from adding `ContextSelectorId`. This is a spec bug — the abstract base type cannot know about subtype-specific properties. Upstream bug report is pending. The workaround must stay in the validator until fixed upstream.