# Roadmap

Where the ACAL tools are going, and why. Near-term work is tracked as GitHub issues; this
file is the 30-second overview and the reasoning that issues are too small to hold.

The purpose of these tools is twofold: to **validate** every form of ACAL (XACML 4.0, JACAL,
YACAL), and to let policies written in **earlier versions of XACML** (1.0, 1.1, 2.0, 3.0)
**migrate** into ACAL, with every change of content or meaning the converter knows of reported.

## Shipped

| Tool | Status |
|---|---|
| `acal-validator` | `acal-validate`: one validate-only command for every ACAL serialization, detected by content; runs the matching validator with identical output and exit codes. |
| `xacml-validator` | XACML 4.0 (XML) validator: the XSD 1.1 schemas and assertions (pure Python, vendored xmlschema and elementpath with one fix), then the ACAL model rules from `acal-rules`. Same verdict and findings as YACAL and JACAL for the same policy. |
| `jacal-validator` | JACAL 1.0 (JSON) validator. |
| `yacal-validator` | YACAL 1.0 (YAML) validator. |
| `acal-rules` | The ACAL model rules shared by every validator (constraint catalog, short identifiers, supplementary checks). |
| `acal-convert` | Converts XACML 1.0, 1.1, 2.0 and 3.0 policies and requests into XACML 4.0, JACAL and YACAL, reporting every content change and every construct ACAL defines differently that it knows of, and refusing what has no ACAL equivalent. Conversion between the three ACAL serializations is lossless. |
| `acal-core` | The library behind it: readers for XACML 1.0–4.0, JACAL and YACAL; writers for XACML 4.0, JACAL and YACAL; the language registry; capability matrices. |
| `corpus/` | The OASIS conformance tests for XACML 1.0/1.1 and 2.0, and AuthzForce's XACML 3.0 tests, run through conversion and all three validators against tables of expected outcomes. |
| [`docs/guide/`](docs/guide/README.md) | User guide: setup, validation, migrating XACML, use cases. Its examples are tested; it is revised as the tools change. |
| [`docs/design/why-a-deterministic-converter.md`](docs/design/why-a-deterministic-converter.md) | Why conversion is done by explicit rules, not a model; what a conversion promises and what it does not yet show. |
| `acal-explain` | Optional: a plain-English description of a policy and of what its conversion changed, using a language model the user configures. |
| PDP API schema filters | For PEP implementers: cut the full XML and JSON schemas down to the request/response subset (jq, XSLT, and a Python alternative to the XSLT), tested against the current specification. |

## Next: every XACML 3.0 profile ACAL supports

ACAL incorporates or replaces several XACML 3.0 profiles. The converter reads XACML 3.0 core, the
XPath parts, the Multiple Decision Profile's identifiers and requests, and the Related and Nested
Entities Profile (quantified expressions, entity attribute designators and selectors) together
with `PolicyIssuer` and `MaxDelegationDepth`. What remains:

- **Hierarchical Resource Profile identifiers.** ACAL's Hierarchical Profile renames the XACML 3.0
  profile's identifiers (`xml-node-id`, `URI-node-id`, the `non-xml-node-req` ancestor
  attributes). They are listed in the profile's prose rather than its conformance tables, so
  the generated identifier map does not have them yet, and they pass through unchanged.
- **RBAC Profile values.** ACAL's RBAC Profile replaces the action value
  `urn:oasis:names:tc:xacml:2.0:actions:hasPrivilegesOfRole` with
  `urn:oasis:names:tc:acal:1.0:action:has-privileges-of-role`. It is a value, not an identifier,
  so converting it means rewriting matching values in policies and requests alike.
- **Data types the specifications do not define.** An XACML data type in the OASIS namespace that
  no specification defines (`urn:oasis:names:tc:xacml:2.0:data-type:dayTimeDuration`, for
  example) is kept as written, and the validator then rejects the output. It should be refused at
  conversion, naming the identifier.
- **Entity values.** ACAL defines entity values, but the CSD-02 YACAL and JACAL schemas give them
  no form, so entity-typed literals and request attributes are refused until the schemas do.

## Next: show that a converted policy decides as its source

Today the evidence that a conversion is right is validity, agreement between the three ACAL
serializations, and a complete report of every identified difference from the source. Nothing
yet shows that a converted policy *decides* as its source. That needs:

