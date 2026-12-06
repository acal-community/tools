---
{
  "date": "2026-07",
  "id": "find-based-readers-drop-what-they-do-not-ask-for",
  "kind": "lesson",
  "level": "principle"
}
---
## find-based-readers-drop-what-they-do-not-ask-for (July 2026)

**Rule**: A reader built from targeted `find()` / `findall()` calls silently ignores every
element it does not explicitly look for. Pair every such reader with an explicit
known-children allowlist that **raises** on anything unrecognised. Do not rely on "we handle
all the elements" — rely on the parser refusing the ones you don't.

**Why**: `_rule()` in the XACML reader read `Description`, `VariableDefinition`, `Condition`,
and the notice elements — and never read `<Target>`. A Rule's Target scopes *when the rule
applies*, so a rule that permitted only doctors converted into a rule that permits
**everyone**. This affected XACML 2.0, 3.0, and 4.0, and had shipped.

Two things kept it invisible. First, the `Policy` element already had a
`_POLICY_NON_COMBINER_CHILDREN` allowlist that raises on unknown children — so the codebase
*looked* like it enforced no-silent-drops, and the missing guard on `Rule` did not stand out.
Second, not one XACML fixture had a Rule-level Target: every rule in the suite was either
bare or condition-only, so the whole class of bug was invisible to a passing test suite.

The lesson generalises past XACML. Any `find`-based reader is a silent-drop machine by
default; the allowlist is not a nicety, it is the only thing that converts "we forgot to
handle X" from a wrong answer into an error message. Found only because a *fixture-coverage*
gap (an empty `xacml4/` directory) was being closed — the bug was in 3.0, not 4.0.
(→ empty-fixture-directory-is-a-coverage-lie)