---
{
  "date": "2026-12-10",
  "id": "validators-check-schema-then-catalog-with-three-exit-codes",
  "index": "Validators check the published structure schema (JSON Schema or XSD 1.1), then the catalog; exit 2 means a constraint was not evaluated",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "two-layer-validation-and-three-exit-codes"
  ]
}
---
## validators-check-schema-then-catalog-with-three-exit-codes (December 10, 2026)

The validators run in two layers. The constraint catalog runs only on a document that passed
the first layer.

1. **Structural validation** against the serialization's published schemas:
   - JSON Schema (Draft 2020-12) for YACAL and JACAL;
   - XSD 1.1 for XACML 4.0 (XML), including the schema's identity constraints and
     `xs:assert` rules.
2. **The constraint catalog**, with the supplementary model checks.

They exit with one of three codes:

- **0**: valid, and every constraint was evaluated.
- **1**: invalid, with one or more errors.
- **2**: incomplete, because at least one constraint was not evaluated. A tool error
  (unreadable file, missing schemas) also exits 2.

A constraint counts as not evaluated, and the run as incomplete, when:

- it needs a cross-document reference that `--include` did not supply;
- its catalog rule kind is one the evaluator does not implement;
- evaluating it raised;
- the validator does not run the catalog for its serialization at all. That is the case for
  XACML 4.0 until the shared model layer serves XML, so a schema-valid XML document is
  reported INCOMPLETE, never PASS.

Each case also emits a warning naming the rule, so the outcome line never claims more
coverage than the run had.

**WHY**: Constraint evaluation is expensive and meaningless on a structurally broken
document, so the catalog may assume a well-formed one. The third exit code exists so that a
gap is never reported as a pass. It used to cover only unresolved cross-document references.
That left two silent holes: an unrecognised rule kind was dropped without a trace, and a rule
that raised was still counted as evaluated. Against the CSD-02 catalog together they produced
"42/42 constraints evaluated" while seven rules had crashed and a new kind had vanished. An
unrecognised kind is exactly how an upstream catalog change first reaches the validators, so
it has to be loud. The XML validator follows the same contract, and it is the first validator
whose structural layer is not JSON Schema.
