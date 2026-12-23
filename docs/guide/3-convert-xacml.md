# 3. Convert XACML 1.x–3.0 into ACAL

```bash
acal-convert SOURCE --to xacml|jacal|yacal [-o OUTPUT] [--validate]
```

`SOURCE` is an XACML 1.0, 1.1, 2.0 or 3.0 policy, policy set or request. The version is read from
the document's namespace; you do not say which it is. Without `-o` the converted document goes
to standard output. The conversion's report always goes to standard error, so it never mixes
with the document.

`--validate` runs the matching validator on the output ([page 2](2-validate.md)); it needs `-o`.

## Into XACML 4.0

```text
$ acal-convert records-policy.xml --to xacml -o records-policy-v4.xml --validate
Conversion notes (how the source's meaning was carried across):
  - urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides was converted to its ACAL namesake (1 use: policy 'urn:example:policy:records'). ACAL defines one combining algorithm where XACML had separate rule- and policy-combining ones (ACAL Annex E), and does not list the XACML identifier as equivalent; the decision can differ where a child evaluates to Indeterminate.
PASS  XACML 4.0 (XML) — records-policy-v4.xml
        ...
```

XACML 4.0 is ACAL's XML serialization. It looks like XACML 3.0 but is a different document: a
Target is a Boolean expression, identifiers are ACAL's, there is no Obligations/Advice split.

## Into JACAL 1.0

```bash
acal-convert records-policy.xml --to jacal -o records-policy.json --validate
```

## Into YACAL 1.0

```bash
acal-convert records-policy.xml --to yacal -o records-policy.yaml --validate
```

The three outputs are the same policy. Converting any one of them into another changes nothing
of its meaning; the text can differ in key order, and in whether a value is written bare (`3`)
or with its data type (`{DataType: …integer, Value: "3"}`), since XML has no native numbers
([page 4](4-use-cases.md) shows a round trip).

## Requests

Requests convert the same way, so the requests your enforcement points send can move with the
policies:

```bash
acal-convert records-request.xml --to yacal -o records-request.yaml
```

## Reading the report

The report has up to two parts. Act on the first; read the second.

### Content changes: values you must change elsewhere too

```text
$ acal-convert records-policy-xacml2.xml --to yacal -o records-from-xacml2.yaml
Content changed so the output conforms (old value -> new value):
  issuer  'https://directory.hospital.example'  ->  'https::directory.hospital.example'
  Make the same change in the requests, PEPs and other documents that use them: issuer.
```

XACML allowed some values that ACAL does not: an issuer that is a URL (ACAL requires an XML Name),
a relative attribute id, category, policy id or obligation id (ACAL requires absolute URIs), an
`x500Name` written with spaces around its separators, as in `cn=Julius Hibbert, o=Medico Corp`
(ACAL requires RFC 4514's form, `cn=Julius Hibbert,o=Medico Corp`). The converter rewrites such a
value so the output is valid. But these values are matched against what
requests and enforcement points send, so **they must change there too**, or the converted policy
will not match. Each line gives the old value and the new one, and a line after them names the
kinds you must change elsewhere. A request converted with the same options gets the same rewrites.

A rule or variable id can be rewritten too (ACAL requires a local identifier, which cannot
contain `:`), and so can a regular expression that names a Unicode block by a name Unicode has
since replaced (`\p{IsGreek}` becomes `\p{IsGreekandCoptic}`). Only the policy itself uses
those, so nothing outside it changes; the report says so.

Relative ids are qualified with a base you choose. The defaults are under
`https://github.com/acal-community/tools/id/`; to use your own, pass `--id-base`,
`--policy-id-base`, `--category-base` or `--notice-id-base`, and pass the same bases for every
policy and request you convert together.

### Notes: where ACAL defines something differently

```text
Conversion notes (how the source's meaning was carried across):
  - urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:deny-overrides was converted to its ACAL namesake (1 use: policy 'urn:example:policy:records'). deny-overrides is a legacy XACML 1.0/1.1 algorithm, which ACAL removed. It was converted to ACAL's deny-overrides, which combines Indeterminate children differently (XACML 3.0 Annex C.10 to C.13; ACAL Annex E): the decision can differ where a child evaluates to Indeterminate.
```

A note names the construct, every place it is used, what ACAL does differently, and the
specification sections. Most notes are about **evaluation errors only**: ACAL redefined every
XACML combining algorithm, and `or`, `and` and `n-of`, so a policy can decide differently where a
rule or argument is Indeterminate (an attribute that is missing or of the wrong type). Every XACML
policy has a combining algorithm, so expect this note on every conversion.

Other notes state an assumption, for example that XPath 1.0 expressions mean the same under XPath
2.0 because the request content is untyped XML.

## When a conversion is refused

The converter refuses rather than guess. It exits with status 1, prints `Error:` and the reason,
and before that prints any notes it had already made, so you see everything the source needs, not
only the first problem.

| Refused because | For example | What to do |
|---|---|---|
| ACAL has no equivalent | the `only-one-applicable` combining algorithm; XPath over the request's own elements | redesign that part of the policy |
| the source is not valid XACML | a designator with no `AttributeId` | fix the source |
| the conversion would change decisions in normal evaluation | the `x500Name` comparison functions, which ACAL compares by RFC 5280/4514 | accept the change with `--accept-semantic-changes`, which converts it and reports it |

`--strict` turns every note and content change into a refusal: only what the specifications list
as exactly equivalent converts. Because ACAL redefined every combining algorithm, `--strict`
refuses every XACML 1.x–3.0 policy; it is a way to see everything that would differ, not a way to
convert.

The converter's [README](../../acal-converter/README.md) lists every construct and how it
converts.

## XACML 1.0, 1.1 and 2.0

Policies and requests in the earlier versions convert the same way. The converter also handles
what those versions do differently: the fixed Subjects/Resources/Actions sections of a Target,
`AnySubject` and the like, a Condition that is itself a function call, attribute selectors over
the request context (converted into XPath on the resource content), and the identifiers XACML
renamed between versions. An XACML 1.x policy has no version; it becomes version `1.0`, with a
note.
