---
{
  "date": "2026-12-20",
  "id": "validators-check-schema-then-catalog-with-three-exit-codes-2",
  "index": "Validators check the published structure schema (JSON Schema or XSD 1.1), then the catalog; exit 2 means a constraint was not evaluated, never that the document is at fault",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "validators-check-schema-then-catalog-with-three-exit-codes"
  ]
}
---
## validators-check-schema-then-catalog-with-three-exit-codes-2 (December 20, 2026)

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
- the document passes the schemas but is in a form the reader does not implement yet, so it
  cannot be read into the document model and the catalog could not run;
- the document meets one of the validator's input acceptance limits (ACAL Core Annex C.2.6):
  an integer with more digits than the validator can convert, or nesting deeper than its parser
  can follow.

Each case also emits a warning naming the rule, so the outcome line never claims more
coverage than the run had.

A document the reader refuses because the document itself does not conform is **invalid**
(exit 1), not incomplete: a value outside the lexical space of its data type, or a form XACML
4.0 forbids that the schemas cannot see. The error names the rule; the catalog's other rules
are not run and are counted as not evaluated.

**WHY**: Constraint evaluation is expensive and meaningless on a structurally broken
document, so the catalog may assume a well-formed one. The third exit code exists so that a
gap is never reported as a pass. It used to cover only unresolved cross-document references.
That left two silent holes: an unrecognised rule kind was dropped without a trace, and a rule
that raised was still counted as evaluated. Against the CSD-02 catalog together they produced
"42/42 constraints evaluated" while seven rules had crashed and a new kind had vanished. An
unrecognised kind is exactly how an upstream catalog change first reaches the validators, so
it has to be loud. The XML validator follows the same contract, and it is the first validator
whose structural layer is not JSON Schema. Exit 2 is the validator's own gap, never the
document's fault: a nonconforming document is an error even when the reader is what finds it
(→ validators-report-nonconformance-as-an-error).
