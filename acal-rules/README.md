# acal-rules

The ACAL model rules, written once and shared by every validator in this repo
(`yacal-validator`, `jacal-validator` and `xacml-validator`):

- the engine for the specification's machine-readable constraint catalog;
- short-identifier expansion and resolution;
- the supplementary model checks that cover what the catalog does not: rule-id uniqueness,
  variable scope, bag versus single value, supported XPath versions, and value
  representation.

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
| `function-argument-datatype` | an argument whose stated data type is not the one the function takes |
| `boolean-expression-datatype` | a `Condition`, `Target` or quantified `Iterant` whose data type is not Boolean |
| `value-representation-matches-datatype` | a bare value that cannot be written for the type its context gives it, such as the string `"5"` where `integer-add` takes an integer |
| `parameter-bag-agreement`, `parameter-datatype-agreement` | an argument or parameter default that disagrees with the parameter's `IsBag` or `DataType` |
| `variable-reference-resolves` | a `VariableReference` naming no variable, parameter or quantified variable in scope |
| `variable-reference-acyclic` | a variable definition that refers back to itself |
| `policy-reference-acyclic` | a `PolicyReference` that leads into a cycle of references |

A data type omitted from a value or designator takes the expected type from its context, so
it never disagrees. A custom function, a short identifier that does not resolve, or an
expression whose kind or type depends on something outside the document is left alone.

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
