---
{
  "date": "2026-12-07",
  "id": "readers-rewrite-local-identifiers-one-way",
  "index": "A source rule Id or VariableId that is not an ACAL local identifier is rewritten by one shared rule: forbidden characters become '.'.",
  "kind": "decision",
  "level": "detail"
}
---
## readers-rewrite-local-identifiers-one-way (December 7, 2026)

A rule `Id` or `VariableId` from a spoke that does not fit ACAL's `LocalIdentifierType` is
rewritten, never passed through and never refused outright. Every reader uses the one shared
rewrite in `acal_core/readers/_local_ids.py`: each forbidden character becomes `.`
(`urn:example:rules:permit` → `urn.example.rules.permit`), with an `id.` prefix if the result
would not begin with a letter.

- Each rewritten identifier gets one conversion note (a warning), not one per reference, and
  under `--strict` the rewrite is an error.
- A definition and all its references are rewritten alike, so evaluation is unchanged.
- Two source identifiers that would rewrite to the same string are an error naming both.
- Hub input (XACML 4.0, YACAL, JACAL) is never rewritten.

**Why:** XACML 2.0/3.0 RuleIds are very often URNs, and a Cedar `@id` is free text. Nothing in
XACML or ACAL refers to a rule by its Id, so a deterministic rewrite does not change a decision;
refusing would block very common input over a label, and keeping only the last segment would
make collisions common. One shared rewrite means one source identifier has one ACAL spelling,
whichever reader produced it. The Cedar reader previously rewrote with `-`; it was moved onto
the shared rule.
