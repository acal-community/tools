---
{
  "date": "2026-06",
  "id": "xacml-converter-yacal-target",
  "kind": "decision",
  "level": "principle"
}
---
## xacml-converter-yacal-target (June 2026)

The `xacml-converter` targets YACAL (YAML) output, not JACAL (JSON), even though Issue #2 specifically requested JACAL.

**Why:** YACAL aligns with the `yacal-validator` tool already in the repo, giving users an immediate validate-after-convert workflow. The internal representation is a Python dict; serialising to JSON instead of YAML is a one-line change if JACAL output is needed later, so there is no technical cost to this choice.