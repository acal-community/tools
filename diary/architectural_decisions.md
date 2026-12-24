# Architectural Decisions

Generated from `diary/records/`; edit the records.

# Principles in force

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

## xacml-4-writer-is-table-driven-and-lossless-2 (December 21, 2026)

`acal-core` writes XACML 4.0 (`acal-convert --to xacml`, always 4.0) from the document model.
One table lists every element: its attributes, and its children in the schema's sequence
order, each with how it is written.

**How the document model maps to XML:**
- Scalar properties become attributes.
- Text properties (`Description`, `StatusMessage`, `ShortIdSetReference`,
  `RequestEntityReference`) become elements.
- `Condition` and `Target` wrap their expression.
- The JSON-only wrappers (`CombinerInput`, `Argument`, `Expression`, `Domain`, `Iterant`,
  `PolicyDefaults`, `RequestDefaults`) disappear, and their contents become direct children.

**Values carry their types:**
- The typed form writes both its DataType and its value.
- A bare value under a parent that declares the type is written as text alone.
- A bare value in an expression gets the type its form denotes: a boolean, an integer or a
  non-integral number gets the Boolean, Integer or Double DataType, and a string is a String.
  The exception is an integer whose inherited data type is Double (a function argument that
  takes a Double, a Double parameter's default, or an argument for a Double parameter of a
  definition in the same document): it gets the Double DataType, as JACAL 5.2.2.1 item 3 makes it
  a Double. An argument for a Double parameter of a definition in another document cannot be
  typed this way (→ xacml-writer-types-an-integer-that-inherits-double-as-double).

**Namespaces.** An XPath selector's `Namespaces` become `xmlns:` declarations on the selector.
The writer's own profile prefixes reuse a prefix the document already binds to that namespace,
and otherwise avoid every prefix it binds. That keeps the output a fixed point under
read-then-write.

**Two forms beyond the core schema.**
- *The XPath profile's `xpathExpression` value* (`XPathCategory`, `XPath`, an optional
  `XPathVersion`, and `Namespaces`) is written as attributes of `<Value>`, with xmlns
  declarations and no DataType.
- *The unadopted `Metadata` proposal* takes the XML form in its own fragment: after
  `Description` in a Policy, first in a Bundle, with Attribute children only. Output that
  carries it is valid only with that proposal applied.

**Refusals and requirements.** An unknown property, any other structured value, `Content` in
`Metadata`, or anything else XACML 4.0 cannot hold raises `XACMLWriterError`. So does a bare
value that cannot denote its parent's DataType (the string `"42"` under Integer). That defect
of the JSON/YAML form has no XML form, since in XML every value is text, and writing it would
silently turn an invalid value into a valid one. So does an
object missing an attribute or child the schema requires. Nothing is dropped, and nothing
incomplete is written.

**Tested against two oracles:**
- *The published schemas.* Every valid YACAL and JACAL fixture in the repo writes as
  schema-valid XACML 4.0, and the XACML 4.0 fixtures and spec examples reach a fixed point.
- *The reader.* All 39 valid YACAL and JACAL fixtures, written as XML, read back to the same
  document (→ xacml4-reader-is-the-writer-inverse).
- *The schema itself.* A test compares the table with the XSDs: attributes, child order,
  repetition, and required attributes and children.

**Why:** Hub serialization is lossless by definition (→ acal-is-a-hub-not-a-xacml-dialect).
The table keeps the writer small and checkable against the schema. Compared with encoding
through `xmlschema`, it keeps acal-core free of the validator's vendored libraries, and the
schema stays the test oracle rather than the engine.

## readers-keep-every-value-type-2 (December 20, 2026)

The XACML reader (2.0, 3.0 and 4.0) writes every value into the document model, the JACAL
shape, without losing its type or text.

| ACAL DataType | Representation |
|---|---|
| String | A JSON string, exactly as written. Whitespace is part of a string. |
| Boolean | A JSON boolean. XML's `1` and `0` are accepted. |
| Integer | A JSON integer, or the typed string form beyond ±(2⁵³−1), where JSON processors stop agreeing on exact values. |
| Double | Always the typed form `{"DataType", "Value": "<lexical>"}`. |
| Any other type | The typed form. |

- **Whitespace.** XACML 1.0 to 3.0 values are trimmed for the types whose XML Schema form
  collapses whitespace, as those versions defined. XACML 4.0 element content is the lexical form
  itself and is never trimmed: ACAL takes value space, lexical space and lexical mapping from XML
  Schema "only" (ACAL Core Annex C.2.6), and element content "MUST conform to the lexical ...
  representation" (XACML 4.0 5.2.3). So `" 42"` is not an XACML 4.0 integer, and an anyURI keeps
  its text. XACML 4.0 attributes typed IdentifierType, xs:anyURI or xs:Name are collapsed as XML
  Schema collapses them: "its value is that collapsed form" (XACML 4.0 5.1.2).
- **Why Double is always typed.** A JSON number with a zero fraction reads as an integer, and
  INF and NaN have no JSON number.
- **Where the parent declares the DataType** (a RequestAttribute's values), the bare form is
  used, typed to match.
- **Only the standard full URIs count as built-in types.** A short-identifier DataType keeps
  the typed form, which is always lossless.
- **Text outside a type's lexical space** (`yes` as a boolean, `1_000` as an integer, `" 42"`
  in XACML 4.0) raises `XACMLInvalidValueError` instead of being guessed at.

**Why:** Conversion between hub serializations must be lossless (→ acal-is-a-hub-not-a-xacml-dialect).
The reader had dropped every value's DataType. A date became a plain string, a double `1.0`
became a number that reads back as an integer, a boolean written `1` stayed a string, string
whitespace was trimmed, and request attribute values were all strings whatever their declared
type. No test had a typed value, so none of it showed. An XACML 4.0 writer cannot be lossless
on top of a reader that is not. The XACML 4.0 trimming was a carry-over from the XACML 3.0 reader;
the CSD-02 text gives the hub no whitespace facet.

## validators-check-schema-then-catalog-with-three-exit-codes-2 (December 20, 2026)

The validators run in two layers. The constraint catalog runs only on a document that passed
the first layer.

1. **Structural validation** against the serialization's published schemas:
   - JSON Schema (Draft 2020-12) for YACAL and JACAL;
   - XSD 1.1 for XACML 4.0 (XML), including the schema's identity constraints and
     `xs:assert` rules.
2. **The constraint catalog**, with the supplementary model checks.

They exit with one of three codes:

- **0**: valid, and every constraint was evaluated.
- **1**: invalid, with one or more errors.
- **2**: incomplete, because at least one constraint was not evaluated. A tool error
  (unreadable file, missing schemas) also exits 2.

A constraint counts as not evaluated, and the run as incomplete, when:

- it needs a cross-document reference that `--include` did not supply;
- its catalog rule kind is one the evaluator does not implement;
- evaluating it raised;
- the document passes the schemas but is in a form the reader does not implement yet, so it
  cannot be read into the document model and the catalog could not run;
- the document meets one of the validator's input acceptance limits (ACAL Core Annex C.2.6):
  an integer with more digits than the validator can convert, or nesting deeper than its parser
  can follow.

Each case also emits a warning naming the rule, so the outcome line never claims more
coverage than the run had.

A document the reader refuses because the document itself does not conform is **invalid**
(exit 1), not incomplete: a value outside the lexical space of its data type, or a form XACML
4.0 forbids that the schemas cannot see. The error names the rule; the catalog's other rules
are not run and are counted as not evaluated.

**WHY**: Constraint evaluation is expensive and meaningless on a structurally broken
document, so the catalog may assume a well-formed one. The third exit code exists so that a
gap is never reported as a pass. It used to cover only unresolved cross-document references.
That left two silent holes: an unrecognised rule kind was dropped without a trace, and a rule
that raised was still counted as evaluated. Against the CSD-02 catalog together they produced
"42/42 constraints evaluated" while seven rules had crashed and a new kind had vanished. An
unrecognised kind is exactly how an upstream catalog change first reaches the validators, so
it has to be loud. The XML validator follows the same contract, and it is the first validator
whose structural layer is not JSON Schema. Exit 2 is the validator's own gap, never the
document's fault: a nonconforming document is an error even when the reader is what finds it
(→ validators-report-nonconformance-as-an-error).

## xacml-validator-validates-xsd11-with-xmlschema-2 (December 20, 2026)

`xacml-validator` validates XACML 4.0 (XML) documents with `xmlschema` and its XPath engine
`elementpath`. Both are MIT-licensed and pure Python. The core, XPath and JSONPath profile
XSDs are loaded as published.

**Both libraries are vendored** under `xacml_validator._vendor`. They are not dependencies,
and they are kept under that private name, so they never mix with copies installed from PyPI.

- **What the copies are.** Upstream releases (xmlschema 4.3.2, elementpath 5.1.4), whole,
  with their licences. `_vendor/NOTICE.md` records the releases and every change.
- **The fix.** One change to `elementpath`. The XPath kind test `element(*, T)` cast the
  element's typed value to `T`; XPath 2.0 requires the element's type annotation to derive
  from `T`. With a complex `T`, the published core schema failed to load. With that failure
  suppressed, the assertions that keep `PolicyDefaults` and `RequestDefaults` elements
  unique would pass every document.
- **How the tree is built.** The fix is a patch in `xacml-validator/vendor/patches/`.
  `vendor/sync.py` rebuilds the vendored tree from upstream checkouts: it copies, applies
  the patches, rewrites the imports, and nothing else. Taking a later upstream release is a
  re-run and a reviewed diff.
- **Upstream.** The fix is offered upstream once it is fully tested and the bug is shown to
  reproduce on the published release.

