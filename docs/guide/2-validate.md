# 2. Validate an ACAL policy

```bash
acal-validate POLICY
```

`POLICY` can be XACML 4.0 (XML), JACAL 1.0 (JSON) or YACAL 1.0 (YAML). `acal-validate` tells them
apart by **content**, not by file extension: XML, JSON and YAML look nothing alike. It runs the
matching validator, with the same checks, output and exit code as running that validator
directly. It only reads the file; it never changes or converts it.

It works on requests as well as policies.

## Reading the result

The first line is the verdict.

**PASS**: the document conforms to the ACAL specification, and every check ran.

```text
$ acal-validate records-policy.json
PASS  JACAL v1.0 (JSON) — records-policy.json
        Schemas: https://github.com/oasis-tcs/xacml-spec @ v1.0-csd02 (commit 4313f0fa80af)
        Constraints: 45/45 evaluated
```

**FAIL**: the document breaks the specification. Each error gives its location (a JSONPath into
the document) and the rule it breaks:

```text
$ acal-validate broken.yaml
FAIL  YACAL v1.0 (YAML) — broken.yaml  (1 error)
        Schemas: https://github.com/oasis-tcs/xacml-spec @ v1.0-csd02 (commit 4313f0fa80af)

  [ERR 01]  'Version' is a required property
           Location : $.Policy
           Rule     : jsonschema:required
```

**INCOMPLETE**: nothing is wrong so far, but a check could not run, usually because the document
refers to another document the validator was not given. It is never reported as a pass. The
warning says which check, and how to complete it:

```text
$ acal-validate with-reference.yaml
INCOMPLETE  YACAL v1.0 (YAML) — with-reference.yaml  (1 constraint not evaluated — see the warnings)
        Schemas: https://github.com/oasis-tcs/xacml-spec @ v1.0-csd02 (commit 4313f0fa80af)
        Constraints: 44/45 evaluated  ·  1 skipped

  [WRN 01]  Constraint 'policyreference-argument-datatype-agreement': PolicyReference 'urn:example:policy:records' at $.Policy.CombinerInput[0].PolicyReference resolves to an external definition; cross-document DataType agreement not checked. Use --include to provide the definition file.
           Rule     : yacal-skip:policyreference-argument-datatype-agreement
```

Give it the referenced document, in the same serialization, and the run completes:

```text
$ acal-validate with-reference.yaml --include records-policy.yaml
PASS  YACAL v1.0 (YAML) — with-reference.yaml
        ...
```

## Exit codes

| Code | Meaning |
|---|---|
| `0` | PASS: valid, and every check ran |
| `1` | FAIL: one or more errors |
| `2` | INCOMPLETE (a check did not run), or the tool itself could not run |

So `acal-validate policy.yaml && deploy` deploys only a policy that passed in full.

## Options

| Option | Use |
|---|---|
| `--format yacal\|jacal\|xacml` | skip detection and validate as this serialization. Rarely needed: a file that is not well-formed is reported as a FAIL with its parse error (`xml:parse`, `parse:yaml-syntax`), under the serialization it most resembles. |
| `--include FILE` | another document, in the same serialization, that this one refers to (repeatable) |
| `--json` | the result as JSON, for scripts and CI: `valid`, `incomplete`, `error_count`, and each issue with its location and rule |

The per-serialization commands `xacml-validate`, `jacal-validate` and `yacal-validate` take a
document of their own serialization only, and refuse another by its content.

## What is checked

Everything the specification requires of a document, not only its schema:

1. **Structure**: the published schema for the serialization (for XACML 4.0, the XSD 1.1 schemas
   with their assertions).
2. **The constraint catalog** the specification publishes: rules that cross structure, such as
   unique ids and references that resolve.
3. **Model checks** that follow from the specification's text: short identifiers that resolve,
   functions given the right number and kinds of arguments (a bag where a single value is
   required, and the reverse), data types that agree, references with no cycles, values written
   in the form their type requires.

The same document gives the same verdict and findings in all three serializations.
