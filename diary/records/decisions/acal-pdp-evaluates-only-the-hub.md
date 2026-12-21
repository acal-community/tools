---
{
  "date": "2026-12-20",
  "id": "acal-pdp-evaluates-only-the-hub",
  "index": "acal-pdp (acal-evaluate) evaluates one request against one policy or bundle in XACML 4.0, JACAL or YACAL only, validated first, and prints the spec's Response in JACAL form beside its own record",
  "kind": "decision",
  "level": "detail"
}
---
## acal-pdp-evaluates-only-the-hub (December 20, 2026)

`acal-pdp` provides `acal-evaluate REQUEST POLICY [--include FILE]...`, an ACAL policy decision
point built from the published ACAL Core text (CSD-02) alone.

- **Inputs are hub documents only.** Each file is identified by content through the language
  registry. XACML 1.0 to 3.0, ALFA and Cedar are refused: they are converted with `acal-convert`
  first.
- **Inputs are validated first** by the same validator `acal-validate` would run. An included
  document is validated with the policy and the other includes. XACML 4.0 is read in the
  reader's validation mode, which keeps untyped parameter arguments and entity values.
- **A lone Policy** is the bundle holding it, with an entry point referencing it. A Bundle
  without `PolicyReference` is NotApplicable (Section 7.48) unless `--entry` names the policy.
- **Output** is one JSON object:
  - `Response` is the specification's `ResponseType` in JACAL form, so its shape is the
    specification's and `jacal-validator` checks it.
  - `evaluator` is the tool's record: configuration, inputs and their validation, gaps,
    unsupported features, refusal, notes.
- **Nothing is written beside the inputs.** The specification files come from the validators'
  schema store.

**Why:** ACAL is the hub (→ acal-is-a-hub-not-a-xacml-dialect): evaluating a spoke would be
evaluating a conversion nobody asked for. A Response in the specification's own form cannot drift
from it. An outside harness runs the command read-only over documents kept elsewhere.
