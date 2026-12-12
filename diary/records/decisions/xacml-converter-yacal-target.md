---
{
  "date": "2026-06",
  "id": "xacml-converter-yacal-target",
  "kind": "decision",
  "level": "principle",
  "retired": {
    "date": "2026-12-11",
    "reason": "xacml-converter is retired: acal-convert reads XACML 2.0, 3.0 and 4.0 through acal-core and writes YACAL or JACAL, which superseded it. It had fallen out of CI and the README, and carried a copy of a reader bug fixed in acal-core."
  }
}
---
## xacml-converter-yacal-target (June 2026)

The `xacml-converter` targets YACAL (YAML) output, not JACAL (JSON), even though Issue #2 specifically requested JACAL.

**Why:** YACAL aligns with the `yacal-validator` tool already in the repo, giving users an immediate validate-after-convert workflow. The internal representation is a Python dict; serialising to JSON instead of YAML is a one-line change if JACAL output is needed later, so there is no technical cost to this choice.