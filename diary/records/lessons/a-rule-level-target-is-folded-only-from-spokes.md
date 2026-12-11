---
{
  "date": "2026-12-10",
  "id": "a-rule-level-target-is-folded-only-from-spokes",
  "index": "ACAL RuleType has no Target: fold a spoke's Rule Target into Condition; refuse one in XACML 4.0 input",
  "kind": "lesson",
  "level": "principle",
  "supersedes": [
    "acal-spec-has-no-rule-level-target"
  ]
}
---
## a-rule-level-target-is-folded-only-from-spokes (December 10, 2026)

**Rule**: In ACAL 1.0, `RuleType` has no `Target` property; only `PolicyType` does. How a
reader treats a Rule-level `<Target>` depends on where it comes from:

- **From a spoke (XACML 2.0 or 3.0).** AND it into the Rule's `Condition`. Never emit it as
  its own `Target` key on the converted Rule. A rule applies only when its Target matches and
  its Condition holds, which is a conjunction whatever the source language calls it.
- **In an XACML 4.0 document.** Refuse it (`XACML4ConformanceError`). XACML 4.0 is the hub,
  whose schema has no Rule Target, so the element is invalid input with no meaning to
  preserve.

**Why**: A July session fixed `_rule()` dropping XACML's Rule-level `<Target>`, which had
turned "permit doctors" into "permit everyone". The fix first set `rule["Target"]`, a shape
the validators reject, and the folding into `Condition` followed. That folding was then
applied to every XACML version, 4.0 included, and a 4.0 test fixture with a Rule Target
encoded it. Read against the published schemas, that fixture fails: the reader had been
converting an element that XACML 4.0 does not have
(→ xacml4-input-must-conform-to-xacml4).
