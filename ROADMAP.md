# Roadmap

Where the ACAL tools are going, and why. Near-term work is tracked as GitHub issues; this
file is the 30-second overview and the reasoning that issues are too small to hold.

## Shipped

| Tool | Status |
|---|---|
| `acal-rules` | The ACAL model rules shared by every validator (constraint catalog, short identifiers, supplementary checks). |
| `yacal-validator` | YACAL v1.0 (YAML) validator. Gold-standard: no known coverage gaps. |
| `jacal-validator` | JACAL v1.0 (JSON) validator. |
| `xacml-validator` | XACML 4.0 (XML) validator: the XSD 1.1 schemas and assertions (pure Python, vendored xmlschema and elementpath with one fix), then the ACAL model rules from `acal-rules`. Same verdict and findings as YACAL and JACAL for the same policy. |
| `acal-validator` | `acal-validate`: one validate-only command for every serialization, detected by content; runs the matching validator with identical output and exit codes. |
| `acal-core` | Shared library: readers (XACML, YACAL, JACAL, ALFA), writers (YACAL, JACAL), language registry, capability matrices. |
| `acal-convert` | CLI over `acal-core`. Converts any readable source language to YACAL, JACAL or XACML 4.0. Conversion between the three hub serializations is lossless in every direction. |
| `acal-explain` | Plain-English explanation of any readable source language, with import-fidelity reporting. |

## Next: user documentation for the first release

Short, task-first documentation a new user can follow without reading the code or the spec. A
first version is in [`docs/guide/`](docs/guide/README.md), with its examples tested by the
converter's suite; it is to be revised as the conversion logic is finalized. It covers, with a
copy-paste command and what its output means for each:

1. **Set up locally**: what is needed (Python version, the conda/pip route, which packages to
   install) and how to check the install worked.
2. **Validate an ACAL policy**: `acal-validate FILE` for XACML 4.0, JACAL 1.0 and YACAL 1.0. The
   serialization is detected from the file's content (XML, JSON and YAML differ structurally),
   with `--format` and the per-serialization commands (`xacml-validate`, `jacal-validate`,
   `yacal-validate`) for when you want to name it. How to read the result: PASS, FAIL and
   INCOMPLETE, and the exit codes.
3. **Convert XACML 2.0/3.0 to XACML 4.0.**
4. **Convert XACML 2.0/3.0 to JACAL 1.0.**
5. **Convert XACML 2.0/3.0 to YACAL 1.0.**
   For 3 to 5: the notes and content changes a conversion reports and what a submitter must do
   about each, what is refused and why, and `--strict` and `--accept-semantic-changes`.
6. **Use cases**: end-to-end walk-throughs that combine 3 to 5 with conversion between the hub
   serializations (XACML 4.0 ↔ JACAL 1.0 ↔ YACAL 1.0, lossless in every direction), for example
   converting a legacy XACML 3.0 policy to YACAL for editing, then to XACML 4.0 for a PDP, then
   validating each.

The pages should say that conversion **from** other policy languages (ALFA, Cedar and those
below) into ACAL is work in progress.

## Next: why this is a deterministic tool (the last step of the first release)

The rationale for building a deterministic converter instead of a model-based one is currently
several working assessments, side by side in [`diary/docs/rationale/`](diary/docs/rationale/).
The last step of the first release reviews them all with a red-team pass by models from other
labs, then aggregates, refines and summarizes them into one tracked document. That document
explains why the tool exists and why conversion is not simply "model based": the differences
between XACML and ACAL form a closed, specified set; each is converted exactly, converted and
reported, or refused, never silently; and a model's place is explaining the change report, not
writing the policy.

## Next: an ACAL PDP and a decision harness

Today the evidence that a conversion is right is validity, agreement between the three hub
serializations, and a complete report of every difference from the source. Nothing yet shows that
a converted policy *decides* as its source. That needs:

- **an ACAL PDP**: an evaluator for ACAL policies and requests, following the specification's
  evaluation rules (combining algorithms, Indeterminate handling, notices, references);
- **a decision harness** that runs the source policy under an XACML 3.0 PDP and the converted policy
  under the ACAL PDP against the same requests, and compares decisions, obligations and advice. It
  must exercise the hard paths as well as the successful ones: missing attributes, type errors,
  conflicting effects, Indeterminate children, notices, and reference failures.

