---
{
  "date": "2026-12-20",
  "id": "extending-a-jsonschema-validator-class-does-not-reach-other-resources",
  "index": "A keyword overridden with jsonschema.validators.extend is not used inside a $ref'd resource that declares $schema",
  "kind": "lesson",
  "level": "detail"
}
---
## extending-a-jsonschema-validator-class-does-not-reach-other-resources (December 20, 2026)

**Rule:** A keyword overridden through `jsonschema.validators.extend` applies only to the schema the
validation starts in. Test an override on an instance whose failing value sits behind a `$ref` into
another registered resource, not on a one-file schema.

**Why:** The ECMA-262 `pattern` override passed its unit test but changed nothing in the validators:
every ACAL pattern lives in the core schema, reached through `$ref` from the composed root, and
jsonschema validates such a resource with the class registered for its `$schema`.
