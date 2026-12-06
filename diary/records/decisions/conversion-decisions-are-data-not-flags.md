---
{
  "date": "2026-07",
  "id": "conversion-decisions-are-data-not-flags",
  "kind": "decision",
  "level": "principle"
}
---
## conversion-decisions-are-data-not-flags (July 2026) (→ ADR-0006)

Every judgment call a *user* may legitimately make during conversion is enumerated as data, in
the `decisions:` block of `capabilities/<dialect>.yaml`: question, options, the consequence of
each, a default, the CLI flag that sets it, and a `triggers` condition. Three front-ends
consume that one definition — `--profile` (replay), `--interactive` (prompt), and the web UI
(form + download/upload).

Conversion becomes two-phase: `plan()` collects the decision points the *document actually
reaches*; `execute()` runs once they are resolved.

**WHY**: Cedar alone produced five user-facing decisions (presence fidelity, approximate
datatypes, unmapped datatypes, annotation loss, template handling). ALFA and XACML have their
own; Rego and IAM will add more. Expressing them as CLI flags leads to
`--strict --fail-closed --allow-approximate --expand-templates …` — a matrix nobody can hold in
their head, with undefined interactions, and no record of what was chosen.

The `triggers` field is what makes this better than flags rather than merely different: a
decision is raised only if the document reaches it. A Cedar policy with no decimals and no
attribute access asks nothing.

The durable artifact is a **decision profile** — an org answers once, replays across every
conversion, and can later answer "why was this policy converted this way?". For access control
that provenance is worth more than the convenience.

**What is deliberately NOT a decision**: correctness requirements. The Cedar combining
encoding (outer deny-unless-permit over inner deny-overrides) is not offered as a choice,
because the alternatives are simply wrong — offering them would be offering the user a way to
silently disable every `forbid` in their policy. A decision point is where a *reasonable person
could differ*, not where one answer is a bug.