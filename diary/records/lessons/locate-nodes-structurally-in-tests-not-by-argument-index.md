---
{
  "date": "2026-07",
  "id": "locate-nodes-structurally-in-tests-not-by-argument-index",
  "kind": "lesson",
  "level": "principle"
}
---
## locate-nodes-structurally-in-tests-not-by-argument-index (July 2026)

**Rule:** Tests that reach into a converted expression tree should find the node they care about by
walking for it, not by indexing a fixed argument position.

**Why:** Eleven tests broke at once when comparisons began wrapping their operands to bridge bag
semantics — every one of them navigated `Argument[0]["AttributeDesignator"]`, and the designator had
moved. None of the assertions were wrong about *behaviour*; they were coupled to a shape that was
always subject to change. Rewriting them to search for the designator made them survive the change
and stay readable. The tell is an assertion that hardcodes a position it does not actually care
about. A helper that returns every designator under a node costs four lines and removes the whole
class of breakage.