With it, "every difference is reported" becomes "the decisions were shown to match, except where
reported". It also measures the error-case differences of the redefined combining algorithms
instead of only describing them, and gives the corpus a real verdict per request.

## Next: more imports

The strategy is **import first, export later**. Import is well-understood and each new
language is largely independent work. Export is a single hard problem that gets easier the
more languages we have audited, because each import forces us to write down that language's
capability matrix — and the matrices *are* the export tool's specification.

Order is chosen by how cleanly a language imports, not by popularity:

1. **Cedar (AWS)** — next up. Structured, typed, deliberately simple. Gap analysis already
   drafted in [`acal-core/docs/policy-language-expressiveness.md`](acal-core/docs/policy-language-expressiveness.md).
2. **AWS IAM JSON** — plain JSON, zero parser risk, enormous install base. Gap analysis drafted.
3. **Rego / OPA** — deferred, deliberately. See below.

Each lands via `/import-model <LANGUAGE>` on its own branch.

## Next: interactive conversion (acal-decisions + acal-web)

**Tracking: [#13](https://github.com/acal-community/tools/issues/13)**

Conversion involves real judgment calls — reproduce Cedar's fail-open on missing attributes or
harden it? accept a fixed-point→float datatype mapping that can flip a comparison? — and
expressing them as CLI flags does not scale past one language.

They are captured as **data** instead, in the `decisions:` block of each dialect's capability
matrix, and consumed three ways from one definition:

- **`acal-convert --profile p.yaml`** — replay saved answers, reproducibly
- **`acal-convert --interactive`** — prompt for whatever is unanswered
- **`acal-web`** — render a form; download and re-upload the profile

The durable artifact is the **decision profile**: an org answers once, replays everywhere, and
can later answer *"why was this policy converted this way?"* — provenance that matters more
than convenience in access control.

**Shape:** a new `acal-decisions` library (registry, profile schema, two-phase
`plan()` / `execute()`), then `acal-web` (FastAPI + Jinja2 + HTMX) as a thin skin over it. The
web form's POST endpoint *is* the batch API, so batch falls out for free. Stateless: policies
and profiles are uploaded/downloaded, never stored — a server that never holds your
authorization rules cannot leak them.

Grows later into a policy editor, and into batch conversion via API.

Starts after Cedar, so the abstraction is drawn from a real corpus (Cedar + ALFA + XACML)
rather than from one example.

## Long-term

### ACAL export (`acal-export`)

**Tracking: [#10](https://github.com/acal-community/tools/issues/10)**

Every **foreign** language is input-only: ACAL is a superset of the languages we read, so
emitting a policy *into* one of them means deciding what to discard — and discarding
access-control semantics silently is dangerous.

This is about *foreign* targets only. Writing XACML 4.0 is serialization, not export (see
above), and does not belong here.

Export becomes tractable once each language has a capability matrix in
[`acal-core/capabilities/`](acal-core/capabilities/) declaring which ACAL features it can and
cannot express. The export tool's core loop is then: check the document against the target's
matrix, refuse (or explicitly downgrade, under a flag) anything the target cannot hold, and
emit the rest.

`acal-explain` already previews this — it reports which ACAL features in a document the
source language could not express. That reporting path is the same one export will gate on.

This is complex and nuanced work. It is not started, and it should not start until at least
Cedar and IAM have matrices, so the design is drawn from three examples rather than one.

### Rego / OPA import

**Tracking: [#11](https://github.com/acal-community/tools/issues/11)**

Rego is the most-requested language and the least suited to a structural import. It is
Turing-complete, and a Rego module is a **program, not a document**: `allow` is *computed*,
not declared. There is no `PolicyId`, no `Version`, no combining algorithm to recover.

A Rego reader would therefore have to define and enforce a recognized **subset** of the
language, and reject anything outside it. That subset boundary is the entire design problem,
and it is a different kind of problem from every import done so far. It is parked here rather
than dropped: the demand is real.

### Provenance as a spec extension

**Tracking: [#12](https://github.com/acal-community/tools/issues/12)**

`load_with_report()` deliberately returns fidelity information *beside* the document rather
than inside it, because the ACAL schemas set `additionalProperties` / `unevaluatedProperties`
to false in places — a provenance key would make `acal-convert` emit documents that fail our
own validators.

The consequence is that fidelity does not survive a convert-then-explain pipeline across
process boundaries. Fixing that properly means proposing a provenance extension point to the
ACAL spec, not working around the schema.
