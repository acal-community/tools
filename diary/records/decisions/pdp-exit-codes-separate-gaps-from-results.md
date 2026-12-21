---
{
  "date": "2026-12-20",
  "id": "pdp-exit-codes-separate-gaps-from-results",
  "index": "acal-evaluate exits 0 for any rendered decision, 3 when evaluation reached an unimplemented mandatory feature (a gap), 1 for a refused input, 2 for a tool error; unsupported optional features are not gaps",
  "kind": "decision",
  "level": "detail"
}
---
## pdp-exit-codes-separate-gaps-from-results (December 20, 2026)

`acal-evaluate` exits with:

- **0**: a Response was rendered, any Decision, Indeterminate included;
- **3**: a Response was rendered, but the evaluation reached a mandatory feature (Section 11.2,
  marked M) that is not implemented yet. `evaluator.gaps` names it;
- **1**: an input was refused: not a hub serialization, unreadable, or invalid (unless
  `--invalid indeterminate` asks for the Indeterminate of Section 8.17.2);
- **2**: tool error.

A gap is evaluated as Section 8.17.1 treats an unsupported function (Indeterminate,
processing-error), so the decision is the one an implementation without that function returns.
An optional object type or function (marked O) that is not supported is conformant behaviour
under Section 8.17.1: it is listed in `evaluator.unsupported` and exits 0. Before a policy is
evaluated, its own content is checked for unsupported features, gaps and integer literals outside
the supported interval, each of which makes the policy Indeterminate whether or not evaluation
reaches it (Section 8.17.1, Annex C.2.6).

**Why:** a gap must never be reported as a result the specification defines
(→ validators-check-schema-then-catalog-with-three-exit-codes-2); a harness vetting decisions has
to tell this implementation's missing pieces from the specification's answers. The validators'
contract differs: their exit 2 is "not every constraint was evaluated", which has no counterpart
in a decision.
