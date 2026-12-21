# acal-pdp

`acal-evaluate`: an ACAL 1.0 policy decision point. It evaluates one request against one policy
or bundle and prints the ACAL Response, following the published ACAL Core specification
(CSD-02, tag `v1.0-csd02`). It is built and tested from that text alone.

**Status: first increment.** It decides with every combining algorithm, rules, policies, policy
references, variables, shared variables, attribute designators, notices and status codes. It
implements part of Annex C (listed below). Anything it reaches but does not implement yet is
reported as a **gap**, never passed off as a result the specification defines.

```bash
pip install -e ./acal-rules ./acal-core ./yacal-validator ./jacal-validator ./xacml-validator \
            ./acal-validator ./acal-pdp
acal-evaluate request.json policy.yaml
```

## Interface

```
acal-evaluate REQUEST POLICY [--include FILE]... [options]
```

- `REQUEST` is an ACAL Request. `POLICY` is a Policy or a Bundle.
- Each file is **XACML 4.0, JACAL or YACAL**, recognised by its content through the language
  registry, not by its extension. XACML 1.0 to 3.0, ALFA and Cedar are refused: convert them
  with `acal-convert` first.
- A lone Policy is evaluated as the bundle holding it, with an entry point that references it
  (Section 8.15).
- `--include` adds policies, bundles, shared variable definitions or short identifier sets to
  the set the PDP holds.
- Every input is validated first, by the same validator `acal-validate` would run.
- **Nothing is written beside the inputs.** The specification files (schemas, the constraint
  catalog, the predefined short identifier sets) come from the validators' schema store. That
  is a local checkout, read in place, or the published repository at the pinned release, which
  the validators cache under `~/.cache/<validator>/schemas`.

| Option | Default | Meaning |
|---|---|---|
| `--entry POLICY-ID` | the Bundle's `PolicyReference` | The policy the entry point references (most recent version). A Bundle with no `PolicyReference` is NotApplicable for every request (Section 7.48). |
| `--spec-source PATH\|URL` | `acal-validator.toml`, or the pinned release | Where the specification files come from. |
| `--no-validate` | validate | Evaluate without validating first. |
| `--invalid refuse\|indeterminate` | `refuse` | An input that fails validation: refuse it (exit 1), or answer as Section 8.17.2 does (R1). |
| `--indeterminate-status determining\|first` | `determining` | Which child's status an Indeterminate deny- or permit-overrides result carries (R3). |
| `--integer-interval unbounded\|int64` | `unbounded` | The supported integer interval (Annex C.2.6). |
| `--refuse-out-of-interval-requests` | off | Refuse, before evaluation, a request holding an integer outside the interval. |
| `--implicit-timezone TZ` | `Z` | The implicit timezone (Annex C.2). |
| `--now DATETIME` | the clock | The date and time of the request (Section 8.4.6), for reproducible runs. |
| `--no-missing-detail` | detail on | Leave `MissingAttributeDetail` out of a missing-attribute status. |
| `--unsupported-function ID` | none | Treat an implemented optional function as unsupported (repeatable). |
| `--trace` | off | Print each rule's and policy's value, extended Indeterminate included, to stderr. |
| `--compact` | off | Print the JSON on one line. |

### Output

Standard output is one JSON object with two members:

```json
{
  "Response": { "Result": [ { "Decision": "Permit", "Status": { "StatusCode": { "Value": "urn:oasis:names:tc:acal:1.0:status:ok" } } } ] },
  "evaluator": {
    "format": 1,
    "tool": "acal-evaluate",
    "version": "0.4.0.dev0",
    "configuration": { "...": "every setting above, as used" },
    "specification": "where the specification files came from",
    "inputs": { "request": { "file": "...", "format": "jacal", "validation": { "state": "valid", "issues": [] } },
                "policy": { "...": "..." }, "include": [] },
    "gaps": [],
    "unsupported": [],
    "refused": null,
    "notes": []
  }
}
```

- **`Response`** is an ACAL `ResponseType` (Sections 7.38 to 7.45) in its JACAL form: a valid
  JACAL Response document once wrapped as `{"Response": ...}` (the tests check this with
  `jacal-validator`). Its shape is the specification's.
  - It has one `Result`: its `Decision`; its `Status` (`ok` for a definite decision; for
    Indeterminate the status code, a `StatusMessage`, and for a missing attribute the
    `MissingAttributeDetail`); the `Notice`s of a Permit or Deny; and the `ResultEntity` of
    attributes the request marks `IncludeInResult`.
  - Identifiers are absolute URIs.
  - An extended Indeterminate is returned as `Indeterminate` (Section 8.10).
