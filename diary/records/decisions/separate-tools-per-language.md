---
{
  "date": null,
  "id": "separate-tools-per-language",
  "kind": "decision",
  "level": "principle"
}
---
## separate-tools-per-language (prior session)

Validator tooling is split into `jacal-validator` (JSON) and `yacal-validator` (YAML) rather than a single `acal-validator`.

**WHY**: XML validation requires a fundamentally different library stack (lxml, XPath, etc.) that bloats the tool for JSON/YAML users. Separate tools stay lightweight, can evolve independently, and let a Java-focused team handle XACML v4 validation separately. The constraint catalog (`acal-core-yaml-v1.0-constraints.yaml`) is shared — path evaluation works over parsed Python dicts regardless of source format.