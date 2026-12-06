---
{
  "date": null,
  "id": "jacal-profile-composition-uses-type-tree-refs",
  "kind": "decision",
  "level": "principle"
}
---
## jacal-profile-composition-uses-type-tree-refs (prior session)

The JACAL composed root schema references `*TypeTree` names (e.g., `XPathPolicyDefaultsTypeTree`), NOT `*TypeExtension` like YACAL does.

**WHY**: The JACAL XPath profile schema was authored to use `*TypeTree` as the `$ref` target for dynamic anchors. YACAL requires a corrective patch at runtime (`*TypeTree` → `*TypeExtension`); JACAL uses the correct names as-authored and requires no patch.