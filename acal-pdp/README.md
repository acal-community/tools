# acal-pdp

`acal-evaluate`: an ACAL 1.0 policy decision point. It evaluates one request against one policy
or bundle and prints the ACAL Response, following the published ACAL Core specification
(CSD-02, tag `v1.0-csd02`). It is built and tested from that text alone.

**Status: second increment.** It decides with every combining algorithm, rules, policies, policy
references, variables, shared variables, attribute designators, notices and status codes, and
every function of Annex C.3 but the optional `access-permitted`. Anything it reaches but does not
implement yet is reported as a **gap**, never passed off as a result the specification defines.

It needs Python 3.15, whose Unicode database (17.0) is the version it evaluates with (R26); the
other tools run on Python 3.11 and later.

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
| 3 | A Response was rendered, but the evaluation reached a mandatory feature this evaluator does not implement yet. `gaps` names it. A gap in a policy's own content makes that policy Indeterminate with processing-error, as Section 8.17.1 treats an unsupported function; one reached only during evaluation (in a shared variable definition held outside the policy) is the Indeterminate of the expression that reached it, so the Decision may be any. |
| 1 | An input was refused: it is not XACML 4.0, JACAL or YACAL, cannot be read, or fails validation (with the default `--invalid refuse`). |
| 2 | Tool error: a file or the specification files could not be read, or this Python's Unicode database is not the version acal-pdp evaluates with (R26). |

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
| Annex C.2 | All sixteen data types and entity values are read. The twelve XML Schema types by their XS 1.1 lexical mappings; `x500Name` by RFC 4514 Section 3, `rfc822Name` as an RFC 5321 Mailbox, `ipAddress` and `dnsName` by the syntax of C.2.3 and C.2.4, with the parsers the validators use (`acal_rules.names`). A value outside its lexical space is a syntax error. |
| Annex C.3.1 to C.3.6, C.3.8 | Equality (with `x500Name-equal` by RFC 5280 Section 7.1 and RFC 4518), arithmetic, conversions, logical functions, comparisons. |
| Annex C.3.7 | Date and time arithmetic by XML Schema 1.1 Appendix E.3.3: months added and the day pinned to the month's end, then seconds carried; the time zone kept. |
| Annex C.3.9 | String functions: concatenation; every conversion to string in the XS 1.1 canonical form (the original string for the four name types) and from string by the data type's lexical mapping; starts-with, ends-with, contains and substring. |
| Annex C.3.10, C.3.11 | Bag and set functions, for every data type, `x500Name` included. |
| Annex C.3.12, Section 7.16 | Higher-order bag functions; the arguments after the function take their data types from its parameters. |
| Annex C.3.13 | Regular expressions: `fn:matches` of XPath and XQuery Functions 3.1 with no flags, in its own syntax, translated to code point sets (not Python's or ECMA-262's meaning of `\s`, `\w`, `.` or `$`). Block escapes (`\p{IsBasicLatin}`, `\P{IsBasicLatin}`) name the blocks of Unicode 17.0 (R26, R41). |
| Annex C.3.14 (optional) | The aggregate functions. Each can be declared unsupported with `--unsupported-function`. |
| Annex C.3.15 | `x500Name-match` and `rfc822Name-match`. |
| Optional | `is-empty` and `is-not-empty`. |

**Optional, not supported** (Section 8.17.1: syntax-error for an object type, processing-error
for a function):
- attribute selectors and entity attribute selectors (the XPath and JSONPath Profiles), and
  the `xpathExpression` data type;
- quantified expressions;
- `PolicyIssuer` (the administration profile);
- the Multiple Decision Profile;
- `access-permitted`.

## Implementation-defined conditions (Annex C.2.6)

- **Supported integer interval:** all integers by default; −2⁶³ to 2⁶³−1 with
  `--integer-interval int64`. No integer limit applies other than memory.
