---
{
  "date": "2026-12-06",
  "id": "two-layer-validation-and-three-exit-codes",
  "index": "Validators run schema then catalog; exit 2 means a constraint was not evaluated",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "two-layer-two-exit-code-design"
  ]
}
---
## two-layer-validation-and-three-exit-codes (December 6, 2026)

The validators run in two layers, JSON Schema structural validation first and the
constraint catalog second, the catalog only on a structurally valid document. They exit
with one of three codes:

- **0**: valid, and every constraint was evaluated.
- **1**: invalid, with one or more errors.
- **2**: incomplete, because at least one constraint was not evaluated. A tool error
  (unreadable file, missing schemas) also exits 2.

A constraint counts as not evaluated, and the run as incomplete, when:

- it needs a cross-document reference that `--include` did not supply;
- its catalog rule kind is one the evaluator does not implement;
- evaluating it raised.

Each case also emits a warning naming the rule, so the outcome line never claims more
coverage than the run had.

**WHY**: Constraint evaluation is expensive and meaningless on a structurally broken
document, so the catalog may assume a well-formed one. The third exit code exists so that
a gap is never reported as a pass. It used to cover only unresolved cross-document
references. That left two silent holes: an unrecognised rule kind was dropped without a
trace, and a rule that raised was still counted as evaluated. Against the CSD-02 catalog
together they produced "42/42 constraints evaluated" while seven rules had crashed and a
new kind had vanished. An unrecognised kind is exactly how an upstream catalog change
first reaches the validators, so it has to be loud.
