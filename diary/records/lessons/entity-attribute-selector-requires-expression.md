---
{
  "date": "2026-06",
  "id": "entity-attribute-selector-requires-expression",
  "kind": "lesson",
  "level": "principle"
}
---
## entity-attribute-selector-requires-expression (June 2026)

**Rule**: `EntityAttributeSelectorType` requires BOTH `Path` (inherited from `BaseAttributeSelectorType`) AND `Expression` (added by `EntityAttributeSelectorType` itself) — unlike `AttributeSelectorType` which only needs `Path` and `Category`.

**Why**: When building an `XPathEntityAttributeSelector` fixture, omitting `Expression` produces a top-level `jsonschema:anyOf` failure with no direct pointer to the missing field. The distinction from `AttributeSelector` is easy to overlook since both descend from `BaseAttributeSelectorType` and look structurally similar at the property level.