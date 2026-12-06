---
{
  "date": "2026-12-06",
  "id": "an-unevaluated-rule-must-never-count-as-evaluated",
  "index": "A rule-driven checker must report rules it skipped or crashed on, never count them as run",
  "kind": "lesson",
  "level": "detail"
}
---
## an-unevaluated-rule-must-never-count-as-evaluated (December 6, 2026)

**Rule**: In any checker driven by an external rule set, every rule must end in exactly one
of two counted states: evaluated, or not evaluated with a reason the user sees. An
unrecognised rule kind and a rule that raised both belong in the second state. Check this
by feeding the checker a rule it cannot handle and asserting the run is reported
incomplete.

**Why**: The constraint evaluator skipped unknown kinds without counting them, and counted
a rule that raised as evaluated. When the upstream catalog moved to relative,
`ObjectLocations`-scoped paths, seven rules raised on every document and a new rule kind
was dropped. Yet the summary said every constraint ran, and documents with duplicate
Parameter names and Policy ids passed. The failure surfaced only as test noise ("unexpected
warnings"), not as a validator verdict, and an ordinary user would have seen PASS. Some
rules also matched nothing without raising (a `..` step mid-path was read as a key name),
which no counter can catch. That needs a separate guarantee: every rule has a fixture
that reaches it.
