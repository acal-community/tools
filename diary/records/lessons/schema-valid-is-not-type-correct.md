---
{
  "date": "2026-07",
  "id": "schema-valid-is-not-type-correct",
  "kind": "lesson",
  "level": "principle"
}
---
## schema-valid-is-not-type-correct (July 2026)

**Rule:** A document passing every structural rule and every constraint may still be unevaluatable.
When a converter's output validates clean, that is evidence about *shape*, not about whether the
expression tree type-checks. Read the output against what the functions actually accept.

**Why:** Converted policies passed `yacal-validate` 38/38 while passing bag-valued attribute
designators straight into `string-equal`, which takes single values — a type error no PDP can
evaluate. The catalog does not type-check function arguments at all, so nothing flagged it: not the
schema, not the constraints, not the reader's own tests, which asserted on the intermediate dict. It
surfaced only by reading the emitted expressions beside an independent implementation's. The
toolchain now enforces it (`no-bag-in-single-value-function` in both validators, plus a reader-side
sweep), but the general lesson stands for every rule the catalog does not yet cover.