- **`evaluator`** is this tool's own record. `format` changes only when a field is removed or
  changes meaning.
  - `gaps`: the mandatory functions this evaluation reached that are not implemented yet.
  - `unsupported`: the optional object types and functions it reached, which the
    specification lets an implementation leave unsupported.
  - `refused`: why an input was not evaluated.
  - `notes`: refusal of a request under Annex C.2.6, a bundle with no entry point, an exhausted
    stack.
  - `validation.state` is `valid`, `invalid`, `incomplete` or `not-run`.
- When no Response is rendered (exit 1 or 2), `Response` is `null`, and `refused` or `error`
  says why.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | A Response was rendered: any Decision, Indeterminate included. |
| 3 | A Response was rendered, but the evaluation reached a mandatory feature this evaluator does not implement yet. `gaps` names it, and the Decision is the one the specification gives for an unsupported function (Indeterminate, processing-error, Section 8.17.1). |
| 1 | An input was refused: it is not XACML 4.0, JACAL or YACAL, cannot be read, or fails validation (with the default `--invalid refuse`). |
| 2 | Tool error: a file or the specification files could not be read. |

## What is implemented

| Specification | |
|---|---|
| Annex E, Sections 8.10, E.1 | All seven combining algorithms, with the extended Indeterminate. |
| Sections 8.7, 8.9, 8.11, 8.12 | Target, Condition, the rule and policy truth tables. |
| Sections 7.10, 7.11, 7.48, 8.13, 8.15 | Bundles, policy references with version matching, parameters (positional, named, defaults), circular references. |
| Sections 7.13, 7.14, 7.26, 8.8 | Variables and shared variables, parameterized, evaluated once, with circular references detected. |
| Sections 7.18 to 7.20, 8.4 | Attribute designators and entity attribute designators, Issuer matching, MustBePresent, environment attributes (8.4.6). |
| Section 8.16 | Notices, and their effect on a rule's or policy's value. |
| Sections 8.17, 7.42 to 7.45, Annex D.8 | Status codes, missing-attribute detail. |
| Annex C.2 | All sixteen data types and entity values are read; `x500Name`, `ipAddress` and `dnsName` are kept as lexical values. |
| Annex C.3 | C.3.1 equality (not `x500Name-equal`), C.3.2 arithmetic, C.3.3 and C.3.4 conversions, C.3.5 logical, C.3.6 and C.3.8 comparisons, C.3.10 bag and C.3.11 set functions (not those of `x500Name`), and the optional `is-empty` and `is-not-empty`. |

**Not implemented yet (gaps, exit 3):**
- the other mandatory functions: C.3.7 date and time arithmetic, C.3.9 string functions,
  C.3.12 higher-order bag functions, C.3.13 regular expressions, C.3.15 `x500Name-match` and
  `rfc822Name-match`;
- `x500Name-equal`, which the `x500Name` bag and set functions need.

**Optional, not supported** (Section 8.17.1: syntax-error for an object type, processing-error
for a function):
- attribute selectors and entity attribute selectors (the XPath and JSONPath Profiles), and
  the `xpathExpression` data type;
- quantified expressions;
- `PolicyIssuer` (the administration profile);
- the Multiple Decision Profile;
- the aggregate functions of C.3.14;
- `access-permitted`.

## Implementation-defined conditions (Annex C.2.6)

- **Supported integer interval:** all integers by default; −2⁶³ to 2⁶³−1 with
  `--integer-interval int64`. No integer limit applies other than memory.
- **Input acceptance limits:** none on integers.
  - JSON and YAML nesting deeper than the parser can follow refuses the input (exit 1).
  - A stack depth reached during evaluation is exhaustion of an execution resource: the
    decision is Indeterminate with processing-error.
- **Out-of-interval integers in a request** are evaluated, not refused, unless
  `--refuse-out-of-interval-requests`. With it, the request is refused before evaluation:
  Indeterminate, processing-error, with a note.
- **A policy holding an out-of-interval integer literal** is loaded, not refused, and is
  Indeterminate with processing-error whenever it is evaluated.

## Readings

Where the text leaves a choice open, this evaluator takes one reading, named here and in the
code at the place it applies.

1. **R1 Invalid input.** An input that fails validation is refused by default.
   - With `--invalid indeterminate`, the decision is Indeterminate (Section 8.17.2).
   - The status is processing-error if every error is a static type error (by the validator's
     rule identifier), and syntax-error otherwise. A DataType stated on a literal that differs
     from the type its position expects (Section 7.15 rule 3) is a static type error in every
     serialization; a value written in a form its data type does not have is a syntax error.
   - A value outside its data type's lexical space, or a form XACML 4.0 forbids, that the XML
     reader stops at is invalid syntax too, so the answer is the same in all three
     serializations, with or without `--no-validate`.