The core and both profile schemas, and the constraint catalog, are all required: a missing
one is a tool error. Loading is refused unless the assertions built match, by owning type and
test, every `xs:assert` the schemas declare. A document that passes the schemas is then read
into the ACAL document model by acal-core's XACML 4.0 reader and checked by the shared model
rules, `acal-rules`, as the YAML and JSON validators are (GitHub issue #29); `--include`
supplies definitions held in other files, and the reader runs in its validation mode
(→ xacml-reader-has-a-validation-mode). A document the schemas accept but the reader refuses as
nonconforming (a value outside its data type's lexical space, or a form XACML 4.0 forbids that the
schemas cannot see) is an error. A document in a form the reader does not implement yet has its
catalog reported as not evaluated (INCOMPLETE), never passed.

**Why:** Saxon HE cannot validate against a schema at all, and Saxon PE/EE are commercial.
Tested against the CSD-02 schemas, `xmlschema` handles XSD 1.1, apart from one specific,
fixable `elementpath` bug. A runtime patch of the installed library was built first and
rejected by the owner before it was committed. It needed a probe, a version gate and a source
fingerprint to stay safe, and it stayed brittle against any upstream change. A fork removes
all of that, and ACAL needs only the XSD 1.1 features its published schemas use. The cost is
owning the code: upstream fixes, including security fixes for parsing untrusted XML, reach
us only when we re-sync.

## readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions-2 (December 16, 2026)

An attribute designator or selector yields a *bag*; most functions take *single* values. A reader
of a foreign language (ALFA, Cedar, XACML 2.0 and 3.0) that emits such a function over a bag
bridges the two explicitly, through one shared module (`acal_core/readers/_bags.py`):

| Case | Encoding |
|---|---|
| Neither operand a bag | the function, directly |
| Equality, exactly one bag | `<type>-is-in(single, bag)` |
| Two bags, or a non-equality Boolean function against a bag | `any-of-any(function, a, b)`, argument order kept |
| A bag passed to a function that is not lifted | `<type>-one-and-only(bag)` |

Lifting is for infix sugar whose bag behaviour is existential: ALFA's and Cedar's `==` and
orderings, Cedar's `like`, and an XACML 2.0/3.0 `<Match>`. Reduction is for everything that names
a function taking single values (ALFA named calls, Cedar method calls, arithmetic, the logical
operators on a bare Boolean attribute). Whether an expression is a bag, and whether a position
takes a single value, come from the validators' function-signature table.

**XACML 3.0 XPath functions handed a bag are lifted only on request.** XACML 3.0 policies
commonly hand an xpathExpression designator straight to `xpath-node-match`, `xpath-node-equal`
or `xpath-node-count`, which take single values, and ACAL has no `xpathExpression-one-and-only`.
The source is a type error, so any lift decides where the source could not: it is a results-tier
change (→ xacml-semantic-changes-are-tiered), refused by default. With
`--accept-semantic-changes` the comparisons become `any-of-any(function, a, b)`, as the ACAL
XPath profile's own examples write them, keeping `xpath-node-match`'s swapped argument order;
`xpath-node-count` becomes `integer-one-and-only(map(xpath-node-count, bag))`. By bag size: an
empty bag makes a comparison false and a count Indeterminate; a singleton gives the function's
own result; several values make a comparison true if any holds, and a count Indeterminate. In a
mixed call the literal is a single value, which `any-of-any` treats as a one-value bag, so the
existential ranges over the bag argument only. A test evaluates the converter's actual output
over bags of each size. Any other XACML 2.0/3.0 Condition is converted as the source wrote it.

The XACML 4.0 reader never bridges. XACML 4.0 is the hub, read faithfully; a bag passed to a
single-value function there is the document's own error, which the validators report. A sweep
test checks that no reader's output for any fixture passes a bag to a single-value function.

**Why:** Passing a bag straight into `string-equal` is a type error no PDP can evaluate, yet it is
structurally well-formed. The bridge is mandatory, so it is the reader's job. Infix operators are
lifted because their bag behaviour is existential; a written-out function names a signature that
takes single values, so it is reduced. Converting the XPath call as written left those XACML 3.0
policies with output that fails validation; lifting with `any-of-any` is what the profile itself
shows, but it gives meaning to a source type error, so it needs the submitter's consent. One module keeps every reader's bridging identical.

## constraint-coverage-is-always-reported (December 12, 2026)

`evaluate()` returns `(issues, total, evaluated, skipped)`, and `ValidationResult` carries the
three counters. Both human and JSON output always include a constraint coverage line when
constraints ran. A validator validates one document per invocation; validating many is left
to the caller (a shell loop, `xargs`).

**Why:** Some constraints cannot always be evaluated from the document alone. The two
argument data-type agreement rules, for example, compare a reference's arguments with the
referenced definition's parameters. They resolve a definition held in the same document, but a
reference to one in another file cannot be checked unless `--include` supplies it. Without an
explicit coverage line, users get no signal that their document received only partial
semantic validation, which is unacceptable for tools meant to be the gold standard. Keeping
each invocation to one document means each produces a complete, accurate verdict. The tool's
job is to report truthfully; orchestration is the caller's
(→ validators-check-schema-then-catalog-with-three-exit-codes).

## xacml4-reader-is-the-writer-inverse (December 12, 2026)

XACML 4.0 is read by a table-driven reader (`readers/xacml4.py`) that inverts the XACML 4.0
writer, using the same element table, including which children repeat and which attributes
and children are required. An element's children are matched to the table's slots in schema
order. An element, attribute or child out of place, or a required one missing, raises
`XACML4ConformanceError`. Identifiers are never rewritten, and values keep their types.

- **Explicit DataTypes are kept.** A `<Value>` with its own DataType attribute is read in the
  typed form (Boolean and String excepted, which the model never writes typed), because the
  model rules compare that DataType with the parent's, a parameter's, or what an iterant must
  be. Dropping it once let a mismatch pass in XML that failed in JSON.
- **Content.** A JSON body is read as its parsed value. An XML body is read as canonical XML
  text, its original prefixes kept.
- **Two forms beyond the core schema.** The XPath profile's `xpathExpression` value is read
  from the attributes of `<Value>`, its namespace bindings carried as `Namespaces`. The
  unadopted `Metadata` proposal's XML form is read in its slot, with Attribute children only. The XACML 2.0 and 3.0 paths of the existing reader are unchanged: they
are spokes, and they map foreign constructs, which the hub reader never has to do.

This reader is also the exact XML-to-document mapping that the shared model layer needs to run
the constraint catalog over XACML 4.0 (→ one-validator-per-serialization-sharing-model-code).

**Why:** Owner decision. Writing every valid YACAL and JACAL fixture as XML and reading it back
showed the hub reader to be incomplete. It refused standard XACML 4.0 elements, and it silently
dropped `MultiRequests`, `IncludeInResult`, `StatusDetail`, `PolicyIssuer` and the function
named by `<Function Id>`. The new reader then refused the specification's own XPath examples,
which exposed one more silent loss: the old reader had turned every `xpathExpression` value
into an empty string. Patching it would keep the three versions interleaved in one code
path. A single table for both directions makes the round trip complete by construction.

## acal-validate-is-the-one-validate-only-command (December 11, 2026)

`acal-validate` is the single command an adopter uses to test a policy in any ACAL
serialization: YACAL, JACAL or XACML 4.0. It only validates. It never converts or changes the
policy.

- **Detection is by content** (→ content-sniff-first-detection). acal-core's sniffing decides,
  except that a `.yaml`/`.yml` file opening with `{` is YACAL. `--format` skips detection.
  Cedar or ALFA content, and an empty file, are refused (exit 2) with a pointer to
  `acal-convert`.
- **The matching validator runs exactly as it would on its own.** Each validator exposes
  `run()`: its command body, without the check that refuses another serialization's document.
  `acal-validate` calls it, so the checks, stdout and exit code are identical. A test
  compares them byte for byte across the three serializations.
- **Options that do not apply are refused, not ignored.** `--include` and `--proposal`
  apply to YACAL and JACAL only.
- **One configuration file.** `acal-validator.toml` (or `~/.config/acal-validator/config.toml`)
  sets the schema source and reference for every serialization, defaulting to the pinned
  release (→ validators-default-to-the-pinned-spec-release). `run()` takes them as arguments,
  so the validators' own configuration files are not read by `acal-validate`.

The individual validators also judge a document by its content. Each refuses a document
holding another serialization, naming the command that validates it, whatever its extension
is. The sniffing is a small module kept identical in each validator until the shared model
package exists.

**Why:** Adopters need to test their policies without converting them, and three commands,
each installed and configured separately, was a barrier (owner). The validators' extension
checks contradicted the recorded content-first rule: `xacml-validate policy.json` refused a
file that held XACML 4.0. Configuring a local spec checkout took three files (owner: one
file).

## one-validator-per-serialization-sharing-model-code (December 10, 2026)

Each ACAL serialization has its own validator:

| Validator | Serialization |
|---|---|
| `yacal-validator` | YAML |
| `jacal-validator` | JSON |
| `xacml-validator` | XACML 4.0 (XML) |

Each validator keeps its own package, CLI, config file (`{tool}.toml`), cache directory
(`~/.cache/{tool}/`), parsing and schema layer, because the serializations need different
stacks: JSON Schema for YAML and JSON, XSD 1.1 for XML.

**Sharing code inside this repo is encouraged.** The rule against sharing applies between this
repo and the specification repo, not between components of this repo. The layer that does not
depend on the serialization belongs in a shared package that every validator uses:

- the constraint-catalog engine;
- short-identifier resolution;
- the supplementary model checks.

That layer is written once over the parsed document, in the way `acal-core` already holds the
readers and writers. It lives in `acal-rules`. Each validator binds it to its own rule-id
prefix (`yacal:`, `jacal:`) and serialization name, and `xacml-validator` uses the same
package, not a third copy (GitHub issue #29).

**Alternatives weighed.**

| Alternative | Why not |
|---|---|
| A third copy of the model layer in `xacml-validator` | Every catalog change lands in three places, and the copies can drift. |
| `xacml-validator` imports `jacal-validator`'s engine | It ties one validator to another's internals instead of to a package meant to be shared. |
| XML-native checks over the element tree | They re-implement the same 37 rules and the supplementary checks over a different shape: the same duplication as a third copy, with no reuse of what the other validators already test. |
| Extract later, after the XML layer exists | The XML validator needs this layer next, so deferring means writing a third copy first and then extracting from three. |
| Put the layer in `acal-core` instead of a new package | Open. `acal-core` is the converters' library, and its readers are deliberately lenient. Whether validators should depend on it, and pull in its dependencies, is part of the mapping question below. |

**Open design questions.** The direction is decided. These questions stay open until the
first XML document runs through the shared layer:

- **The mapping.** What exactly an XML document becomes before the shared layer sees it. That
  includes attribute values the schema supplies by default, such as a `DataType` that defaults
  to string, and substitution-group profile elements.
- **acal-core's reader.** Whether acal-core's XACML reader can be the mapper. Evidence so
  far says no: as a converter it accepts shapes that XACML 4.0 no longer allows. Two of its own XACML 4.0 test files, with `<Target>` on a Rule and with
  `<Obligations>`, read without error but fail the published schemas. No mapper comparison
  has been made yet.
- **Duplicate findings.** How to avoid one problem being reported twice, once by the XSD and
  once by the catalog.
- **Acceptance test.** The same policy written in YAML, JSON and XML must give identical
  catalog and supplementary-check findings.

**Why:** The owner set the boundary: the separation that matters is between this repo and the
specification repo. Inside the repo, duplication has a real cost. Every CSD-02 catalog change
had to be made twice, and a third copy for XML would have made it three times.

## validators-default-to-the-pinned-spec-release (December 10, 2026)

Schema files are not vendored into the validators. Each validator resolves them at run time
from a configurable source: a GitHub repository URL with a reference, or a local spec
checkout. A local checkout is read in place and never copied. Files downloaded from a URL are
cached in `~/.cache/{tool}/schemas/`, keyed by source and reference, and `--refresh-schemas`
fetches them again.

By default, a validator fetches the schemas from the published specification draft it is
tested against: the tag CI pins, currently `v1.0-csd02`. It fetches by the commit the tag
resolved to when the release was made, because a tag can be re-pointed and a commit cannot;
naming the tag in configuration means that commit. Any other reference, such as a
branch like `main`, is opt-in configuration. A result that uses one carries the warning
`schemas:unpinned-reference`. Every result names the schema source it used, as a URL with
its reference or as a local path. A local spec checkout is read in place.

All three validators (`yacal-validator`, `jacal-validator`, `xacml-validator`) follow it.

**Why:** The specifications still move, so vendoring the schemas would need a tool release for
every spec update, and a local checkout lets contributors work offline. A downloaded schema is
cached under its source and reference. Under a commit that
cache cannot go stale. Under a branch it can, and a refresh can silently change the rules being
applied, so results would not be reproducible against a known release. Both outside reviewers
raised this, and the owner approved the change.

## xacml-4-writer-is-serialization-not-export (December 10, 2026)

An XACML 4.0 writer is a hub serialization. It sits beside the YACAL and JACAL writers, is not
part of the hard `acal-export` problem, and nothing blocks it. Generating XACML 4.0 XML uses
`ElementTree`, as reading it does. Its output can be validated in pure Python with
`xacml-validator`.

Priority (owner): after `acal-validate`, before the XML catalog layer.

**WHY**: The writer was long believed blocked because XSD 1.1 seemed to need commercially
licensed Saxon EE. That was wrong twice over. Writing XML never needed a schema processor.
And XSD 1.1 validation does not need Saxon either: `xmlschema` does it, with one fix to
`elementpath` (→ xacml-validator-validates-xsd11-with-xmlschema).

The payoffs:

- `XACML 4.0 → YACAL → XACML 4.0` round-trip tests, the strongest correctness check
  available to this codebase.
- GitHub issue #1 (XACML 3.0 → XACML 4.0) closes, since it is only import-a-spoke then
  serialize-the-hub.
- An XACML 3.0 user can vet a policy *as XACML 4.0 XML*, which is the use case
  `xacml-validator` exists for.

## xacml-reading-and-validation-are-pure-python (December 10, 2026)

XACML is read in pure Python with `xml.etree.ElementTree` (stdlib), and XACML 4.0 is validated
in pure Python with vendored copies of `xmlschema` and `elementpath`. The toolchain has no XSLT,
no Java runtime and no Saxon dependency.

**Why:** The original issue author suggested XSLT because XACML is XML, and an early belief
that XSD 1.1 validation needed commercially licensed Saxon EE made Java seem necessary. A
reader only parses elements and attributes, which the stdlib does for any well-formed XML. XSD
1.1 validation turned out not to need Saxon either
(→ xacml-validator-validates-xsd11-with-xmlschema). Pure Python keeps every tool in one
ecosystem and pipeline: `--validate` runs a validator straight after conversion.

## validators-report-nonconformance-as-an-error (December 9, 2026)

The validators report anything that does not conform to the full specification as an
error, not as an advisory warning. A document that a schema accepts but that is not a
complete ACAL document is therefore an error. For example, `xacml-validator` rejects a
document element other than Policy, Bundle, Request, Response, ShortIdSet or
SharedVariableDefinition (`xml:fragment-root`), even though the XSD accepts any of its
global elements as the root.

Specification examples are a special case. An example that shows one operational point in
isolation, such as a bare Rule, is a fragment by design and not a document to validate. An
example written to represent a full policy is held to the full specification like any other
document.

## source-language-symbols-ride-document-metadata-in-the-tool-namespace (December 7, 2026) (→ ADR-0007)

An ALFA attribute declaration binds four facts — short name, `id`, `category`, `type` — and
`ShortIdType` is `Name` → `Value`, so two of them have nowhere to go. They ride the
document-level `Metadata` instead, as the source language's whole symbol table serialized to
one JSON attribute under `https://github.com/acal-community/tools/id/provenance/source-symbols`.
`ShortIdType` is left alone.

**WHY**: the obvious fix — `Metadata` on `ShortIdType` — was the wrong ask twice over.
Mechanically, `ShortIdType` is attribute-only in the XSD, so a child element converts it from
an empty complexType into one with a content model, in the type with the most instances per
document. Structurally, it would put the same fact in two places, since the transformer must
stamp `category` and datatype onto every referencing `AttributeDesignator` regardless.

The alternative on the table — model each declaration as a `SharedVariableDefinition` wrapping
an `AttributeDesignator` — needs no schema change at all, and was still rejected: a
`SharedVariableDefinition` is normative and evaluable. It fabricates policy content to store
facts that are not policy, so the document gains variables its author never wrote and no reader
can afterwards tell a synthesised one from an intended one. Same category error as
`PolicyIssuer`, one level down.

The payoff is that the *ask* shrinks. With ALFA solved inside the container, the required
attachment points drop from five (`Bundle`, `Policy`, `ShortIdSet`, `ShortId`,
`SharedVariableDefinition`) to two — one new type, one sentence of normative text.
`ShortIdSetType` and `SharedVariableDefinitionType` remain reasonable and are documented as
not-required rather than dropped.

Two notes on honesty here: the payload uses the **tool** namespace, not
`urn:oasis:names:tc:acal:1.0:`, because an identifier in the OASIS namespace claims TC
assignment and this payload's shape is defined only by this repository. And this **preserves**
what a writer back to ALFA would need — it does not restore ALFA. There is no ALFA writer
(`languages.py`: `can_write=False`), so calling it round-tripping would overclaim.

The tool namespace is `https://github.com/acal-community/tools/id/`. It was first written as
`urn:com.github.acal-community.tools:1.0:…`, which is a valid URI but not a valid URN: RFC 8141
allows only letters, digits and hyphens in a namespace identifier (→
spoke-identifiers-stay-if-valid-and-are-qualified-otherwise). The project owns no domain; the
GitHub URL is under the organization's control and needs no registration.

## validators-use-the-published-schemas-as-published (December 6, 2026)

The validators load the specification's structure schemas exactly as published. There are no
load-time repairs. The only change a schema may undergo is a proposal applied by name
(`--proposal`), which is reported on the outcome line (→ unadopted-spec-changes-are-applied-by-name-never-by-leniency).

A defect found in a published schema is raised upstream and worked around, if at all, by a
named, visible mechanism. It is never fixed by a silent patch.

**WHY**: `yacal-validator` used to rewrite the core schema at load time. It replaced the
attribute-selector trees, `IdReferenceType`, `ExactMatchIdReferenceType` and the Defaults
shapes with its own definitions, and it repaired YAML authoring bugs. Each change was
reasonable against the draft it was written for. Against CSD-02 the replaced definitions
silently *became the spec*. YACAL documents were validated against a selector shape (an
`AttributeSelector` wrapper around the profile key) that CSD-02 does not have. A fixture
rewrite then followed the patched schema instead of the published one and passed, which is
exactly how a patch hides drift. Removing every patch left all fixtures passing against the
published CSD-02 schemas once the fixtures used the published shapes. The JSON validator had
already dropped its equivalent patch.

## acal-explain-reads-every-source-language (July 2026)

`acal-explain` accepts every format `acal-core` can read, converts non-native input in
memory, and never writes a policy document. Supersedes (→ acal-explain-acal-only-input).

**WHY**: The user asked for explain to "not export a file, simply explain." The old design
forced anyone with an ALFA policy to run `acal-convert` first and materialize a `.yaml` they
did not want, purely to satisfy a restriction at the CLI layer — `acal_core.readers.load()`
had supported ALFA the whole time. Explaining a policy and producing an ACAL artifact are
different jobs; `acal-convert` is the tool for the second one. Making explain refuse a file
it was perfectly capable of reading served no user.

The two jobs stay separate in the code: explain writes only its explanation, and the
conversion exists solely in memory for the duration of the call.

## acal-is-a-hub-not-a-xacml-dialect (July 2026) (→ ADR-0001)

**The hub is ACAL itself, in every serialization it has or will have** — today XACML 4.0
(XML), YACAL (YAML), JACAL (JSON); tomorrow any further ACAL version or encoding, which joins
the hub by definition rather than by review.

**Everything else is a spoke, permanently.** XACML 2.0, XACML 3.0, ALFA, Cedar, AWS IAM,
Rego. Lineage confers nothing: XACML 1–3 are spokes, not "earlier hub." ACAL is a new,
independent endpoint that happens to have an XML serialization — it is not a dialect of XACML,
and the XML serialization being *called* XACML 4.0 is an accident of naming that has already
misled this codebase once.

Capability matrices hang off **dialects**, not languages; native dialects have no matrix at
all.

**WHY**: The registry originally had one `xacml` entry spanning 2.0–4.0, marked foreign. That
forced a single capability matrix to answer for three languages that differ enormously, and it
answered wrong: it asserted XACML "cannot express SharedVariableDefinition", which is true of
3.0 and false of 4.0 — the reader parses `<Bundle><SharedVariableDefinition>` natively. Since
the matrix is meant to be the export tool's precondition gate, an export tool built on it would
have refused to emit something it can emit perfectly well.

The code already believed the hub model before the registry did: `_remap` is False for V4_0
precisely because 4.0 identifiers are *already* ACAL URNs. The registry was the thing lagging.

Consequence worth stating plainly: **XACML 4.0 output is serialization, not export.** A
`writers/xacml.py` belongs beside the YACAL and JACAL writers. (→ xacml-writer-is-not-blocked)

## acal-web-is-stateless (July 2026) (→ ADR-0006)

The planned web UI (FastAPI + Jinja2 + HTMX) persists nothing. Policies and decision profiles
are uploaded and downloaded; neither is stored server-side. No database.

**WHY**: Two reasons, and the second is the real one.

Deployment: no DB means one process, `pip install` + `uvicorn`, ~60MB resident — it runs on a
Pi or a $5 VPS, which was a stated requirement.

Security: the documents this tool handles are **customers' authorization rules**. They describe
exactly who can reach what. A server that never stores them cannot leak them, and that property
is far cheaper to design in at the first commit than to retrofit after someone asks where their
policies are kept.

Stack rationale: FastAPI because the endpoint the web form POSTs to *is* the batch API,
auto-documented — the batch story falls out of the UI work rather than being a second parallel
implementation. HTMX because it is one script tag: no npm, no bundler, no Node in the deploy
path. Pyodide/WASM was considered and rejected — `cedarpy` is a Rust extension and Pyodide
cannot load arbitrary compiled wheels. Streamlit was rejected for ~300MB of dependencies and no
usable API.

## alfa-bag-overloading-private-marker (July 2026)

Bag-typed attributes signal their multiplicity to `cmp_expr` via a private `"_bag": True` key on the outer `{"AttributeDesignator": {...}}` wrapper dict. `cmp_expr` consumes the marker and strips it before returning in all code paths.

**WHY**: `_resolve_attr_path` returns a plain dict; changing it to return a tuple `(dict, is_bag)` would require updating every caller in the transformer. The `_bag` key on the outer wrapper is invisible to downstream consumers (neutral dict writers, `acal-explain` analyzer) because they access the inner `"AttributeDesignator"` key, not the wrapper. The only other option — reverse-looking up from the symbol table inside `cmp_expr` by AttributeId — would require iterating all symbol table entries and comparing full URNs, which is fragile if the URN was synthesized from the namespace. The private marker is cheap, local, and always stripped at the boundary.

## alfa-bag-type-is-cardinality-not-datatype (July 2026)

When an ALFA attribute block declares `type = bag`, the string `"bag"` sets `is_bag = True` and `attr_type` is cleared to `""`. A subsequent `datatype = <type>` clause then sets the element type.

**WHY**: `"bag"` is a cardinality modifier in Axiomatics ALFA, not an XSD or ACAL data type. Storing `DataType = "bag"` in the AttributeDesignator would produce an invalid neutral dict (no PDP recognises `"bag"` as a type) and would cause the `_TYPE_IS_IN_MAP` lookup to return `None`, silently falling back to the wrong function. The correct pattern matches what Axiomatics uses in real attribute files: `type = bag` + `datatype = integer` for a typed multi-valued integer attribute.

## alfa-function-map-sources-from-system-alfa (July 2026)

`_NAMED_FUNCTION_MAP` in the ALFA reader is sourced exhaustively from `system.alfa` (the canonical Axiomatics PDP 7.x runtime declaration file), converting the XACML version prefix (`xacml:1.0`, `xacml:2.0`, `xacml:3.0`) uniformly to `acal:1.0`.

**WHY**: The prior map covered ~20 functions and was manually curated, producing "Unknown ALFA function" warnings on real Axiomatics policies (date comparisons, bag introspection, type conversions, regex matches). `system.alfa` is the authoritative short-name → URN registry for the Axiomatics dialect — all functions a PDP user can call are declared there. Sourcing from it eliminates the completeness problem and ties the map to the same reference that Axiomatics tools use.

## alfa-reader-context-via-tree-meta-identity (July 2026)

When a Lark `Transformer` subclass needs top-down context (e.g. "which namespace encloses this node") that its own bottom-up, per-node callback signature can't supply, a separate pass over the *same* parse tree records that context keyed by `id(node.meta)`, and the transformer looks it up by `id(meta)` via `@v_args(meta=True)` on just the methods that need it.

**Why:** Lark's `Transformer` visits nodes strictly bottom-up — a node's callback only receives its already-transformed children, never a handle on its own position in the tree, so there's no way to thread "current namespace" downward as recursion proceeds. `Tree.meta` is the one thing that survives identically across two independent passes over the same parsed tree (`Lark.parse()` is only called once; both the symbol-collection pass and the transform pass walk that one tree object), even without `propagate_positions=True` — the `Meta` object itself is created once per node and stays the same object across repeated `.meta` access. This let the ALFA reader's `policy_decl`/`policyset_decl`/`rule_decl` recover their true enclosing namespace without switching the whole transformer to a top-down `Interpreter`, which would have required rewriting every method's signature.

## capability-matrix-is-the-delta-list (July 2026) (→ ADR-0005)

Each non-native source language gets a machine-readable capability matrix at
`acal-core/capabilities/<lang>.yaml`, keyed by **ACAL feature** (not by source construct),
declaring which ACAL features that language can express. It is authored in Phase 3 of
`/import-model`, before any reader code exists.

**WHY**: The plan for the eventual ACAL *export* tool was to audit each language for what it
can and cannot export, and write the result down as prose. Prose cannot gate an export tool,
so the audit would have been redone — a third time, after the reader and the doc — when
export was finally built, and by then the three would have drifted.

Keying by ACAL feature rather than source construct is the whole point. "What does this
source construct become in ACAL?" is the *import* question, and the reader's own code already
answers it. "What can this language say *about* ACAL?" is the *export* question, and nothing
in the codebase answers it — yet three separate consumers need it: the reader (warn vs.
error), `acal-explain` (report what a target language could never express), and the future
export tool (its precondition gate). Authoring it once per language is what makes export
tractable later; auditing three times in three places is what makes it not.

## cedar-expr-in-is-reuse-scope-entity-designators (July 2026)

Expression-position Cedar `in` and `is` (`principal in resource.readers`, `resource is List`)
translate through the *same* `entity-uid` / `entity-type` / `entity-ancestors` reserved
attributes that scope-position `in`/`is`/`==` already use — and the left operand of both must
be `principal`, `action`, or `resource` directly. An entity reached via attribute access
(`resource.owner in Team::"x"`) is a named `CedarUnsupportedFeatureError`, not a translation.

**WHY**: `entity-ancestors`/`entity-type` are populated by the PDP for the request's own four
variables; there is no attribute in the flat ACAL model for "the ancestor set of whatever
entity `resource.owner` happens to point to." Extending the reserved-attribute scheme to cover
that would need a new naming convention (something like `entity-ancestors:<attr>`) invented
speculatively — and checking the entire cedar-examples corpus (AWS's tinytodo, GitApp,
PhotoApp, and the `cedar-example-use-cases`/`oopsla2024-benchmarks` sets, 20 files) turned up
*zero* real policies that write `in`/`is` with anything but a bare request variable on the
left. The boundary is deliberate and named rather than spent effort on a case nothing in the
wild actually needs. If a future policy needs it, the corpus's `test_cedar_examples.py`
coverage check will surface it as a newly-failing `KNOWN_GAPS` entry rather than silently
mis-converting.

## cedar-record-chain-reading-is-flattened-construction-is-not (July 2026)

Reversal of a prior decision. Cedar's `record` datatype entry in `capabilities/cedar.yaml`
used to decline *all* record handling with one blanket note ("flattening a record into dotted
attribute names would invent attributes the PDP was never told about"). That blanket has been
split in two: *reading* through a multi-level attribute/record chain (`principal.a.b`, and
bracket `a["k"]`, which Cedar's own EST represents identically to `.attr`) now flattens into
one compound dotted `AttributeId` ("a.b") and is supported; *constructing* a Record as a value
(an inline `{a: 1, b: "x"}` literal, e.g. for `.contains(...)`) is still a hard error.

**WHY**: the "reading" half turned out to carry no risk beyond what was already accepted. The
single-level case (`resource.owner` → flat `AttributeId: "owner"`) was already disposition (a)
Direct with no warning at all; a deeper chain asks the PDP for one more flat value per level of
depth, which is the same shape of ask, not a new one. Running the reader against the real
cedar-examples corpus (→ hand-written-fixtures-dont-find-the-bugs-real-corpora-do) showed this
was the single largest blocker in practice — 8 of the corpus's 20 files failed on nothing but
this. The "constructing" half is a genuinely different problem: ACAL has no composite Value
type, so an ad-hoc structural value built inline has nowhere to land regardless of how
attribute reads are handled; that stays a hard error naming the gap, not a guess.

## central-language-registry (July 2026)

Every policy language is declared exactly once, in `acal-core/src/acal_core/languages.py`.
Format detection, reader dispatch, writer dispatch, and both CLIs' `--from` / `--to` choices
are all derived from it. Adding a language is one registry entry.

**WHY**: A format was previously declared in five places (`_VALID_FORMATS`, `_EXT_TO_FORMAT`,
the `load()` dispatch, and a hand-written `click.Choice` in each of the two CLIs). Five
declarations of one fact is four opportunities for them to disagree, and with Cedar and IAM
queued that number was about to grow. Parity tests in each tool's suite now fail if a CLI's
choices diverge from the registry, so the drift cannot return silently.

## conversion-decisions-are-data-not-flags (July 2026) (→ ADR-0006)

Every judgment call a *user* may legitimately make during conversion is enumerated as data, in
the `decisions:` block of `capabilities/<dialect>.yaml`: question, options, the consequence of
each, a default, the CLI flag that sets it, and a `triggers` condition. Three front-ends
consume that one definition — `--profile` (replay), `--interactive` (prompt), and the web UI
(form + download/upload).

Conversion becomes two-phase: `plan()` collects the decision points the *document actually
reaches*; `execute()` runs once they are resolved.

**WHY**: Cedar alone produced five user-facing decisions (presence fidelity, approximate
datatypes, unmapped datatypes, annotation loss, template handling). ALFA and XACML have their
own; Rego and IAM will add more. Expressing them as CLI flags leads to
`--strict --fail-closed --allow-approximate --expand-templates …` — a matrix nobody can hold in
their head, with undefined interactions, and no record of what was chosen.

The `triggers` field is what makes this better than flags rather than merely different: a
decision is raised only if the document reaches it. A Cedar policy with no decimals and no
attribute access asks nothing.

The durable artifact is a **decision profile** — an org answers once, replays across every
conversion, and can later answer "why was this policy converted this way?". For access control
that provenance is worth more than the convenience.

**What is deliberately NOT a decision**: correctness requirements. The Cedar combining
encoding (outer deny-unless-permit over inner deny-overrides) is not offered as a choice,
because the alternatives are simply wrong — offering them would be offering the user a way to
silently disable every `forbid` in their policy. A decision point is where a *reasonable person
could differ*, not where one answer is a bug.

## conversion-report-never-enters-the-document (July 2026) (→ ADR-0004)

`load_with_report(path, fmt) -> (doc, ConversionReport)` returns import-fidelity information
*beside* the neutral document. Provenance, source language, and lossy-mapping notes are never
written into the document itself.

**WHY**: To report what an import lost, that information has to reach the caller. The obvious
design — stamp a `SourceLanguage` / conversion-report key into the ACAL document so it
survives any pipeline — would make `acal-convert` emit documents that **fail our own
validators**: the ACAL schemas set `additionalProperties` / `unevaluatedProperties` to false
in several places, so an extra key is a structural violation. A converter whose output its
sibling validator rejects is worse than one that reports less.

The accepted cost is that fidelity is only available when explain performs the import itself;
a YACAL file converted in an earlier process has no memory of its source. That is honest —
the alternative is a claim we cannot substantiate. Carrying provenance properly requires a
spec extension point, which is on the roadmap, not a workaround.

## cross-reader-invariants-sweep-every-registered-language (July 2026)

Invariants that every reader must satisfy are asserted by parametrised sweeps over *all* fixtures,
with the fixture list derived from the language registry (`EXT_TO_FORMAT`) and dispatched by
extension rather than by content sniffing.

**Why:** Per-reader tests assert on the intermediate dict, so a reader can pass everything it owns
while emitting a document the schema or the type system rejects. Sweeps catch the class rather than
the instance: one reader's fix cannot silently regress in another.

Both details in that sentence were paid for. The previous sweep matched a hardcoded extension set
that omitted `.cedar`, so every Cedar fixture was silently excluded from the only cross-reader test
that existed — deriving from the registry means registering a language sweeps its fixtures
automatically. And dispatch is by extension because these are *reader* invariants: a content-sniff
miss routes a fixture to the wrong reader and asserts against the wrong code, which is not
hypothetical (two Cedar fixtures currently sniff as YACAL). Detection has its own dedicated tests.

Each sweep must be verified to have teeth by reverting its fix and confirming exactly the expected
fixtures fail; a sweep that passes because it never looks at anything is worse than none.

## datatype-resolution-ladder (July 2026) (→ ADR-0005)

Source datatypes and extension functions resolve through a three-step ladder, defined per
dialect in the `datatypes:` section of `capabilities/<dialect>.yaml`:

1. a **built-in direct mapping** exists → proceed (exact);
2. else a **datamap entry** exists → proceed; if `fidelity: approximate`, warn (b), error under
   `--strict`;
3. else → **hard error** (c), and the message names the missing entry.

**WHY**: Datatype mismatch is the recurring headache across every spoke, and the two obvious
policies are both wrong. Hard-erroring on every unmapped type makes the tool unusable — Cedar's
`decimal`, `ipaddr` and `datetime` are common, and refusing them refuses most real policies.
Best-effort mapping is worse: a near-miss on a comparison operator silently changes who gets
access. Cedar `decimal` is fixed-point to 4 places and ACAL `double` is IEEE-754 binary float,
so a comparison at a precision boundary decides differently — in an authorization policy, that
means someone gets in who should not.

The ladder makes the unmapped case *actionable* rather than terminal: the error names the one
YAML entry that would fix it. `acal_type: null` in a shipped map is a deliberate refusal to
guess, not an absence of thought — Cedar's `ipaddr` is null because mapping `isInRange` onto
string comparison would turn a subnet check into a text match that fails open.

This also fixes an existing blind spot: the XACML reader remaps datatypes by regex passthrough
(`XMLSchema#foo` → `acal:data-type:foo`) and will happily emit an ACAL datatype that does not
exist, unchecked. Retrofitting XACML and ALFA onto the ladder is follow-up work.

## heavy-runtime-dependencies-are-optional-extras (July 2026)

A dependency that is heavy (compiled wheels, large transitive trees) and needed only for a
specific runtime capability is declared as an **optional extra**, not a hard dependency. The
code imports it lazily (`try/except ImportError`) and raises a clear install hint when the
capability is actually used; the test suite mocks or skips it.

**WHY**: Two packages now follow this — `acal-core[cedar]` (cedarpy, a Rust wheel, only for
reading `.cedar`) and `acal-explain[llm]` (litellm + openai/tokenizers/tiktoken/aiohttp, only
for live LLM calls). Making either a hard dependency imposes a heavy, fragile install on every
user and every CI job for a capability many of them never invoke — and, as the litellm case
showed, a hard heavy dependency that fails to build takes the whole package's install down with
it. The base install stays light and robust; the capability is one extra away. The rule for
"heavy enough to be optional": a compiled/Rust/C wheel, or a dependency that itself drags in a
large stack, that serves one clearly separable feature. (→ simulate-a-ci-workflow-in-a-clean-env-before-committing-it)

## notice-id-is-a-concept-identifier (July 2026)

A `NoticeExpression`/`Notice` `Id` in the ACAL spec is a **concept** identifier, not an instance identifier: it names *what the obligation means and how the PEP must process it*. It is therefore **not** required to be unique within a Policy, Rule, or Result — the same `Id` may appear repeatedly with different `AttributeAssignment`s.

**WHY**: ACAL's `Id` properties are deliberately non-uniform. `PolicyId` is an instance identifier (must be unique); attribute `Id`, `FunctionId`, and notice `Id` are concept identifiers (repeats are legal and meaningful). The pull toward "every property named `Id` should be unique" is intuitive and wrong, and it has already been acted on once and had to be reversed.

Requiring uniqueness forces the obligation's *semantics* out of the `Id` and into an overloaded `AttributeAssignment` (`action = send-mail`), which breaks every preexisting XACML 3.0 obligation definition — their published `ObligationId` URIs become decorative, and the `Id` degrades into a per-occurrence instance tag nobody needs. It also blocks legitimate patterns: emitting `add-history` twice with different parameters, or emitting the same obligation from two rules that permit access for two different reasons.

It is additionally inconsistent with the evaluation model. Spec §8.16 passes notices *up* the tree from rule → policy → Result, so two rules emitting the same-Id obligation makes a unique-by-Id `ResultType` literally unrepresentable — and no de-duplication or merging rule exists anywhere to reconcile it.

## presence-semantics-must-be-explicit (July 2026) (→ ADR-0003)

Every reader emits `MustBePresent` **explicitly** on every `AttributeDesignator` it
synthesizes, set to whatever reproduces the **source language's real runtime behaviour**.
Never omit it and never silently harden it. Where the faithful value means the policy can fail
open, that is reported as a fidelity note; `--fail-closed` offers the hardened variant as a
deliberate, declared deviation.

**WHY**: Three readers, three different behaviours, only one of them defensible.

- **XACML** carries `MustBePresent` from the source — correct: the author decided.
- **ALFA** *omitted it entirely*, so the converted policy's behaviour fell back to an ACAL
  schema default that reflects nothing ALFA meant. Every ALFA-converted deny rule referencing
  an attribute the PDP does not supply could fail open, silently, with no diagnostic.
- **Cedar** was going to be hardened to `MustBePresent: true` on the reasoning that a `forbid`
  with a missing attribute should deny. Asking Cedar's own evaluator killed that: Cedar
  **skips** a policy it cannot evaluate, so the `forbid` does not fire and the decision is
  **Allow**. Cedar fails open. `true` would have been *safer than Cedar* — and therefore a
  different policy.

The line that resolves it: **a converter that changes decisions is not a converter.** Fidelity
is the job. Cedar's compensating control (its schema validator, which catches missing
attributes at authoring time) does not exist on the ACAL side, so the hazard is real — but the
answer is to *report* it, and to offer `--fail-closed` for users who want hardening, not to
impose a decision change on everyone by default.

One exception, and it is not a hole: inside a `has` operand `MustBePresent` stays `false` even
under `--fail-closed`, because "is this attribute present?" is exactly what `has` asks.

The general rule this replaces: presence semantics were never stated anywhere, so each reader
improvised. Improvising a fail-open in an access-control converter is how you ship a hole.
(→ find-based-readers-drop-what-they-do-not-ask-for)

## provenance-rides-a-metadata-property-behind-an-opt-in-flag (July 2026) (→ ADR-0007)

Fidelity information may now enter the document, but only through a `Metadata` property and
only when the caller asks for it (`acal-convert --provenance`). This qualifies rather than
reverses (→ conversion-report-never-enters-the-document): the default is unchanged, because
the spec extension point that decision was waiting on is *proposed*, not adopted.

**WHY**: The old decision's stated cost — a converted document has no memory of its source —
turned out to be the worst failure mode precisely for a *fidelity* record, which is worthless
if it can be silently lost. The blocker was never the idea; it was that any extra key fails
our own validators. `Metadata` is the shape that resolves it, and it must be opt-in until the
TC adopts it, because output carrying `Metadata` still fails `yacal-validate` today. Shipping
it as the default would reintroduce exactly the sin the earlier decision refused.

Three shapes were forced by the spec rather than chosen:

- **`PolicyIssuer` cannot be the carrier**, though it looks like the obvious one. §7.4: a PDP
  not implementing the Administration and Delegation profile *"MUST report an error or return
  an `Indeterminate` result if it encounters this object"* — triggered by the field being
  populated at all, whatever is inside. Metadata needs the opposite rule, an explicit
  MUST-ignore, which nothing in ACAL provides today.
- **Attributes only, never `Content`.** §7.34 makes `ContentType` support optional, and the
  JSON schema explicitly invites implementers to delete the subschema when they do not support
  it. Provenance living there would depend on a feature implementations are invited to remove.
- **No new datatype for the JSON report.** A `DataType` participates in the type system —
  equality and matching functions, designator resolution, the `Value`/`DataType` consistency
  constraint. A blob wants a media-type hint, not a type. It rides the default `string`
  datatype and the `AttributeId` defines its format by convention.

`Metadata` is generic, not provenance-specific: the same container is wanted for author,
timestamps and tags — needs that had been served by `PolicyIssuer`. Provenance is therefore a URN
namespace *inside* `Metadata`, not a type of its own.

## unadopted-spec-changes-are-applied-by-name-never-by-leniency (July 2026) (→ ADR-0007)

A schema change we want but the TC has not adopted lives in `docs/proposals/<name>/` as
fragments in every serialization it touches, and the validators apply it only when asked:
`yacal-validate --proposal metadata`. The applied proposals are named on the outcome line
(`PASS ... + UNADOPTED proposal 'metadata'`), recorded on `ValidationResult`, and emitted in
`--json`. `acal-convert --provenance --validate` passes the name through, because the tool
that wrote the `Metadata` is the one that has to declare what admits it.

**WHY**: (→ provenance-rides-a-metadata-property-behind-an-opt-in-flag) left `--provenance`
output unvalidatable, which made the feature impossible to demonstrate — the one thing a
proposal to a committee needs. Three alternatives were rejected:

- **Folding it into `_patch_core_schema_shape_bugs`.** That function repairs defects in the
  published schema and runs unconditionally, which is right for defects. A proposal is the
  opposite case: the schema is behaving as intended and we are asking it to say something new.
  Hiding one among the other would make an unadopted feature indistinguishable from a
  workaround, and the validator would be lying about what ACAL admits.
- **A general `--lenient` or `--experimental` flag.** "Experimental" is the wrong word — the
  design is settled, just unadopted — and a blanket relaxation cannot say *what* it admitted.
- **Hardcoding the proposed shape in Python.** This is the important one. The fragment the TC
  reviews and the fragment the validator applies are the **same file**. A Python copy would
  drift from the written proposal the first time either moved, and the drift would be
  invisible, because the demonstration would still pass.

A fragment may only *add* — `$defs` entries and `PropertyAdditions` on named existing types.
Redefining a host type raises. That restriction is what stops a fragment silently reverting an
upstream change to a type it happens to mention, and it is why fragments carry no copy of any
published definition.

## unconverted-constructs-raise-they-do-not-vanish (July 2026) (→ ADR-0002)

Every `find()`-based builder in a reader carries an explicit known-children allowlist and
raises `XACMLUnsupportedFeatureError` on anything outside it — including valid constructs that
are simply not implemented yet.

**WHY**: A reader assembled from targeted `find()` / `findall()` calls silently ignores every
element nobody asked for. That is not a hypothetical: `_rule()` never read `<Target>`, so a
Rule's Target was dropped in every XACML version and a rule scoped to doctors converted into a
rule permitting **everyone**. `_result()` was likewise dropping Obligations, AssociatedAdvice,
Attributes, and PolicyIdentifierList — an obligation lost from a Result is an enforcement
requirement the PEP never sees.

The allowlist is the only thing that turns "we forgot to handle X" from a wrong answer into an
error message. Raising on the *unimplemented* (not merely the invalid) is the deliberate part:
a user who hits it files a bug; a user who does not hit it gets a policy that means something
other than what they wrote. (→ find-based-readers-drop-what-they-do-not-ask-for)

## acal-core-as-shared-library (June 2026)

All format readers and writers live in a dedicated `acal-core/` package. The `acal-converter` tool is a thin CLI wrapper that imports from it. Future tools (`acal-explain`, and any others) depend on `acal-core` directly.

**WHY**: The `acal-explain` tool needs the same readers and format-detection logic as `acal-converter`. The original per-tool-directory pattern (one self-contained `pyproject.toml` per tool, no shared libraries) was chosen to avoid build-system coupling — but it only holds when tools share no logic. Once a second tool needs the same readers, the only options are duplication or a shared library. Duplication is worse: two copies of the ALFA grammar and Lark transformer would diverge. The shared library breaks the pattern intentionally and only for logic that genuinely belongs at the core: parsing and serialization of ACAL formats. CLI entrypoints, configuration, and output formatting remain per-tool. Writers were included alongside readers because future bidirectional conversion (ACAL → source language) will also need shared serializers. (→ per-language-tools-no-xml)

## acal-explain-acal-only-input (June 2026) — SUPERSEDED July 2026

**Superseded by (→ acal-explain-reads-every-source-language). Kept because the reasoning
was sound and only one premise turned out to be wrong.**

`acal-explain` accepts only XACML, YACAL, and JACAL as input — ALFA is explicitly rejected with a message directing the user to convert first.

**WHY**: `acal-explain` explains what an ACAL policy is expressing. ALFA is a source language that gets *converted into* ACAL; explaining an ALFA file directly would require running the ALFA reader and then explaining the resulting ACAL neutral dict anyway. The tool's purpose is ACAL-family insight, not ALFA parsing. Making the rejection explicit (with a `acal-convert … | acal-explain` hint) is clearer than silently accepting ALFA and potentially confusing users who expected ALFA-level semantics.

**What was wrong with it**: the argument "you'd just run the reader and explain the neutral
dict anyway" is *correct*, and is precisely the reason to accept ALFA rather than reject it —
the work is identical either way, so the only thing the rejection bought was making the user
do it by hand and leave a `.yaml` on disk they never wanted. The premise that the user wanted
an ACAL artifact was never checked.

## acal-explain-config-file (June 2026)

LLM provider, model string, API credentials, and output format defaults are configured via `~/.config/acal-explain/config.toml` with env var overrides (`ACAL_EXPLAIN_MODEL`, `ACAL_EXPLAIN_API_KEY`, `ACAL_EXPLAIN_API_BASE`). No model versions are hardcoded anywhere in the tool.

**WHY**: This is an open-source tool; users run it with their own credentials against their own preferred provider. Hardcoding model strings would make the tool go stale as new versions drop. The `~/.config/acal-explain/` path follows the XDG convention already established by `~/.cache/acal-validator/`. litellm's `provider/model` convention (e.g. `anthropic/claude-sonnet-4-6`, `ollama/llama3`) is used directly so users can switch providers without changing anything except the config file.

## acal-explain-two-call-llm (June 2026)

`acal-explain` makes two separate LLM calls: (1) structural summary (what the policy does, given the full neutral dict as JSON), (2) observations/nuances (given only the structured analysis findings — shadowed rules, default-deny gaps, obligation gaps, unresolved attrs).

**WHY**: A single call mixing "explain what it does" and "find the problems" produces unfocused output — the model tends to either narrate the JSON or make generic observations without grounding. Separating the calls keeps each prompt tightly scoped. The second call receives pre-computed structured findings rather than raw JSON, which prevents the model from hallucinating issues that aren't there and keeps the observations section factual and specific.

## acal-validator-per-tool-directory (June 2026)

Each tool in this repo lives in its own self-contained subdirectory with its own `pyproject.toml` and `src/` layout, rather than sharing a monorepo package manifest.

**Why:** The tools repo is intended to host tools written in different languages. Forcing a single manifest would require choosing one build system and one language. Per-tool directories allow each tool to be installed, tested, and released independently.

## alfa-apply-in-body (June 2026)

The `applying_kw` alternative is allowed both before `{` (ACAL convention) and inside `policy_body` / `policyset_body` (Axiomatics convention). The transformer checks for `str` items in the body list when no combining algorithm was provided in the pre-body position.

**WHY**: Axiomatics ALFA consistently puts `apply <algo>` inside the braces alongside `target clause` and rules. ACAL synthetic fixtures used the pre-brace form. Neither form is wrong — the ALFA spec is ambiguous on this point. Supporting both means the converter accepts real-world files without preprocessing.

## alfa-keyword-exclusion-in-dotted-id (June 2026)

The ALFA grammar excludes all ALFA reserved words from matching the `DOTTED_ID` terminal via a negative lookahead regex, rather than relying on terminal priority to resolve the ambiguity.

**WHY**: Lark's earley parser with `ambiguity="resolve"` picks the first valid alternative in a rule regardless of terminal priority. When `func_call: DOTTED_ID "("` appeared before `var_ref: VAR_REF_KW "("` in the `primary_expr` alternation, `variable(name)` was always parsed as a `func_call` (with `variable` tokenized as DOTTED_ID), because earley explores all options and then picks by order, not by specificity. Preventing DOTTED_ID from ever matching reserved words makes the grammar unambiguous by construction rather than by resolution policy. The pattern is: `DOTTED_ID: /(?!(namespace|policy|...|variable)[^a-zA-Z0-9_])[a-zA-Z_].../`.

## alfa-policyset-as-policy (June 2026)

A `policyset_decl` that appears at the namespace level is surfaced in the ACAL neutral dict as a `"Policy"` key, not a `"PolicySet"` key.

**WHY**: The neutral dict top-level schema only has `{"Policy": ...}` and `{"Bundle": {"Policy": [...]}}` forms. A `policyset` in ALFA is structurally equivalent to a `policy` in ACAL — both have `PolicyId`, `CombiningAlgId`, `Target`, and `CombinerInput`. Emitting a `"PolicySet"` wrapper that no writer or downstream consumer handles would cause silent data loss. The writers (YACAL, JACAL) treat the neutral dict as pass-through, so the key name matters at the output level, not the ALFA source level.

## alfa-reader-uses-lark-not-antlr (June 2026)

The ALFA reader uses the `lark` Python parsing library with a custom ALFA grammar, not the ANTLR4 runtime with the official OASIS/Axiomatics ALFA grammar.

**WHY**: ANTLR4 requires a Java runtime for grammar compilation and adds `antlr4-python3-runtime` as a package dependency. ACAL's design philosophy is to shed the legacy XACML toolchain — carrying ANTLR into a modern JSON/YAML-profile converter runs counter to that goal. `lark` is pure Python, requires no compilation step, and the grammar risk is mitigated by test-driven development against real-world ALFA documents. If the grammar proves insufficient for a specific ALFA construct, it can be extended without changing the runtime dependency.

## alfa-separate-error-types (June 2026)

The ALFA reader defines two distinct exception classes: `ALFASyntaxError(ValueError)` for parse failures and `ALFAUnsupportedFeatureError(ValueError)` for semantic conversion failures. Both inherit `ValueError`, matching `XACMLUnsupportedFeatureError`.

**WHY**: Callers need to distinguish "this file is not valid ALFA syntax" (user supplied wrong input) from "this ALFA construct has no ACAL equivalent" (language gap, user needs to redesign). These require different user actions and different error messages. Inheriting `ValueError` rather than stdlib `SyntaxError` keeps the exceptions in application-error territory rather than interpreter-error territory, avoiding the need to populate interpreter-specific attributes (`lineno`, `filename`, `offset`) that `SyntaxError` carries.

## alfa-system-decl-discard (June 2026)

System.alfa-style declarations (`ruleCombinator`, `policyCombinator`, `type`, `category`, `function`, `infix`) are parsed by the grammar and silently discarded by the transformer — they are not collected into the symbol table.

**WHY**: These declarations are PDP runtime configuration (mapping short names to XACML URNs for combining algorithms, types, and operators). They have no ACAL equivalent — ACAL uses fixed combining algorithm URNs and does not need type or operator declarations. The grammar must accept them so `system.alfa` can be passed as an `--include` file without parse errors; the transformer discards them because they contribute nothing to the ACAL output. The `infix` body grammar uses `INFIX_BODY: /[^}]+/` (a single regex terminal matching everything except `}`) to avoid writing a full type-signature sub-grammar that will never be used.

## alfa-target-clause-keyword (June 2026)

The `target_clause` rule accepts an optional `_CLAUSE_KW` ("clause") after the `target` keyword, matching the full Axiomatics ALFA syntax `target clause <expr>`.

**WHY**: Axiomatics ALFA consistently uses `target clause <expr>`. The ALFA spec grammar uses the two-word form. Our synthetic test fixtures were written without `clause` and happened to work (because `clause` was parsed as a DOTTED_ID attr_path, leaving the expression to follow — which happened to parse correctly for simple fixtures). Real-world policy files expose the gap immediately. Adding `_CLAUSE_KW?` preserves backward compatibility with either form.

## alfa-two-pass-symbol-table (June 2026)

The ALFA reader operates in two passes: a pre-pass (`_collect_symbols(tree)`) that walks the raw Lark `Tree` to populate a `_SymbolTable` (attribute declarations, obligation/advice URNs, namespace hierarchy), then a `AlfaTransformer(symbols, strict)` pass that resolves all paths and identifiers against the table.

**WHY**: ALFA allows shorthand attribute paths (`user.role`) where `user` is bound to a category via an `attribute { category = subjectCat }` declaration elsewhere in the file. A single-pass Lark Transformer visits nodes bottom-up and cannot resolve a shorthand path without first knowing all declarations. Policy-scoped variables are the one exception — they are tracked in `self._current_vars` inside the Transformer (reset per policy block) rather than in the symbol table, because they are short-lived and not referenced across blocks.

## content-sniff-first-detection (June 2026)

Format detection sniffs the file content first and uses the file extension only as a fallback when the content produces no clear signal.

**Why:** The stated product goal is language-first detection — a `.json` file that actually contains XML should be validated as XACML, not JACAL. Extension-first would silently send it to the wrong validator and report a syntax error. One special case: a `.yaml`/`.yml` file whose content starts with `{` is treated as YACAL (not JACAL) because YAML is a strict superset of JSON and YACAL documents may use JSON-compatible syntax.

## import-model-skill-documents-before-code (June 2026)

The `import-model` skill requires Phase 3 (writing the expressiveness doc section with all gap dispositions) to be confirmed by the user before Phase 4 (implementation) begins.

**WHY**: Gap decisions made during analysis are easy to silently reverse during implementation — a construct that was agreed to raise an error gets quietly mapped instead, and the documentation is updated after the fact to match the code. Requiring written documentation and explicit user confirmation before any code is written makes the decisions reviewable and reversible. It also produces a paper trail for why each gap was handled the way it was, which matters for security-critical policy conversion tools where silent semantic changes can be dangerous.

## jacal-profile-composition-via-dynamic-ref (June 2026)

Profile activation (XPath, JSONPath) is implemented by constructing an in-memory "composed root" schema with `$dynamicAnchor` entries in `$defs`, registered in the `referencing` registry alongside the core and profile schemas.

**Why:** The JACAL core schema uses `$dynamicRef`/`$dynamicAnchor` (JSON Schema 2020-12) as extension points. The spec provides a reference example (`jacal-root-schema-example-using-xpath-and-jsonpath-profiles.json`) showing the intended composition pattern. Auto-detecting profiles from document content and composing the root at runtime avoids requiring users to supply a root schema file — the tool handles it transparently.

## lark-keyword-discard-prefix (June 2026)

All ALFA grammar keyword terminals whose string value is not needed by the transformer use the `_` prefix (e.g., `_POLICY_KW`, `_CONDITION_KW`) so Lark auto-discards them from the transformer's item lists.

**WHY**: Without `_` prefix, Lark includes named keyword terminals as `Token` objects in the children list passed to each transformer method. This makes position-based access to actual content unreliable — `policy_decl` receives `[Token('_POLICY_KW','policy'), Token('IDENTIFIER','DocAccess'), ...]` instead of `[Token('IDENTIFIER','DocAccess'), ...]`. Every method needs to filter or skip tokens, which is error-prone and verbose. The `_` prefix is idiomatic Lark for "structural glue — don't pass to transformer." Value-carrying terminals that the transformer needs (PERMIT_KW, DENY_KW, CMP_OP, etc.) keep their names.

## one-test-path-per-yacal-rule-family (June 2026)

The `yacal-validator` suite intentionally maintains at least one deliberate test path for every current YACAL constraint-catalog rule, plus explicit coverage of YAML-specific conformance rules and every supported root document form.

**Why:** This tool is being positioned as the reference validator for YAML ACAL policies. "A lot of tests" is not a sufficient bar; the suite needs traceable coverage over the actual rule inventory so we can tell the difference between an unimplemented rule, an unreachable rule, and a rule that is working correctly. This decision directly shaped the fixture expansion work: when the upstream schemas made some catalog rules unreachable, we patched the loader locally rather than accepting blind spots in the compliance suite.

## yacal-two-layer-validation (June 2026)

YACAL validation runs in two layers: JSON Schema Draft 2020-12 structural validation first, then the machine-readable constraint catalog (`acal-core-yaml-v1.0-constraints.yaml`) only if structural validation passes.

**Why:** The constraint catalog enforces higher-order rules (uniqueness, reference integrity, graph acyclicity) that JSON Schema cannot express. Running catalog checks against a structurally invalid document produces confusing cascading errors. The two-layer gate keeps error messages actionable.

## jacal-profile-composition-uses-type-tree-refs (prior session)

The JACAL composed root schema references `*TypeTree` names (e.g., `XPathPolicyDefaultsTypeTree`), NOT `*TypeExtension` like YACAL does.

**WHY**: The JACAL XPath profile schema was authored to use `*TypeTree` as the `$ref` target for dynamic anchors. YACAL requires a corrective patch at runtime (`*TypeTree` → `*TypeExtension`); JACAL uses the correct names as-authored and requires no patch.


# Index of the other entries in force

- [acal-convert builds and encodes the whole output in memory and opens the -o target only once that succeeded, so a refused or failed conversion leaves an existing file as it was; no rename, so a symbolic link and /dev/stdout keep working](records/decisions/acal-convert-writes-output-only-after-success.md)
- [A Content Body keeps its source form in the document model and is given the target's 7.36 form when written (acal_core.content): text kept, JSON numbers exact, YAML moved as its node graph, XML comments and processing instructions kept, base64 where the target cannot hold the document; an omitted MediaType keeps the source's default and is stated where the target's differs; other media types carried as they are, native data refused for XACML 4.0](records/decisions/content-bodies-take-the-targets-form.md)
- [Every reader of JSON a document can reach refuses an object that repeats a name (acal_rules.json_text, names compared after escapes); acal-convert refuses content the validators reject (a JSON document with a repeated name in any form, a YAML document whose mapping repeats a key, compared by Core Schema value); acal-evaluate refuses a repeated name with or without validation](records/decisions/repeated-names-and-invalid-content-are-refused.md)
- [XML content is read with its prefixes (expat) and written by acal_core.xmltext, never ElementTree's canonicalize: every element keeps its in-scope namespaces (each binding that differs from its surroundings declared once, used or not; xmlns="" where its surroundings have a default it lacks), attributes sorted, the result parsed again before it is returned; the XACML 4.0 reader reads a Body's content with its prefixes, and the writer declares no prefix around a Body](records/decisions/xml-content-is-written-by-our-own-serializer.md)
- [The XACML 4.0 writer writes a carriage return in any character content as &#13; (as it already did in attributes), the XACML reader keeps it when it rebuilds XML content as text, and the writer refuses, naming it, a character XML cannot carry at all, instead of writing XML no processor will read](records/decisions/xml-text-escapes-carriage-returns.md)
- [XACML 1.0-3.0 and ALFA patterns that use the Unicode 3.1 block names IsGreek, IsCombiningMarksforSymbols or IsPrivateUse are written as the same characters in current names, a content change local to the policy; \P{IsPrivateUse} inside a class is refused; other strings holding them get a note; hub input is never rewritten](records/decisions/converter-rewrites-superseded-block-names.md)
- [A native JSON or YAML literal (boolean, integer, float) at a function argument, parameter argument or Iterant of another type is a static data type error, reported under that position's type rule; a string where the type has a native form stays a representation error](records/decisions/native-literals-keep-their-fixed-type.md)
- [acal-evaluate exits 0 for any rendered decision, 3 when evaluation reached an unimplemented mandatory feature (a gap), 1 for a refused input, 2 for a tool error; a gap in a policy's own content makes it Indeterminate before evaluation, one reached only during evaluation is that expression's Indeterminate; unsupported optional features are not gaps](records/decisions/pdp-exit-codes-separate-gaps-from-results-3.md)
- [acal-pdp takes the string inputs of every normalization-sensitive Annex C operation in NFC (Core 8.1.1): equality, ordering, starts/ends/contains, substring positions, from-string conversions, set membership, regular expressions (subject and expression), the rfc822Name-match pattern; the insensitive ones keep the written strings](records/decisions/pdp-normalization-sensitive-operations-take-nfc.md)
- [acal-pdp evaluates C.3.13's fn:matches with its own translator from the XPath 3.1 regex syntax to explicit code point sets, block escapes included (exact names of acal-pdp's one Unicode version, surrogate blocks excluded; an undefined name is FORX0002); every pattern is translated when it is evaluated](records/decisions/pdp-translates-xpath-regular-expressions-itself-2.md)
- [acal-pdp takes every Unicode property from one version, 17.0: NFC, case mapping and categories from Python 3.15's unicodedata, block names from a table generated from Unicode 17.0's Blocks.txt; it refuses (exit 2) any Python whose unicodedata differs; only acal-pdp requires Python 3.15](records/decisions/pdp-uses-one-unicode-version.md)
- [User-facing docs and CLI help lead with XACML 1.0-3.0 migration, conversion between the ACAL serializations and validation; ALFA and Cedar appear only as optional importers, marked alpha; further languages are being considered for the future](records/decisions/docs-lead-with-xacml-migration-and-acal-2.md)
- [x500Name (RFC 4514 form only), rfc822Name (RFC 5321 Mailbox), ipAddress and dnsName are parsed by acal_rules.names, which the validators and acal-pdp share; conversion writes an XACML x500Name in RFC 1779/2253 form in RFC 4514 form as a content change, and refuses any other value outside its type's syntax](records/decisions/name-type-values-are-parsed-once-in-acal-rules.md)
- [All nine packages carry one version; a release is a vX.Y.Z tag on main, made only after CI passes on the pushed commits, with release notes on GitHub; the first release is v0.3.0](records/decisions/packages-share-one-version-and-a-release-tag-2.md)
- [XACML conversion is tested on three corpora fetched at pinned commits (AuthzForce's 3.0 tests, the OASIS 1.0/1.1 and 2.0 conformance tests), against expectations tables that justify every non-default outcome, with the 1.x and 2.0 suites, and the 2.0 suite and AuthzForce's 3.0 copies of it, as each other's oracles](records/decisions/xacml-conversion-is-tested-against-the-conformance-corpora-3.md)
- [The XACML 4.0 reader's for_validation mode keeps what the model rules still check; xacml-validator uses it, converters do not](records/decisions/xacml-reader-has-a-validation-mode-2.md)
- [Read for validation, an XACML 4.0 <Value> that states the String or Boolean DataType stays in the typed form, so a stated type that disagrees with its position is reported as a data type error, not a value in the wrong form](records/decisions/xacml-validation-mode-keeps-a-stated-string-or-boolean-type.md)
- [The XACML 4.0 writer writes a bare integer whose inherited data type is Double with the Double DataType, wherever the document shows that type; a reference into another document cannot](records/decisions/xacml-writer-types-an-integer-that-inherits-double-as-double.md)
- [acal-pdp (acal-evaluate) evaluates one request against one policy or bundle in XACML 4.0, JACAL or YACAL only, validated first, and prints the spec's Response in JACAL form beside its own record](records/decisions/acal-pdp-evaluates-only-the-hub.md)
- [The JSON and YAML validators evaluate JSON Schema pattern with ECMA-262 semantics; the published schemas are unchanged](records/decisions/json-schema-patterns-are-ecma-262.md)
- [corpus/test_decisions.py evaluates every converted OASIS and AuthzForce case through acal-evaluate's loader, in all three serializations, and compares the Decision with the suite's expected response; every difference is a gap, an unsupported feature, or listed with its reason](records/decisions/pdp-decisions-are-checked-against-the-conformance-suites.md)
- [Where the text leaves a choice open, acal-pdp takes one reading, names it in its README and code with the sentence it rests on, makes it configurable where cheap, and reports the configuration with every result](records/decisions/pdp-open-readings-are-named-and-reported.md)
- [yacal-validator builds the document from ruamel.yaml's event stream under the exact YAML 1.2.2 Core Schema, checking tags, anchors, nulls, merge keys and keys as nodes](records/decisions/yacal-is-read-from-parser-events.md)
- [The YACAL writer double-quotes every URI-like string and every Version, and writes infinity and not-a-number as .inf, -.inf, .nan](records/decisions/yacal-writer-quotes-uris-and-writes-special-doubles-as-floats.md)
- [A Multiple Decision scope of Immediate is dropped, and an Issuer on a content-selector or multiple:content-selector request attribute is dropped, each reported as a content change and refused under --strict; any other scope ACAL does not allow is refused](records/decisions/profile-request-values-convert-to-what-acal-allows.md)
- [The RBAC hasPrivilegesOfRole action value (anyURI) becomes ACAL's has-privileges-of-role (string) in requests, and in policies where anyURI-is-in or anyURI-equal compares it with action-id, which becomes string-is-in; other anyURI reads of action-id in that policy are results-tier; any other use is refused](records/decisions/rbac-has-privileges-of-role-converts-in-known-forms.md)
- [XACML 1.x-3.0 requests convert to ACAL requests; XACML 2.0/1.x subjects of one category merge into one entity, other repeated categories stay separate; values group by (AttributeId, DataType, Issuer); disagreeing IncludeInResult is a results-tier change; shared values follow the policies' rules](records/decisions/xacml-requests-convert-grouped-by-attribute-key-3.md)
- [XACML constructs ACAL defines differently are tiered: error-case differences (including a rule's Target folded into its Condition) convert with a note, normal-evaluation differences are refused unless --accept-semantic-changes, --strict refuses both](records/decisions/xacml-semantic-changes-are-tiered-2.md)
- [XACML 3.0 Entities Profile constructs convert to what ACAL Core made of them (quantified expressions, EntityAttributeDesignator, XPathEntityAttributeSelector); PolicyIssuer and MaxDelegationDepth carry across; entity values are refused until the YACAL/JACAL schemas give them a form](records/decisions/xacml3-entities-profile-converts-to-acal.md)
- [AI assistant configuration (.claude/, CLAUDE.md, .grok/, AGENTS.md and the like) is per-contributor and never tracked; the repository tracks only what builds, tests and documents the code, plus the diary records](records/decisions/assistant-configuration-stays-local.md)
- [Readers of languages outside the XACML family and ACAL (ALFA, Cedar) are optional importers: registered once, loaded only when used, never imported by the core; a test runs the core with their modules absent](records/decisions/optional-importers-are-separable-from-the-core.md)
- [lark (ALFA) and cedarpy (Cedar) are acal-core extras, not base dependencies; without its extra an importer still recognises its files and refuses them with the install line](records/decisions/optional-importers-parsers-are-extras.md)
- [The PDP API schema filters (jq, XSLT) stay as PEP helpers outside the core, with a standard-library Python alternative to the XSLT; tests run them against the current specification so their kept names cannot drift unnoticed](records/decisions/pdp-api-schema-filters-are-kept-current-by-tests.md)
- [Every reader of a language that writes the 14 swapped functions (and xpath-node-match) in XACML's order reorders their arguments, on every route: XACML 1.x-3.0, ALFA's named calls, Cedar's like; one shared list](records/decisions/readers-reorder-the-functions-acal-swapped.md)
- [An identifier a spoke supplies or a reader invents stays if valid (RFC 8141 syntax for urn:); otherwise attribute, policy, category and notice ids are qualified with a base, every issuer is encoded one-to-one as an XML Name keeping a URL's scheme (scheme:// becomes scheme::, a literal :: escaped), rewrites never land on an id in use or reach into data, others refused](records/decisions/spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-5.md)
- [A value changed so the output conforms is a content change, reported as kind, old and new, apart from the notes about how the source's meaning was carried across; a refusal shows everything noted before it](records/decisions/conversions-report-content-changes-apart-2.md)
- [A model may suggest a repair only in a refusal notice, labelled unverified, if the user configured one; the tool never applies, converts or validates a suggestion, records no acceptance, and conversion stays deterministic (design, not built)](records/decisions/model-repair-suggestions-only-in-refusal-notices.md)
- [The validators resolve a policy or shared-variable reference as the spec does (version match, most recent acceptable); where that cannot be decided the check is a skip and the run INCOMPLETE](records/decisions/references-resolve-by-version-match.md)
- [The user guide lives in docs/guide/; its examples are written for it, every command is run in a fresh environment before it is documented, and a converter test keeps the examples converting as the pages show](records/decisions/user-guide-commands-are-run-and-its-examples-tested.md)
- [XACML 1.0 and 1.1 (one namespace, dialect xacml-1.x) are read by the XACML 2.0 structure plus what 1.x differs by: Any* sections, a Condition that is an Apply, no Version, three renamed identifiers, function:present refused](records/decisions/xacml-1x-is-read-by-the-2.0-structure.md)
- [XACML 1.0-3.0 identifiers convert by what the specs say: listed equivalents, XACML 3.0 replacements, redefined namesakes by tier with a note naming every use, legacy algorithms with a loss note, other standard operations refused, vendor functions and algorithms kept with a note of the assumption, everything else kept](records/decisions/xacml-identifiers-convert-by-the-spec-tables-3.md)
- [An XACML 2.0/3.0 document missing an attribute its schema requires is refused before conversion, naming the element and attribute; only XACML 2.0 gives an absent Version a default](records/decisions/xacml-sources-missing-required-attributes-are-refused.md)
- [XACML 1.0/2.0 XPath over the request context (selector RequestContextPath, xpath-node-* string arguments) converts to XPath on the resource category's Content: exactly through ResourceContent, with a noted assumption for a foreign-namespace descendant path, refused otherwise](records/decisions/xacml2-request-context-xpath-converts-into-the-resource-content.md)
- [Conversion drops an XPath declaration that governs nothing, converts XPath 1.0 (either spelling; undeclared in XACML 1.0/2.0) to 2.0 where every governed expression is in a location-path subset that means the same under stated preconditions, and fails otherwise; validation always fails an unsupported declaration](records/decisions/xpath-declarations-are-judged-by-the-output-4.md)
- [A JSON Schema failure is reported where it happens, with a short reason, by following the alternative the document meant; never as the whole document at $](records/decisions/schema-errors-are-explained-at-their-cause.md)
- [ALFA policy names and relative XACML 2.0/3.0 PolicyIds become <policy-id-base><name> URIs, references alike; the XACML rewrite is reported; anonymous ALFA rules are rule_<n>](records/decisions/spoke-policy-ids-are-qualified-with-a-base.md)
- [An untyped XACML 4.0 <Value> in a function argument is read as that argument's type; the writer states DataType String where a string sits under an Integer, Double or Boolean argument](records/decisions/xacml4-untyped-values-take-their-argument-type.md)
- [The YACAL writer never wraps long strings: ruamel.yaml's wrapping could change a string's content](records/decisions/yacal-writer-never-wraps-lines.md)
- [An ALFA file that declares no policy raises ALFANoPolicyError naming --include, instead of converting to {}](records/decisions/alfa-declaration-libraries-are-refused-as-policies.md)
- [Every validator checks URI-typed properties against the readers' own identifier-URI rule, which lives once in acal-rules](records/decisions/uri-values-must-be-valid-identifier-uris.md)
- [Validators check that a bare value can denote the DataType its parent declares (value-representation-matches-datatype)](records/decisions/bare-values-must-denote-their-datatype.md)
- [Every validator requires the core schema, both profile schemas and the catalog; a missing one is a tool error, never a smaller validation](records/decisions/validators-require-every-published-schema.md)
- [The XACML reader refuses XACML 2.0/3.0-only elements in an XACML 4.0 document, and its acceptance is tested against the published schemas](records/decisions/xacml4-input-must-conform-to-xacml4.md)
- [Invalid spoke attribute ids become <base><percent-encoded name>, written {attr}<name> by default; ALFA/XACML rewrites are losses, Cedar's a published mapping.](records/decisions/attribute-ids-are-qualified-with-a-base.md)
- [While the toolchain is reset for CSD-02, GitHub issues are filed only for larger, architectural changes; small findings are fixed in the current work.](records/decisions/issues-are-for-architectural-changes-during-the-reset.md)
- [A source rule Id or VariableId that is not an ACAL local identifier is rewritten by one shared rule: forbidden characters become '.'.](records/decisions/readers-rewrite-local-identifiers-one-way.md)
- [XACML attribute selectors convert to XPathAttributeSelector carrying every prefixed in-scope namespace binding; a foreign default namespace is reported, not carried.](records/decisions/xacml-selectors-carry-their-in-scope-namespaces.md)
- [CI validates against a tagged committee draft of the spec, moved deliberately](records/decisions/ci-pins-a-published-spec-draft.md)
- [Where a supplementary check and a catalog rule report the same node, the catalog's finding is kept](records/decisions/supplementary-checks-yield-to-overlapping-catalog-findings.md)

# No longer in force

Superseded or retired: history and what did not work, never current rules.

- acal-evaluate exits 0 for any rendered decision, 3 when evaluation reached an unimplemented mandatory feature (a gap), 1 for a refused input, 2 for a tool error; a gap in a policy's own content makes it Indeterminate before evaluation, one reached only during evaluation is that expression's Indeterminate; unsupported optional features are not gaps — superseded by [pdp-exit-codes-separate-gaps-from-results-3](records/decisions/pdp-exit-codes-separate-gaps-from-results-3.md)
- acal-pdp reads x500Name by RFC 4514's string form only, rfc822Name as an RFC 5321 Mailbox, ipAddress and dnsName by C.2.3 and C.2.4; a value outside its syntax is a syntax error; x500Name-equal follows RFC 5280 7.1 with RFC 4518 preparation — superseded by [name-type-values-are-parsed-once-in-acal-rules](records/decisions/name-type-values-are-parsed-once-in-acal-rules.md)
- acal-pdp evaluates C.3.13's fn:matches with its own translator from the XPath 3.1 regex syntax to explicit code point sets, not the elementpath copy xacml-validator vendors; Unicode block escapes are a gap, checked before evaluation where the policy writes the pattern — superseded by [pdp-translates-xpath-regular-expressions-itself-2](records/decisions/pdp-translates-xpath-regular-expressions-itself-2.md)
- acal-evaluate exits 0 for any rendered decision, 3 when evaluation reached an unimplemented mandatory feature (a gap), 1 for a refused input, 2 for a tool error; unsupported optional features are not gaps — superseded by [pdp-exit-codes-separate-gaps-from-results-2](records/decisions/pdp-exit-codes-separate-gaps-from-results-2.md)
- The XACML 4.0 reader's for_validation mode keeps what the model rules still check; xacml-validator uses it, converters do not — superseded by [xacml-reader-has-a-validation-mode-2](records/decisions/xacml-reader-has-a-validation-mode-2.md)
- All eight packages carry one version; a release is a vX.Y.Z tag on main, made only after CI passes on the pushed commits, with release notes on GitHub; the first release is v0.3.0 — superseded by [packages-share-one-version-and-a-release-tag-2](records/decisions/packages-share-one-version-and-a-release-tag-2.md)
- XACML conversion is tested on three corpora fetched at pinned commits (AuthzForce's 3.0 tests, the OASIS 1.0/1.1 and 2.0 conformance tests), against expectations tables that justify every non-default outcome, with the 1.x and 2.0 suites, and the 2.0 suite and AuthzForce's 3.0 copies of it, as each other's oracles — superseded by [xacml-conversion-is-tested-against-the-conformance-corpora-3](records/decisions/xacml-conversion-is-tested-against-the-conformance-corpora-3.md)
- User-facing docs and CLI help lead with XACML 1.0-3.0 migration, conversion between the ACAL serializations and validation; ALFA and Cedar appear only as optional importers, marked alpha; further languages are being considered for the future — superseded by [docs-lead-with-xacml-migration-and-acal-2](records/decisions/docs-lead-with-xacml-migration-and-acal-2.md)
- An identifier a spoke supplies or a reader invents stays if valid (RFC 8141 syntax for urn:); otherwise attribute, policy, category and notice ids are qualified with a base, every issuer is encoded as an XML Name keeping a URL's scheme (scheme:// becomes scheme:), rewrites never land on an id in use or reach into data, others refused — superseded by [spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-5](records/decisions/spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-5.md)
- An identifier a spoke supplies or a reader invents stays if valid (RFC 8141 syntax for urn:); otherwise attribute, policy, category and notice ids are qualified with a base, every issuer is encoded as an XML Name, rewrites never land on an id in use or reach into data, others refused — superseded by [spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-4](records/decisions/spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-4.md)
- XACML 3.0 conversion is tested on AuthzForce's ~500 test policies, fetched at a pinned commit (never committed), against an expectations table that justifies every non-default outcome; cases refused by default because they change results are judged again with --accept-semantic-changes — superseded by [xacml-conversion-is-tested-against-the-conformance-corpora](records/decisions/xacml-conversion-is-tested-against-the-conformance-corpora.md)
- XACML conversion is tested on three corpora fetched at pinned commits (AuthzForce's 3.0 tests, the OASIS 1.0/1.1 and 2.0 conformance tests), against expectations tables that justify every non-default outcome, with the 1.x and 2.0 suites as each other's oracle — superseded by [xacml-conversion-is-tested-against-the-conformance-corpora-2](records/decisions/xacml-conversion-is-tested-against-the-conformance-corpora-2.md)
- XACML 1.0-3.0 identifiers convert by what the specs say: listed equivalents, XACML 3.0 replacements, redefined namesakes by tier with a note naming every use, legacy algorithms with a loss note, other standard operations refused, everything else kept — superseded by [xacml-identifiers-convert-by-the-spec-tables-3](records/decisions/xacml-identifiers-convert-by-the-spec-tables-3.md)
- XACML 2.0/3.0 requests convert to ACAL requests; values group by (AttributeId, DataType, Issuer); disagreeing IncludeInResult is a results-tier change; shared values follow the policies' rules; request attribute ids are written in full — superseded by [xacml-requests-convert-grouped-by-attribute-key-3](records/decisions/xacml-requests-convert-grouped-by-attribute-key-3.md)
- XACML constructs ACAL defines differently are tiered: error-case differences convert with a note, normal-evaluation differences are refused unless --accept-semantic-changes, --strict refuses both — superseded by [xacml-semantic-changes-are-tiered-2](records/decisions/xacml-semantic-changes-are-tiered-2.md)
- Conversion drops an XPath declaration that governs nothing, converts XPath 1.0 to 2.0 where every governed expression is in a location-path subset that means the same under stated preconditions, and fails otherwise; validation always fails an unsupported declaration — superseded by [xpath-declarations-are-judged-by-the-output-4](records/decisions/xpath-declarations-are-judged-by-the-output-4.md)
- Supplementary checks enforce typing and resolve short identifiers strictly; bag versus single value is decided from one function-signature table that the readers' bridging also uses — superseded by [expression-checks-come-from-one-function-signature-table](records/decisions/expression-checks-come-from-one-function-signature-table.md)
- A value changed so the output conforms is a content change, reported as kind, old and new, apart from the notes about how the source's meaning was carried across — superseded by [conversions-report-content-changes-apart-2](records/decisions/conversions-report-content-changes-apart-2.md)
- Supplementary checks resolve short identifiers strictly and check every expression's kind, data type and references from one function-signature table, which the readers also use — superseded by [expression-checks-come-from-one-function-signature-table-2](records/decisions/expression-checks-come-from-one-function-signature-table-2.md)
- Foreign readers bridge bags to single-value functions through one module; XACML 3.0 XPath functions handed a bag are lifted; the XACML 4.0 hub reader never bridges — superseded by [readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions-2](records/decisions/readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions-2.md)
- An identifier a spoke supplies or a reader invents stays if valid (RFC 8141 syntax for urn:); otherwise attribute, policy, category and notice ids are qualified with a base, issuers encoded as XML Names, others refused — superseded by [spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-3](records/decisions/spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-3.md)
- XACML 3.0 conversion is tested on AuthzForce's ~500 test policies, fetched at a pinned commit (never committed), against an expectations table that justifies every non-default outcome — superseded by [xacml-conversion-is-tested-against-the-authzforce-corpus-2](records/decisions/xacml-conversion-is-tested-against-the-authzforce-corpus-2.md)
- XACML 1.0-3.0 identifiers convert by what the specs say: listed equivalents, XACML 3.0 replacements, redefined namesakes with a note, legacy algorithms with a loss note, other standard operations refused, everything else kept — superseded by [xacml-identifiers-convert-by-the-spec-tables-2](records/decisions/xacml-identifiers-convert-by-the-spec-tables-2.md)
- The XACML 2.0/3.0 reader reorders the arguments of the 14 functions (and xpath-node-match) whose arguments ACAL swapped, on every route a function is applied by — superseded by [xacml-reader-reorders-functions-acal-swapped-2](records/decisions/xacml-reader-reorders-functions-acal-swapped-2.md)
- The XACML 2.0/3.0 reader reorders the arguments of the 14 functions (and xpath-node-match) whose arguments ACAL swapped, on every route; all-of-any and any-of-all exchange with their bags — superseded by [readers-reorder-the-functions-acal-swapped](records/decisions/readers-reorder-the-functions-acal-swapped.md)
- XACML 2.0/3.0 requests convert to ACAL requests; values group by (AttributeId, DataType, Issuer); shared values follow the policies' rules; request attribute ids are written in full — superseded by [xacml-requests-convert-grouped-by-attribute-key-2](records/decisions/xacml-requests-convert-grouped-by-attribute-key-2.md)
- Conversion drops an XPath declaration that governs nothing, converts XPath 1.0 to 2.0 where every governed expression means the same, and fails otherwise; validation always fails an unsupported declaration — superseded by [xpath-declarations-are-judged-by-the-output-3](records/decisions/xpath-declarations-are-judged-by-the-output-3.md)
- ALFA policy names become <policy-id-base><name> URIs, references alike; not a loss; anonymous rules are rule_<n> — superseded by [spoke-policy-ids-are-qualified-with-a-base](records/decisions/spoke-policy-ids-are-qualified-with-a-base.md)
- Readers of foreign languages bridge bags to single-value functions through one shared module; the XACML 4.0 hub reader never does — superseded by [readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions](records/decisions/readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions.md)
- The XACML 4.0 writer is driven by one element table, writes values with their types, and refuses what XACML 4.0 cannot hold — superseded by [xacml-4-writer-is-table-driven-and-lossless-2](records/decisions/xacml-4-writer-is-table-driven-and-lossless-2.md)
- The XACML reader writes each value in the document model so that it, with its parent's DataType, gives back the exact value and type — superseded by [readers-keep-every-value-type-2](records/decisions/readers-keep-every-value-type-2.md)
- Supplementary checks may enforce typing and resolve short identifiers strictly; written once, shared by every validator — superseded by [bag-checks-come-from-one-function-signature-table](records/decisions/bag-checks-come-from-one-function-signature-table.md)
- Validators check the published structure schema (JSON Schema or XSD 1.1), then the catalog; exit 2 means a constraint was not evaluated — superseded by [validators-check-schema-then-catalog-with-three-exit-codes-2](records/decisions/validators-check-schema-then-catalog-with-three-exit-codes-2.md)
- XACML 4.0 is validated in pure Python by vendored copies of xmlschema and elementpath, carrying one fix to elementpath — superseded by [xacml-validator-validates-xsd11-with-xmlschema-2](records/decisions/xacml-validator-validates-xsd11-with-xmlschema-2.md)
- An identifier a spoke supplies or a reader invents stays as it is if it is a valid URI (RFC 8141 syntax for urn:); otherwise it is modified. — superseded by [spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-2](records/decisions/spoke-identifiers-stay-if-valid-and-are-qualified-otherwise-2.md)
- Conversion drops an XPath version declaration that governs nothing and fails only when XPath is used with a version ACAL lacks; validation always fails such a declaration. — superseded by [xpath-declarations-are-judged-by-the-output-2](records/decisions/xpath-declarations-are-judged-by-the-output-2.md)
- A supplementary check that backs up a catalog rule yields to the catalog's own finding — superseded by [supplementary-checks-yield-to-overlapping-catalog-findings](records/decisions/supplementary-checks-yield-to-overlapping-catalog-findings.md)
- Validators run schema then catalog; exit 2 means a constraint was not evaluated — superseded by [validators-check-schema-then-catalog-with-three-exit-codes](records/decisions/validators-check-schema-then-catalog-with-three-exit-codes.md)
- Supplementary checks may enforce typing; validators resolve short identifiers strictly, per containing object — superseded by [validator-supplements-are-shared-model-rules](records/decisions/validator-supplements-are-shared-model-rules.md)
- bag-to-single-value-bridging-is-the-readers-job — superseded by [readers-of-foreign-languages-bridge-bags](records/decisions/readers-of-foreign-languages-bridge-bags.md)
- source-language-declarations-ride-document-metadata-not-shortidtype (July 2026) — superseded by [source-language-symbols-ride-document-metadata-in-the-tool-namespace](records/decisions/source-language-symbols-ride-document-metadata-in-the-tool-namespace.md)
- validator-supplements-cover-typing-not-just-structure — superseded by [validator-supplements-enforce-typing-and-resolve-short-identifiers](records/decisions/validator-supplements-enforce-typing-and-resolve-short-identifiers.md)
- xacml-writer-is-not-blocked — superseded by [xacml-4-writer-is-serialization-not-export](records/decisions/xacml-4-writer-is-serialization-not-export.md)
- constraint-coverage-always-surfaced — superseded by [constraint-coverage-is-always-reported](records/decisions/constraint-coverage-is-always-reported.md)
- diary-initialized — retired 2026-12-06: A scaffolding placeholder, not a decision; the diary has long since been populated.
- jacal-never-errors-datatype-constraints — retired 2026-12-06: CSD-02's JACAL schema admits a typed value in these positions, so the DataType-agreement rules fire; each now has an error fixture.
- per-language-tools-no-xml — superseded by [one-validator-per-serialization-sharing-model-code](records/decisions/one-validator-per-serialization-sharing-model-code.md)
- saxonche-for-xml-xsd11 — superseded by [xacml-validator-validates-xsd11-with-xmlschema](records/decisions/xacml-validator-validates-xsd11-with-xmlschema.md)
- schema-source-configurable — superseded by [validators-default-to-the-pinned-spec-release](records/decisions/validators-default-to-the-pinned-spec-release.md)
- xacml-converter-pure-python — superseded by [xacml-reading-and-validation-are-pure-python](records/decisions/xacml-reading-and-validation-are-pure-python.md)
- xacml-converter-yacal-target — retired 2026-12-11: xacml-converter is retired: acal-convert reads XACML 2.0, 3.0 and 4.0 through acal-core and writes YACAL or JACAL, which superseded it. It had fallen out of CI and the README, and carried a copy of a reader bug fixed in acal-core.
- patch-attributeselectortype-unevaluateditems (prior session) — retired 2026-12-06: No such patch exists in either validator; the validators use the published schemas unpatched (see validators-use-the-published-schemas-as-published).
- separate-tools-per-language (prior session) — superseded by [one-validator-per-serialization-sharing-model-code](records/decisions/one-validator-per-serialization-sharing-model-code.md)
- two-layer-two-exit-code-design (prior session) — superseded by [two-layer-validation-and-three-exit-codes](records/decisions/two-layer-validation-and-three-exit-codes.md)
