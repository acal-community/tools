---
{
  "date": "2026-06",
  "id": "import-model-skill-documents-before-code",
  "kind": "decision",
  "level": "principle"
}
---
## import-model-skill-documents-before-code (June 2026)

The `import-model` skill requires Phase 3 (writing the expressiveness doc section with all gap dispositions) to be confirmed by the user before Phase 4 (implementation) begins.

**WHY**: Gap decisions made during analysis are easy to silently reverse during implementation — a construct that was agreed to raise an error gets quietly mapped instead, and the documentation is updated after the fact to match the code. Requiring written documentation and explicit user confirmation before any code is written makes the decisions reviewable and reversible. It also produces a paper trail for why each gap was handled the way it was, which matters for security-critical policy conversion tools where silent semantic changes can be dangerous.