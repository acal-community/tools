---
{
  "date": "2026-07",
  "id": "check-for-fork-before-deleting-a-duplicate",
  "kind": "lesson",
  "level": "principle"
}
---
## check-for-fork-before-deleting-a-duplicate (July 2026)

**Rule**: Two files with the same name in two directories are not necessarily a duplicate and
an original. Before deleting the "copy", diff them *both ways* — list the headings unique to
each. If each side has content the other lacks, it is a fork, and deleting either loses work.

**Why**: `policy-language-expressiveness.md` existed in both `acal-converter/docs/` and
`acal-core/docs/` after the acal-core extraction. The obvious move was to delete the stale
converter copy. It was not stale: it held the July alfa.guide alignment (all 9 combining
algorithms, the full function map, bag overloading V2) that the core copy had never received,
while the core copy held the Cedar/IAM/Rego gap analyses the converter copy lacked. The
converter copy was also *smaller* (125 lines vs 500), which made it look obviously like the
lesser one.

A one-way `diff` showed only what core added and reinforced the wrong conclusion. `comm` on
the two heading lists showed the fork immediately. The cost of getting this wrong is silent:
the deleted content does not come back, and nothing fails.