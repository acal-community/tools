---
{
  "date": "2026-07",
  "id": "alfa-function-map-sources-from-system-alfa",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-function-map-sources-from-system-alfa (July 2026)

`_NAMED_FUNCTION_MAP` in the ALFA reader is sourced exhaustively from `system.alfa` (the canonical Axiomatics PDP 7.x runtime declaration file), converting the XACML version prefix (`xacml:1.0`, `xacml:2.0`, `xacml:3.0`) uniformly to `acal:1.0`.

**WHY**: The prior map covered ~20 functions and was manually curated, producing "Unknown ALFA function" warnings on real Axiomatics policies (date comparisons, bag introspection, type conversions, regex matches). `system.alfa` is the authoritative short-name → URN registry for the Axiomatics dialect — all functions a PDP user can call are declared there. Sourcing from it eliminates the completeness problem and ties the map to the same reference that Axiomatics tools use.