2. **R2 Incomplete validation** (a check the validator could not run) does not stop evaluation.
   It is recorded in `evaluator.inputs`.
3. **R3 Status of a combined Indeterminate.** Annex E does not say which child's status a
   deny-overrides or permit-overrides Indeterminate carries.
   - `determining` (the default): the first child, in document order, whose extended value
     produces the result.
   - `first`: the first Indeterminate child.
   - first-applicable carries the status of the child that stopped it (E.8).
4. **R4 Order.** Children are evaluated in document order, which every algorithm allows.
   - Each algorithm stops where its pseudo-code returns.
   - Notices come from the evaluated children whose value is the result (Section 8.16).
5. **R5 Missing-attribute detail** accompanies the status it came from: the designator that
   raised that missing-attribute status.
   - It never lists an attribute the request supplies, matched by category, identifier and data
     type (Section 8.17.3).
6. **R6 Integers out of the interval**, as above. A bag that a designator matches and that
   holds an out-of-interval integer makes that designator Indeterminate with processing-error.
7. **R7 Environment attributes** are taken from the clock once per request, unless `--now`.
   The supplied value is used only when the request has no such attribute of that data type.
8. **R8 Delegation.** `PolicyIssuer` is an unsupported object type (syntax-error).
   `MaxDelegationDepth` is ignored: it limits delegation, which this evaluator does not do.
9. **R9 XACML 4.0** is read in the reader's validation mode, which keeps what typing needs:
   untyped parameter arguments and entity values.
10. **R10 Short identifiers** are evaluated in their own document's scope (Section 8.3). The
    Response uses absolute URIs only (Section 8.19).
11. **R11 Unsupported and not yet implemented**, as listed above.
12. **R12 Implicit timezone** is `Z` unless configured (Annex C.2 leaves it to the PDP).
13. **R13 Normalization.**
    - String and anyURI comparisons, and Issuer matching, behave as if both strings were NFC
      (Section 8.1.1).
    - Identifiers are compared codepoint by codepoint without normalization (Section 8.18).
14. **R14 Request errors.**
    - `MultiRequests` is Indeterminate with processing-error: Section 7.40 requires
      Indeterminate and gives no status code.
    - `CombinedDecision: true` is processing-error (7.33).
    - A repeated category is syntax-error (7.33).
15. **R15 What "contains" covers** (Section 8.17.1, Annex C.2.6).
    - A policy is checked for unsupported object types and functions, gaps and out-of-interval
      integer literals in its own content, before it is evaluated. A nested policy is checked
      when it is evaluated.
    - A policy that fails the check is Indeterminate{DP}: nothing is known of what it could have
      been.
16. **R16 `PolicyDefaults` and `RequestDefaults` are ignored.** They are read only by selectors,
    which are unsupported.
17. **R17 Entry point.** A lone Policy is the bundle holding it, with its entry point; a Bundle
    without `PolicyReference` is NotApplicable (7.48) unless `--entry`.
18. **R18 References resolve among the documents given.** The evaluator does not retrieve a
    policy from a URL (the MAY of Section 8.13).
19. **R19 A parameter's default value** is evaluated outside any policy's variables.
20. **R20 Extended values from errors.**
    - An Indeterminate notice makes its rule or policy Indeterminate{P} for Permit and
      Indeterminate{D} for Deny.
    - An Indeterminate Target with an Indeterminate combining value carries the Target's status.
21. **R21 A native JSON or YAML integer literal** is checked against the interval as an integer,
    even where the context would make it a double.

## Tests

`pytest -q acal-pdp` (the interface tests need the specification checkout at `v1.0-csd02`:
`../xacml-spec`, or `ACAL_SPEC_DIR`). The tests are written from the text, one file per area:
`test_combining.py` (Annex E), `test_policy.py` (8.7 to 8.12), `test_references.py` (7.6 to 7.14,
7.26, 8.8, 8.13), `test_attributes.py` (7.18 to 7.20, 8.4, 8.17.3), `test_notices.py` (8.16),
`test_status.py` (8.17, D.8, C.2.6), `test_functions.py` (C.3, 8.6), `test_values.py` (7.15,
C.2), `test_cli.py` (the interface).

[`corpus/test_decisions.py`](../corpus/test_decisions.py) is the independent check. It converts
the OASIS XACML 1.x and 2.0 conformance suites and AuthzForce's XACML 3.0 tests, writes each in
the three serializations, evaluates them through the command's own loader, and compares each
Decision with the suite's own expected response. Every difference must be either an
Indeterminate from a gap or unsupported feature, or listed with its reason. Only the Decision is
compared, not the status, notices or returned attributes.
