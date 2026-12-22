---
{
  "date": "2026-12-22",
  "id": "expression-checks-come-from-one-function-signature-table-2",
  "index": "Supplementary checks resolve short identifiers strictly and check every expression's kind, data type and references from one function-signature table, which the readers also use",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "expression-checks-come-from-one-function-signature-table"
  ]
}
---
## expression-checks-come-from-one-function-signature-table-2 (December 22, 2026)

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

**Expressions are checked from a table of function signatures** (`acal_rules.functions`). For
every function the core spec and the XPath profile define, it records each argument position's
kind (single value, bag or function) and data type, the arity, and the result's kind and type;
the higher-order functions and `is-empty` leave value types open, as the spec does. A test
compares the table with the spec's identifier files in both directions, and another requires a
type for every position the spec types.

`acal_rules.expressions` works out each expression's kind and, where the document states it, its
data type: designators and selectors are bags; `Select` and `Map` are bags; `Apply` returns what
its signature says; a `VariableReference` takes the kind and type of its definition, of its
parameter (`IsBag`; `DataType`, default string), or of a quantified variable (one value of the
Domain's type); a `SharedVariableReference` takes its definition's, when that is in the document
or an `--include`. An omitted `DataType` takes the expected type from its context (§7.15), so it
never disagrees. Function identifiers resolve strictly through the short identifier sets, and an
unresolved name concludes nothing. Every property the schemas type `BooleanExpressionType`
(`Condition`, `Policy.Target`) must be a single Boolean.

Rules: `no-bag-in-single-value-function`, `bag-argument-is-bag`, `function-arity`,
`function-argument-kind`, `higher-order-function-one-bag`, `function-argument-datatype`,
`boolean-expression-datatype`, `parameter-bag-agreement`, `parameter-datatype-agreement`,
`variable-reference-resolves`, `variable-reference-acyclic` and `policy-reference-acyclic` (any
reference that leads into a cycle, wherever the cycle lies). `value-representation-matches-
datatype` also covers a bare string in a function argument, a quantified Iterant and a parameter's
argument whose type, from the table, has a native form; a native literal of another fixed type
there is a type error of that position (`function-argument-datatype`,
`boolean-expression-datatype` or `parameter-datatype-agreement`;
→ native-literals-keep-their-fixed-type). Each reports only a definite
contradiction.

The readers use the same table. acal-core's `_bags` decides from it that an expression is a bag;
the ALFA reader reduces a named call's argument where the signature takes a single value; the
XACML 4.0 reader reads an untyped `<Value>` in a function argument as the type that argument takes.

**Why:** The upstream catalog does not type-check function arguments, so a document that passes
every catalog rule can still be unevaluatable. Short identifiers used to be left unresolved
because nothing needed them; CSD-02 made comparisons depend on expanded identifiers, and strict
conformance means the core set is never implied. The XACML 3.0 conformance tests, run through the
converter, showed what checking only bags left open: a Condition that was an integer, a string
passed to `integer-add`, circular and undefined references, all passing every validator. They
also showed why types must come from the table rather than from the value's form alone: XACML 4.0
writes every value as text, so an untyped `<Value>5</Value>` under `integer-add` is the integer 5,
and reading it as a string made valid XACML 4.0 fail and its JACAL conversion invalid.