- **Input acceptance limits:** none on integers.
  - Nesting deeper than the parser, or the evaluator's reading of the document, can follow
    refuses the input (exit 1).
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
     serialization. So is a native JSON or YAML literal (boolean, integer, float) at an
     argument whose type is another: it keeps its fixed data type (7.15 rule 2(b), 7.16). A
     string written where the type has a native form (`"5"` for an integer), or a value in a
     form its data type does not have, is a syntax error.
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
13. **R13 Normalization.** Section 8.1.1: each normalization-sensitive operation behaves as if
    it normalized its input strings to NFC. An operation is sensitive if its output depends on
    its inputs' normalization (a textual output only if it stays different when normalized).
    - Sensitive, so their string inputs are taken in NFC: string and anyURI equality,
      `string-equal-ignore-case` (NFC, then lower case, then string-equal), the string
      orderings and `string-minimum`/`-maximum`, starts-with, ends-with and contains (R22),
      substring (R23), the `*-from-string` conversions (R40), the string and anyURI bag and set
      functions (by string-equal), every `*-regexp-match` (both the subject and the
      expression), the pattern of `rfc822Name-match`, and Issuer matching.
    - Not sensitive, so left as written: `string-normalize-space` (NFC neither creates nor
      removes XML white space), `string-concatenate` (the NFC of a concatenation of NFC strings
      is the NFC of their concatenation), the `string-from-*` conversions (the original string, or
      a canonical form in ASCII), `rfc822Name-equal` (ASCII by RFC 5321), and `x500Name-equal`
      and `x500Name-match` (RFC 4518 already applies NFKC). `string-normalize-to-lower-case`
      takes NFC input, for agreement with ignore-case.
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
22. **R22 starts-with, ends-with and contains** test "as defined for string-equal", which
    behaves as if both strings were NFC (Section 8.1.1, R13): both strings are taken in NFC
    first. (The NFC of a prefix need not be a prefix of the NFC of the whole.)
23. **R23 Substring positions** count characters (code points) in the input taken in NFC, and
    the result is part of that form: the first character of `e` + U+0301 + `x` is U+00E9
    (Section 8.1.1, R13).
24. **R24 An invalid regular expression** (XF 3.1 err:FORX0002) is an operational error of the
    function: processing-error.
25. **R25 Canonical double.** XS 1.1 3.3.5.2 gives doubleCanonicalMap as one mapping that does not
    produce unnecessarily long forms and permits others; the digits used are the shortest that
    convert back to the same double, in its scientific form (`1.5E2`, `0.0E0`, `-0.0E0`).
26. **R26 One Unicode version, 17.0.** Core 8.1.2 makes the version implementation-defined and
    recommends the latest. Every Unicode property the evaluator uses comes from Unicode 17.0:
    NFC (Section 8.1.1), case mapping (`string-normalize-to-lower-case`), the categories of
    regular expressions (`\p{..}`, `\d`, `\w`) from Python 3.15's `unicodedata`, and block names
    from a table generated from Unicode 17.0's Blocks.txt (R41). acal-pdp refuses to run (exit 2)
    on a Python whose `unicodedata` is another version, so the two cannot drift apart. The version
    is reported with every result, as `unicode-version` in the configuration. (The RFC 4518
    preparation of x500Name values uses Unicode 3.2, which that RFC fixes.)
27. **R27 `\i` and `\c`** are XML 1.0 (Fifth Edition) NameStartChar and NameChar.
28. **R28 `dateTime-subtract-*` and `date-subtract-*` with a zero duration** return the first
    argument itself, as the text says, including its lexical form.
