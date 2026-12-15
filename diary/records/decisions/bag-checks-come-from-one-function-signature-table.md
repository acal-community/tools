---
{
  "date": "2026-12-15",
  "id": "bag-checks-come-from-one-function-signature-table",
  "index": "Supplementary checks enforce typing and resolve short identifiers strictly; bag versus single value is decided from one function-signature table that the readers' bridging also uses",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "validator-supplements-are-shared-model-rules"
  ]
}
---
## bag-checks-come-from-one-function-signature-table (December 15, 2026)

Supplementary constraint checks in the validators may enforce *typing* rules, not only structural
and uniqueness ones. A rule belonging to the ACAL model behaves identically in every
serialization's validator. It is written once, in the shared `acal-rules` package
(→ one-validator-per-serialization-sharing-model-code).

**The validators resolve short identifiers, strictly.** Every identifier-typed value is evaluated
as ACAL Core 8.3 defines it: an absolute URI, a short identifier name, or text containing `{name}`
references. Each name must belong to a set referenced by the *nearest* containing Policy,
SharedVariableDefinition, Request or Response, followed through the sets' own references. There
is no inheritance, so a nested Policy declares its own references. Sets come from the document
itself, from `--include` documents, and from the predefined sets shipped with the spec. The
predefined sets apply only where a document references them.

- A name in none of the available referenced sets is an error (`short-identifier-resolves`).
- A name that may come from a referenced set this run does not have makes the result incomplete.
  The warning names the predefined file that failed to load, or suggests `--include`.
- A name defined differently in two referenced sets is an error, not a guess.

The identifier-typed properties are listed in `shortids.py`, and a test derives them from the core
and profile schemas so that the list cannot drift. The XPath namespace `Prefix` is deliberately
excluded: pre-CSD-02 schemas typed it as an identifier, and it is not one.

**Bag versus single value comes from a table of function signatures**
(`acal_rules.functions`). It records every function the core spec and the XPath profile define:
whether each argument position takes a single value, a bag or a function, the arity, and whether
the result is a bag. A test compares the table with the spec's identifier files in both
directions, so coverage is complete by construction. `acal_rules.cardinality` works out each
expression's kind from the spec: designators and selectors are bags, `Select` and `Map` are bags,
`Apply` returns what its signature says, and a `VariableReference` takes the kind of its
definition, of its parameter's `IsBag`, or of a quantified variable (a single value). A
`SharedVariableReference` takes the kind of its definition when that is in the document or an
`--include`. Function identifiers resolve through the short identifier sets strictly, and an
unresolved name concludes nothing. Every property the schemas type `BooleanExpressionType`
(`Condition` and `Policy.Target`) must be a single value.

Rules: `no-bag-in-single-value-function`, `bag-argument-is-bag`, `function-arity`,
`function-argument-kind`, `higher-order-function-one-bag`, `parameter-bag-agreement`. Each
reports only a definite contradiction; a custom function, or a kind that depends on something
outside the document, is left alone.

The readers' bridging uses the same table: acal-core's `_bags` decides that an expression is a
bag from it, and the ALFA reader reduces a named call's argument where the signature takes a
single value. The ALFA reader also records each variable's kind, so a reference to a bag-valued
variable is bridged like the designator it holds.

**Why:** The upstream catalog does not type-check function arguments, so a document that passes
every catalog rule can still be unevaluatable; that is why typing checks exist. Short identifiers
used to be left unresolved because nothing needed them. CSD-02 then made comparisons depend on
expanded identifiers, and the owner chose strict conformance: the core set is optional, so it is
never implied. The bag check began as an allow-list of the comparison, arithmetic and logical
families, chosen when short identifiers could not be resolved. Once they could, the list only
hid errors: the string, conversion, date-arithmetic, regexp and match functions, the reverse
case, and bags held in variables all went unchecked. A second copy of the allow-list inside the
ALFA reader had the same holes, so readers and validators now share one table.
