---
{
  "date": "2026-07",
  "id": "unconverted-constructs-raise-they-do-not-vanish",
  "kind": "decision",
  "level": "principle"
}
---
## unconverted-constructs-raise-they-do-not-vanish (July 2026) (→ ADR-0002)

Every `find()`-based builder in a reader carries an explicit known-children allowlist and
raises `XACMLUnsupportedFeatureError` on anything outside it — including valid constructs that
are simply not implemented yet.

**WHY**: A reader assembled from targeted `find()` / `findall()` calls silently ignores every
element nobody asked for. That is not a hypothetical: `_rule()` never read `<Target>`, so a
Rule's Target was dropped in every XACML version and a rule scoped to doctors converted into a
rule permitting **everyone**. `_result()` was likewise dropping Obligations, AssociatedAdvice,
Attributes, and PolicyIdentifierList — an obligation lost from a Result is an enforcement
requirement the PEP never sees.

The allowlist is the only thing that turns "we forgot to handle X" from a wrong answer into an
error message. Raising on the *unimplemented* (not merely the invalid) is the deliberate part:
a user who hits it files a bug; a user who does not hit it gets a policy that means something
other than what they wrote. (→ find-based-readers-drop-what-they-do-not-ask-for)