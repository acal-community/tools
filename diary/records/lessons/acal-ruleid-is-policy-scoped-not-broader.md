---
{
  "date": "2026-07",
  "id": "acal-ruleid-is-policy-scoped-not-broader",
  "kind": "lesson",
  "level": "principle"
}
---
## acal-ruleid-is-policy-scoped-not-broader (July 2026)

**Rule:** Before treating a possible identifier collision as a bug, check `LocalIdentifierType`'s documented scope in the core spec — `RuleId` is explicitly Policy-local ("no two rules in the same policy have the same identifier"), not namespace- or document-scoped.

**Why:** While fixing the ALFA reader's namespace-prefix bug, a Rule `Id` scheme was chosen that qualifies by namespace rather than by policy, meaning two rules with the same name in two different policies in the same namespace get the same `Id` string. This was flagged as a possible follow-up defect worth filing as an issue. Checking the core spec text first showed this is explicitly permitted — `RuleId` uniqueness was never required beyond "the same policy," and ALFA source can't even express a same-named-rule collision within a single policy. Filing that as an issue would have been tracking a non-problem. Read the spec's own scope declaration for an identifier type before treating a cross-container collision as a defect.