---
{
  "date": null,
  "id": "patch-attributeselectortype-unevaluateditems",
  "kind": "decision",
  "level": "principle",
  "retired": {
    "date": "2026-12-06",
    "reason": "No such patch exists in either validator; the validators use the published schemas unpatched (see validators-use-the-published-schemas-as-published)."
  }
}
---
## patch-attributeselectortype-unevaluateditems (prior session)

`_patch_core_schema_shape_bugs()` removes `unevaluatedProperties: false` from `AttributeSelectorType` and `EntityAttributeSelectorType` in the JACAL core schema at runtime.

**WHY**: The JACAL core schema's abstract base types use `unevaluatedProperties: false`, which prevents the XPath profile from adding `ContextSelectorId`. This is a spec bug — the abstract base type cannot know about subtype-specific properties. Upstream bug report is pending. The workaround must stay in the validator until fixed upstream.