---
{
  "date": "2026-12-16",
  "id": "model-repair-suggestions-only-in-refusal-notices",
  "index": "A model may suggest a repair only in a refusal notice, labelled unverified, if the user configured one; the tool never applies, converts or validates a suggestion, records no acceptance, and conversion stays deterministic (design, not built)",
  "kind": "decision",
  "level": "detail"
}
---
## model-repair-suggestions-only-in-refusal-notices (December 16, 2026)

Conversion is done by explicit rules, never by a model
(→ docs/design/why-a-deterministic-converter.md). A model's one role around a conversion's
outcome is this, a design not yet built:

- When a conversion is refused, the notice states the deterministic reason. If the user has
  configured a model (their own key), the notice may also carry a suggestion, labelled
  unverified, of how the source could be changed.
- The process stops at the refusal. Applying a suggestion is the user's decision, made outside
  the tool; a resubmission is a new document, evaluated from scratch by the same deterministic
  checks.
- The tool never applies, converts or validates a suggestion itself. Text the user copies into
  their source is converted and validated as part of their document, like anything else they
  write. No acceptance is recorded, and nothing links a resubmission to a suggestion or to the
  earlier refusal.
- The model does not assess the change of meaning a suggestion would make; the deterministic note
  for the construct it would replace, in the same notice, is what the user judges it by.
- The deterministic part of the notice stays a function of the document and the options; the
  suggestion is a separate, optional addition.

**Why:** a model's output must not pass through any step the tool vouches for, since a repair
that passes every check is how a silent change of meaning gains a confident author. Stopping at
the refusal, and treating any resubmission as a new submission the user wrote, keeps model output
out of the pipeline without an acceptance record or audit trail; the remaining risk, that a
followed suggestion changes what the policy means, is stated and left with the person who applies
it. One earlier assessment would forbid repair suggestions altogether, and another would allow
them only with each acceptance recorded; external review held that this design does not close
that risk, and the rationale document says so.