29. **R29 A multi-valued RDN** matches as a set of naming attributes (RFC 5280 Section 7.1: "for
    each naming attribute in RDN1 there is a matching naming attribute in RDN2"). C.3.1 step 2
    re-orders them by their DER encodings to pair them, an encoding an RFC 4514 string does not
    fix; pairing in that order can fail where the sets match.
30. **R30 x500Name syntax** is RFC 4514's string form only. Its Section 3 "MAY recognize other
    DN string representations" is not taken up: no spaces before a name or around separators.
31. **R31 x500Name values.** A string value is compared after the RFC 4518 caseIgnoreMatch
    preparation RFC 5280 7.1 requires, for every attribute type. A `#`-hex value holding a
    UTF8String, PrintableString, IA5String, BMPString or UniversalString is compared as that
    string; any other `#`-hex value by its octets. A descriptor RFC 4514 lists is the same type
    as its OID; other descriptors compare without regard to case.
32. **R32 A preparation that fails** (RFC 4518: "the assertion ... evaluate[s] to Undefined",
    for a prohibited character) makes the attributes not match.
33. **R33 rfc822Name syntax** is the Mailbox of RFC 5321 Section 4.1.2 (with 4.1.3's address
    literals). The length limits of 4.5.3.1 are not part of it.
34. **R34 `rfc822Name-match` with a leading "."** matches the domain itself and its subdomains,
    as the text's examples do (".east.sun.com" matches "Anderson@east.sun.com").
35. **R35 An `rfc822Name-match` pattern** holding "@" that is not a Mailbox matches nothing.
36. **R36 `x500Name-match` with the empty name** as its second argument is true: the empty
    sequence is a terminal sequence of every name.
37. **R37 An aggregate of an empty bag with no default** is Indeterminate with processing-error.
38. **R38 (withdrawn.)** It placed a gap in a regular expression; with block escapes
    implemented the translator has no gap. Every pattern is translated when it is evaluated, and
    an invalid one is that function's processing-error (R24).
39. **R39 The canonical dayTimeDuration.** XS 1.1's dayTimeDurationCanonicalMap, as printed,
    reads the month property and the year-month fragment map, which a dayTimeDuration does not
    have; the evident intent is followed: the sign and the day-time fragments of the seconds
    (`P1DT12H`, `PT0S` for zero).
40. **R40 Conversions from string and literals.** A `*-from-string` function applies its type's
    lexical mapping to the NFC of its input, since NFC can move text into or out of a lexical
    space (U+037E is `;`, which an x500Name value must escape; U+1FEF is `` ` ``, which an
    RFC 5321 Atom may hold). A literal in a document is read as written: its lexical form is not
    an operation of Annex C, and the validators read it so.
41. **R41 Block names.** A block escape `\p{IsX}` names a block of that one Unicode version
    (R26), from its Blocks.txt (`_unicode_blocks.py`, generated): X is the block's name with
    white space removed, hyphens and case kept, matched exactly (XSD 1.1 Part 2), so
    `IsLatin-1Supplement`, not `IsLatin1Supplement` or `isLatin-1Supplement`. The surrogate blocks
    are not nameable (XSD 1.0 Appendix F). Any other name is an invalid expression (XF 3.1
    5.6.1.5, err:FORX0002): processing-error (R24). That includes the Unicode 3.1 names XML Schema
    1.0 used and Unicode later replaced (`IsGreek`, `IsCombiningMarksforSymbols`,
    `IsPrivateUse`); `acal-convert` writes them in current names when it converts an XACML 1.x-3.0
    or ALFA policy.

## Tests

`pytest -q acal-pdp` (the interface tests need the specification checkout at `v1.0-csd02`:
`../acal-spec`, or `ACAL_SPEC_DIR`). The tests are written from the text, one file per area:
`test_combining.py` (Annex E), `test_policy.py` (8.7 to 8.12), `test_references.py` (7.6 to 7.14,
7.26, 8.8, 8.13), `test_attributes.py` (7.18 to 7.20, 8.4, 8.17.3), `test_notices.py` (8.16),
`test_status.py` (8.17, D.8, C.2.6), `test_functions.py` (C.3, 8.6), `test_date_arithmetic.py`
(C.3.7), `test_strings.py` (C.3.9), `test_higher_order.py` (C.3.12, 7.16), `test_regex.py`
(C.3.13), `test_aggregates.py` (C.3.14), `test_names.py` (C.2.1 to C.2.4, C.3.1, C.3.15),
`test_normalization.py` (8.1.1), `test_values.py` (7.15, C.2), `test_cli.py` (the interface).

[`corpus/test_decisions.py`](../corpus/test_decisions.py) is the independent check. It converts
the OASIS XACML 1.x and 2.0 conformance suites and AuthzForce's XACML 3.0 tests, writes each in
the three serializations, evaluates them through the command's own loader, and compares each
Decision with the suite's own expected response. Every difference must be either an
Indeterminate from a gap or unsupported feature, or listed with its reason. Only the Decision is
compared, not the status, notices or returned attributes.
