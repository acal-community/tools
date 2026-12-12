---
{
  "date": "2026-12-11",
  "id": "bare-values-must-denote-their-datatype",
  "index": "Validators check that a bare value can denote the DataType its parent declares (value-representation-matches-datatype)",
  "kind": "decision",
  "level": "detail"
}
---
## bare-values-must-denote-their-datatype (December 11, 2026)

Both YACAL and JACAL validators run a supplementary check,
`value-representation-matches-datatype`. Under a parent that declares a DataType, a bare
value must be able to denote a value of that type. The check reports only contradictions
that hold under any reading:

- a bare boolean under any type except Boolean;
- a bare number under a standard type that is not Integer or Double;
- a bare string under Boolean, Integer or Double, which have their own native forms.

Its locations are the catalog's own: every `propertyAgreement` rule with a parent DataType
and a child value path, read from the loaded catalog at run time. Two kinds of case are not
judged:

- **References.** The two rules that compare a reference's arguments with the referenced
  definition need a cross-document lookup, and stay with their catalog rules.
- **Absent or undecidable DataTypes.** An absent parent DataType is not judged. A
  short-identifier DataType is resolved first, and one that cannot be decided makes the run
  incomplete.

**Why:** The catalog's agreement rules compare a parent's DataType only with a child's
explicit DataType, so a bare value was never compared at all. A string `"42"` under an integer
attribute passed both validators. It was exactly what the XACML reader produced before it kept
value types (→ readers-keep-every-value-type). Gold-standard validation supplements the
catalog where it falls short (→ validator-supplements-are-shared-model-rules).