- **an ACAL policy decision point**: an evaluator for ACAL policies and requests, following the
  specification's evaluation rules (combining algorithms, Indeterminate handling, notices,
  references);
- **a decision harness** that runs each source policy under an XACML PDP and its conversion under
  the ACAL one, against requests converted with the same content changes, and compares
  decisions, notices (obligations and advice), returned attributes and status. It must exercise
  missing attributes, type errors, Indeterminate children, conflicting effects and reference
  failures, not only ordinary requests, and record the mapping and context each comparison used.

A pass shows agreement on the requests run, not equivalence in general. The OASIS suites'
expected responses, written independently of this project, are the first oracle to use. With
it, "every difference the converter knows of is reported" becomes "the decisions were shown
to match on the requests run, except where reported".

## Next: an explicit acceptance step, and notes about the policy itself

- **Accepting a change of meaning explicitly.** A conversion whose differences can change a
  decision only where something evaluates to Indeterminate converts by default, with notes, and
  succeeds like an exact one. Automation
  has to read the report to tell them apart. A gate is planned: such a conversion marked
  machine-readably as "converted with differences, not accepted" until the user accepts them,
  first with a flag and then as recorded decisions.
- **Notes about this policy, not only the specification.** A note says that ACAL's combining
  algorithm "can differ where a child evaluates to Indeterminate"; it does not say whether any
  child of *this* policy can. A deterministic analysis of which rules can reach each difference
  would say so.

## Later: decisions as data (acal-decisions + acal-web)

**Tracking: [#13](https://github.com/acal-community/tools/issues/13)**

Conversion involves judgment calls a user may answer differently: the base for identifiers XACML
allowed to be relative, the XPath 1.0 upgrade on untyped content, accepting the error-case
differences above. Expressed as CLI flags these do not scale, and leave no record of what was
chosen.

They are captured as **data** instead, in the `decisions:` block of each dialect's capability
matrix, and consumed three ways from one definition:

- **`acal-convert --profile p.yaml`**: replay saved answers, reproducibly
- **`acal-convert --interactive`**: prompt for whatever is unanswered
- **`acal-web`**: render a form; download and re-upload the profile

The durable artifact is the **decision profile**: an organization answers once, replays
everywhere, and can later answer *"why was this policy converted this way?"*.

**Shape:** a new `acal-decisions` library (registry, profile schema, two-phase `plan()` /
`execute()`), then `acal-web` (FastAPI + Jinja2 + HTMX) as a thin skin over it. Stateless:
policies and profiles are uploaded and downloaded, never stored.

## Long-term

### Provenance as a spec extension

**Tracking: [#12](https://github.com/acal-community/tools/issues/12)**

`load_with_report()` returns fidelity information *beside* the document rather than inside it,
because the ACAL schemas forbid extra properties in places; a provenance key would make
`acal-convert` emit documents that fail our own validators. So fidelity does not survive a
convert-then-explain pipeline across process boundaries. Fixing that properly means proposing a
provenance extension point to the ACAL specification. `--provenance` already stamps a proposed
`Metadata` property, validated against the proposal in `docs/proposals/metadata/`.

## Other policy languages: alpha importers, and further languages being considered

These tools are about the XACML family and ACAL. Importers for languages from outside it are
optional additions that the core does not depend on.

- **ALFA and Cedar** have optional importers in `acal-core`
  ([`readers/alfa.py`](acal-core/src/acal_core/readers/alfa.py),
  [`readers/cedar.py`](acal-core/src/acal_core/readers/cedar.py)), separate from the core and
  tested on their own. They are **alpha**: they are tested, but they rest on many decisions
  about how those languages map to ACAL that implementers of those languages may not accept, and
  they need further discovery before they count as supported; the next step is discovery with
  people who
  implement those languages.
- **AWS IAM** policies and **Rego / OPA** have been looked at, not started
  ([#11](https://github.com/acal-community/tools/issues/11) for Rego). A Rego module is a
  program, not a document: `allow` is computed, not declared, so any reader would have to define
  a recognized subset and reject the rest.
- **Export** from ACAL into other languages
  ([#10](https://github.com/acal-community/tools/issues/10)) is the reverse problem: deciding
  what a less expressive language cannot hold. Writing XACML 4.0 is not export; it is one of
  ACAL's own serializations.

The capability matrices in [`acal-core/capabilities/`](acal-core/capabilities/) record, for each
foreign dialect, which ACAL features it can express; they are what any such work would build
on.
