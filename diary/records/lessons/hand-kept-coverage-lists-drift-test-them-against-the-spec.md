---
{
  "date": "2026-12-15",
  "id": "hand-kept-coverage-lists-drift-test-them-against-the-spec",
  "index": "A hand-kept list of what a check covers drifts silently; derive it from the spec, or test it against the spec in both directions",
  "kind": "lesson",
  "level": "detail"
}
---
## hand-kept-coverage-lists-drift-test-them-against-the-spec (December 15, 2026)

**Rule**: When a check depends on a list of cases (functions, properties, types), derive the
list from the spec's machine-readable files, or keep it by hand and add a test that compares it
with them in both directions. A hand-kept list with no such test reports nothing about what it
leaves out.

**Why**: Three hand-kept lists turned out to be wrong in one session. The validators' bag check
knew about a dozen function families out of the spec's 273 functions. A copy of the same list
inside the ALFA reader had the same holes. The readers' shared bag helper matched
`-bag-union` and `-bag-intersection`, names no spec defines, so a union's result was never
treated as a bag. Every suite passed throughout, and seven "valid" fixtures that were not
type-correct passed with them. The function table that replaced the lists matched the spec's
identifier files on its first test run, which only a test could show.
