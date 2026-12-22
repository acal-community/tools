# acal-rules

The ACAL model rules, written once and shared by every validator in this repo
(`yacal-validator`, `jacal-validator` and `xacml-validator`):

- the engine for the specification's machine-readable constraint catalog;
- short-identifier expansion and resolution;
- the supplementary model checks that cover what the catalog does not: rule-id uniqueness,
  variable scope, bag versus single value, supported XPath versions, value representation and
  lexical spaces, identifier forms, reference arguments, short identifier definitions,
  Content bodies, and the presentation rules of each representation (below).

## Expressions: bags, data types and references

`acal_rules.functions` records the signature of every function the specifications define:
for each argument position, whether it takes a single value, a bag or a function, and its data
type; how many arguments the function takes; and what it returns. A test compares the table
with the spec's identifier files in both directions, so a function the spec adds or drops
fails the build.

`acal_rules.expressions` uses the table to work out, without evaluating anything, each
expression's kind (single value or bag) and, where the document states it, its data type. It
follows variable references to their definitions, parameters by `IsBag` and `DataType`,
quantified variables, and shared variables and policies defined in the document or an
`--include`d one. It reports only definite contradictions:

| Rule | Reports |
|---|---|
| `no-bag-in-single-value-function` | a bag where a single value is required: a function argument, a `Condition`, a `Target`, a quantified `Iterant` |
| `bag-argument-is-bag` | a single value where a bag is required: a function argument, a quantified `Domain` |
| `function-arity` | the wrong number of arguments |
| `function-argument-kind` | a `Function` object anywhere but a higher-order function's first argument, or one naming a function it cannot apply |
| `higher-order-function-one-bag` | `any-of`, `all-of` or `map` without exactly one bag after the function |
| `function-argument-datatype` | an argument whose stated data type is not the one the function takes, including a native JSON or YAML literal (boolean, integer, float), which keeps its fixed data type (Core 7.15 rule 2(b), 7.16) |
| `boolean-expression-datatype` | a `Condition`, `Target` or quantified `Iterant` whose data type is not Boolean |
| `value-representation-matches-datatype` | a bare string that cannot be written for the type its context gives it, such as `"5"` where `integer-add` takes an integer. A native literal of another fixed type at a function argument, parameter argument or Iterant is a type error of that position instead (`function-argument-datatype`, `parameter-datatype-agreement`, `boolean-expression-datatype`) |
| `parameter-bag-agreement`, `parameter-datatype-agreement` | an argument or parameter default that disagrees with the parameter's `IsBag` or `DataType` |
| `variable-reference-resolves` | a `VariableReference` naming no variable, parameter or quantified variable in scope |
| `variable-reference-acyclic` | a variable definition that refers back to itself |
| `policy-reference-acyclic` | a `PolicyReference` that leads into a cycle of references |
| `reference-argument-matching` | `PolicyReference` or `SharedVariableReference` arguments that mix positional and named forms, name no parameter, repeat a name, outnumber the parameters, or leave a parameter without default unfilled (ACAL 7.11, 7.26) |
| `function-named-arguments` | named arguments on a function that defines no parameter names, which is every ACAL function (7.16) |
| `quantified-variable-id-distinct` | a quantified `VariableId` that repeats an enclosing variable definition's or quantified expression's (7.27) |

A data type omitted from a value or designator takes the expected type from its context, so
it never disagrees. A custom function, a short identifier that does not resolve, or an
expression whose kind or type depends on something outside the document is left alone.

## Rules from the text the schemas cannot express

| Rule | Reports | Text |
|---|---|---|
| `value-representation-matches-datatype` | also: a string outside its type's lexical space (`" 42"`, `2026-02-30`, an `x500Name` not in RFC 4514's form), where a parent states the `DataType` (a request attribute's values, a typed assignment): a float where YACAL needs an integer scalar and a native number or boolean against another type; an octal or hexadecimal scalar under Double, a structured value under a lexical type, an omitted attribute `DataType` (string) against a native number or boolean | ACAL Annex C.2.1 to C.2.4, C.2.6, 7.15, 7.29; JACAL 5.2.2.1; YACAL 5.4.4 |
| `typed-value-form` | a standard Boolean or String in the `{DataType, Value}` form (also by short identifier), an Integer whose typed `Value` is not a string, a typed `Value` outside the lexical space, a non-finite typed Double in YACAL | JACAL 5.2.2.1; YACAL 5.4.4 |
| `identifier-form` | an `IdentifierType` value that is neither an absolute URI, a short identifier name, nor a bracketed form | ACAL 7.1.2.3.8; JACAL 5.1.2.1 |
| `yacal-quoting` | a URI or version written as a plain YAML scalar | YACAL 5.1.3, 5.3.3 |
| `integer-scalar` | a YAML float where an integer property is required | YACAL 5.4.4.5 |
| `short-identifier-definitions`, `short-identifier-set-reached-once` | a short identifier that references itself, a later or undefined name, or repeats a name a referenced set supplies; a set that includes one name twice; a Policy or SharedVariableDefinition reaching a set more than once | ACAL 7.2, 7.3, 7.4, 7.14 |
| `content-body` | a `Body` in the wrong form for its media type and representation, Base64 that does not decode to UTF-8, an `Encoding` other than base64, an XML document declaring another encoding, a JSON document with duplicate names, a document that is not of its media type | ACAL 7.36 |
| `xpath-version-determined` | an XPath selector or `xpathExpression` value with no version, local or from a Defaults object in scope | XPath Profile 5.3.1, 5.3.5 |
| `selector-properties` | a property a JSONPath selector does not have | JSONPath Profile 5.2; ACAL 7.21–7.23 |
| `entity-attribute-unique` | two Attributes of an entity value with the same AttributeId, DataType and Issuer | ACAL 7.47 |

JSON Schema `pattern`s are evaluated with ECMA-262 semantics (`acal_rules.ecma_regex`), as
JSON Schema and ACAL 7.1.2.2 require: Python's `re` would let `.` match U+2028 and `\d` match
any Unicode digit.

They run over a document in the ACAL document model (the JACAL shape). YACAL and JACAL
documents are already that shape once parsed; XACML 4.0 documents are read into it by
acal-core's XACML 4.0 reader.

```python
from acal_rules.constraints import evaluate, load_catalog

issues, total, evaluated, skipped = evaluate(
    document, load_catalog(catalog_path), prefix="jacal", serialization="JACAL",
)
```

`prefix` and `serialization` name the caller in rule ids (`jacal:…`, `jacal-skip:…`) and spec
references. This package has no command line; it is used through the validators.
