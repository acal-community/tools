---
{
  "date": "2026-12-22",
  "id": "pdp-exit-codes-separate-gaps-from-results-3",
  "index": "acal-evaluate exits 0 for any rendered decision, 3 when evaluation reached an unimplemented mandatory feature (a gap), 1 for a refused input, 2 for a tool error; a gap in a policy's own content makes it Indeterminate before evaluation, one reached only during evaluation is that expression's Indeterminate; unsupported optional features are not gaps",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "pdp-exit-codes-separate-gaps-from-results-2"
  ]
}
---
## pdp-exit-codes-separate-gaps-from-results-3 (December 22, 2026)

`acal-evaluate` exits with:

- **0**: a Response was rendered, any Decision, Indeterminate included;
- **3**: a Response was rendered, but the evaluation reached a mandatory feature (Section 11.2,
  marked M) that is not implemented yet. `evaluator.gaps` names it;
- **1**: an input was refused: not a hub serialization, unreadable, invalid (unless
  `--invalid indeterminate` asks for the Indeterminate of Section 8.17.2), or nested deeper than
  the evaluator can follow (an input acceptance limit, Annex C.2.6);
- **2**: tool error, including a Python whose Unicode database is not the version acal-pdp
  evaluates with (→ pdp-uses-one-unicode-version).

A gap is evaluated as Section 8.17.1 treats an unsupported function (Indeterminate,
processing-error), so the decision is the one an implementation without that feature returns.
An optional object type or function (marked O) that is not supported is conformant behaviour
under Section 8.17.1: it is listed in `evaluator.unsupported` and exits 0.

Where a gap is found decides what it makes Indeterminate:

- **In a policy's own content.** Before a policy is evaluated, its own content is checked for
  unsupported features, unimplemented functions and integer literals outside the supported
  interval. Each makes the policy Indeterminate whether or not evaluation reaches it
  (Section 8.17.1, Annex C.2.6).
- **Only during evaluation.** A gap that only evaluation can reveal (an unimplemented function in a
  shared variable definition held outside the policy, for one) is the Indeterminate of the
  expression that reached it. Functions that settle without it (`or`, `and`, `n-of`,
  `ternary-if`) may do so, so the Decision may be any; 8.17.1's whole-policy rule covers a policy
  that contains an unsupported function, which such a policy does not.

Either way the evaluation exits 3 and `evaluator.gaps` names the gap. Every mandatory function and
the whole regular expression syntax are implemented, so no gap is known today; the code stays for
a mandatory feature added or found later.

**Why:** a gap must never be reported as a result the specification defines
(→ validators-check-schema-then-catalog-with-three-exit-codes-2); a harness vetting decisions has
to tell this implementation's missing pieces from the specification's answers, which exit 3 and
`evaluator.gaps` do wherever the gap is found. The owner chose to keep a gap reached only during
evaluation at the expression it reaches: where another argument settles the result, that result is
the specification's answer whatever the missing feature would have done. The validators' contract
differs: their exit 2 is "not every constraint was evaluated", which has no counterpart in a
decision.
