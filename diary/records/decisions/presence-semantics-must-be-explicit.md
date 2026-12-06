---
{
  "date": "2026-07",
  "id": "presence-semantics-must-be-explicit",
  "kind": "decision",
  "level": "principle"
}
---
## presence-semantics-must-be-explicit (July 2026) (→ ADR-0003)

Every reader emits `MustBePresent` **explicitly** on every `AttributeDesignator` it
synthesizes, set to whatever reproduces the **source language's real runtime behaviour**.
Never omit it and never silently harden it. Where the faithful value means the policy can fail
open, that is reported as a fidelity note; `--fail-closed` offers the hardened variant as a
deliberate, declared deviation.

**WHY**: Three readers, three different behaviours, only one of them defensible.

- **XACML** carries `MustBePresent` from the source — correct: the author decided.
- **ALFA** *omitted it entirely*, so the converted policy's behaviour fell back to an ACAL
  schema default that reflects nothing ALFA meant. Every ALFA-converted deny rule referencing
  an attribute the PDP does not supply could fail open, silently, with no diagnostic.
- **Cedar** was going to be hardened to `MustBePresent: true` on the reasoning that a `forbid`
  with a missing attribute should deny. Asking Cedar's own evaluator killed that: Cedar
  **skips** a policy it cannot evaluate, so the `forbid` does not fire and the decision is
  **Allow**. Cedar fails open. `true` would have been *safer than Cedar* — and therefore a
  different policy.

The line that resolves it: **a converter that changes decisions is not a converter.** Fidelity
is the job. Cedar's compensating control (its schema validator, which catches missing
attributes at authoring time) does not exist on the ACAL side, so the hazard is real — but the
answer is to *report* it, and to offer `--fail-closed` for users who want hardening, not to
impose a decision change on everyone by default.

One exception, and it is not a hole: inside a `has` operand `MustBePresent` stays `false` even
under `--fail-closed`, because "is this attribute present?" is exactly what `has` asks.

The general rule this replaces: presence semantics were never stated anywhere, so each reader
improvised. Improvising a fail-open in an access-control converter is how you ship a hole.
(→ find-based-readers-drop-what-they-do-not-ask-for)