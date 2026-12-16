---
{
  "date": "2026-12-16",
  "id": "references-resolve-by-version-match",
  "index": "The validators resolve a policy or shared-variable reference as the spec does (version match, most recent acceptable); where that cannot be decided the check is a skip and the run INCOMPLETE",
  "kind": "decision",
  "level": "detail"
}
---
## references-resolve-by-version-match (December 16, 2026)

The supplementary checks (`acal_rules/expressions.py`) resolve a PolicyReference or
SharedVariableReference to the one definition it selects, as ACAL Core §7.10 and §8.13 say: the
definitions with that id whose Version satisfies the reference's version match (§7.1.2.3.5:
numbers, `*`, and a final `+`, a missing component being 0), and of those the most recent, which
§7.10 says SHOULD be used. That definition drives the reference-cycle check, the argument
checks against its parameters (in its own short-identifier scope), and the kind, data type and
bare-value checks wherever a shared variable is used. Definitions are compared by identity, so
another version of an enclosing policy is a different node.

Where the choice cannot be made here (no definition with that id has an acceptable version, so
it may come from the reference's URL; a malformed version; two definitions of the same version),
the check emits an `acal-skip` issue and the run is INCOMPLETE, never PASS. A reference to an id
nothing here defines is left to the catalog's reference rules, which already make the run
INCOMPLETE.

**Why:** a check that silently stops at an ambiguous reference let a document PASS without the
check having run. Following every version, or none, either invented cycles (P v1 referencing
P v2) or missed them; merging the kinds of every version hid contradictions in the one selected.
