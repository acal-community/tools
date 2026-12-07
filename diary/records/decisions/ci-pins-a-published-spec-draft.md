---
{
  "date": "2026-12-06",
  "id": "ci-pins-a-published-spec-draft",
  "index": "CI validates against a tagged committee draft of the spec, moved deliberately",
  "kind": "decision",
  "level": "detail"
}
---
## ci-pins-a-published-spec-draft (December 6, 2026)

CI checks out the specification at a published committee-draft tag (`v1.0-csd02`), not at the
spec's `main` branch. The pin moves deliberately, as part of the work that adapts the tools to
the next draft. The tools target one draft at a time.

**WHY**: Tracking `main` meant every upstream change became a red CI run and a stream of
failure emails before anyone had adapted the tools. When the spec moved to CSD-02 the
validators broke on several fronts at once: catalog notation, profile shapes, and errors moving
between layers. Nothing distinguished "the tools are wrong" from "the spec moved". A tag is a
stable target. Moving it is a visible, reviewed step, and comparing against the next draft
is done by hand, by validating against a spec checkout (`ACAL_SPEC_DIR`).
