---
{
  "date": "2026-12-10",
  "id": "validator-supplements-are-shared-model-rules",
  "index": "Supplementary checks may enforce typing and resolve short identifiers strictly; written once, shared by every validator",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "validator-supplements-enforce-typing-and-resolve-short-identifiers"
  ]
}
---
## validator-supplements-are-shared-model-rules (December 10, 2026)

Supplementary constraint checks in the validators may enforce *typing* rules, not only structural
and uniqueness ones. A rule belonging to the ACAL model behaves identically in every
serialization's validator, and belongs in the code they share
(→ one-validator-per-serialization-sharing-model-code). Until that shared package exists, the
rules are duplicated in `yacal-validator` and `jacal-validator`.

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

Bag versus single value is enforced by `no-bag-in-single-value-function`. Its scope is an
**allow-list** of function families verified to take single values, so anything unrecognised is
left alone and false positives stay at zero. It does not yet use the resolver: it reads a short
identifier as the core name, and it does not resolve a `VariableReference` to its definition.

**Why:** The upstream catalog does not type-check function arguments, so a document that passes
every catalog rule can still be unevaluatable; that is why typing checks exist. Short identifiers
used to be left unresolved because nothing needed them. CSD-02 then made comparisons depend on
expanded identifiers, and the owner chose strict conformance: the core set is optional, so it is
never implied. Resolving names is also what turned up converter output, from the Cedar and ALFA
readers, that had never been conforming.
