---
{
  "date": "2026-12-22",
  "id": "native-literals-keep-their-fixed-type",
  "index": "A native JSON or YAML literal (boolean, integer, float) at a function argument, parameter argument or Iterant of another type is a static data type error, reported under that position's type rule; a string where the type has a native form stays a representation error",
  "kind": "decision",
  "level": "detail"
}
---
## native-literals-keep-their-fixed-type (December 22, 2026)

A native JSON or YAML literal keeps its fixed data type: a boolean is Boolean, an integer
Integer (a Double where the inherited type is Double), any other number Double (JACAL 5.2.2.1
items 1 to 3; YACAL 5.4.4.1 to 5.4.4.3, and 5.4.4.5: no other fixed-datatype subtype is selected
for a DataType). Core 7.15 rule 2(b) and 7.16 give such a literal its fixed type even where a
signature fixes the expected one. So where it disagrees with the type its position takes, the
validators (`acal-rules`) report a static data type error under that position's type rule:

- `function-argument-datatype` for a function argument (members of a `<type>-bag`, nested
  `Apply` arguments, and the arguments a higher-order function applies its function to);
- `parameter-datatype-agreement` for a parameter's argument;
- `boolean-expression-datatype` for a quantified `Iterant`.

These are static type errors to `acal-evaluate`, so `--invalid indeterminate` answers
Indeterminate with processing-error, as for the typed form (Core 8.5, 8.17.2; reading R1).

Kept as `value-representation-matches-datatype`, faults of the representation: a plain string
where the type has a native form (JACAL 5.2.2.1 items 4 and 5; YACAL 5.4.4.4 items 2 and 4), a
YAML octal or hexadecimal scalar under Double, and every value whose type a parent's `DataType`
states (a request attribute's values, a typed attribute assignment), which the brief left as is.

**Why:** the owner's finding: the same fault, a value of the wrong type at a typed argument,
was processing-error in XACML 4.0 and in the typed JSON/YAML form, but syntax-error for a native
literal, because the validators filed it as a representation fault. Nothing in the text makes
the omitted DataType of such a literal invalid syntax.
