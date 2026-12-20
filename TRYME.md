# Try it

Ten minutes, one small policy, every core task. You will:

1. convert an XACML 3.0 policy into each ACAL serialization: XACML 4.0, JACAL and YACAL;
2. read what the converter reports about the conversion;
3. convert a request the same way;
4. validate what you produced, and see what a failure looks like;
5. convert from one ACAL serialization to another;
6. see what changes when the source is XACML 2.0 or 1.x instead.

The policy is in [`docs/tryme/`](docs/tryme/), written for this page: *Dr. Rivera may read or
write the chart of patient 1234.* It is shaped like OASIS conformance test IIA001, and the
[last section](#try-it-on-a-real-conformance-test) runs that test itself.

## Before you start

Install the tools as [the user guide's setup page](docs/guide/1-setup.md) describes (Python 3.11
or later; a few `pip install -e` lines). The first validation downloads the published ACAL schemas
once. Then, from the repository root, copy the example into a folder of your own:

```bash
mkdir -p ~/acal-tryme && cp docs/tryme/*.xml ~/acal-tryme && cd ~/acal-tryme
```

## 1. Convert XACML 3.0 into XACML 4.0, JACAL and YACAL

```bash
acal-convert chart-policy-xacml3.xml --to xacml -o chart-policy.xml    # XACML 4.0
acal-convert chart-policy-xacml3.xml --to jacal -o chart-policy.json   # JACAL 1.0
acal-convert chart-policy-xacml3.xml --to yacal -o chart-policy.yaml   # YACAL 1.0
```

Each succeeds (exit status 0) and prints the same report:

```text
Content changed so the output conforms (old value -> new value):
  rule id  'urn:example:tryme:rule:rivera-chart'  ->  'urn.example.tryme.rule.rivera-chart'
  Rule and variable ids are used only inside the policy; nothing outside it needs to change for them.
Conversion notes (how the source's meaning was carried across):
  - urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides was converted to its ACAL namesake (1 use: policy 'urn:example:tryme:policy:chart'). ACAL defines one combining algorithm where XACML had separate rule- and policy-combining ones (ACAL Annex E), and does not list the XACML identifier as equivalent; the decision can differ where a child evaluates to Indeterminate.
```

## 2. Read the report

The report has two parts, and every conversion that is not exact has at least one of them:

- **Content changed**: values that had to change for the output to be valid ACAL, old value and
  new. ACAL's rule ids are local identifiers, which cannot contain `:`, so the URN-style RuleId
  becomes `urn.example.tryme.rule.rivera-chart`. Only the policy uses its rule ids, and the last
  line says so. When a value that something outside the policy also uses is rewritten (an
  attribute id, issuer or category, which requests and PEPs send; an obligation id, which PEPs
  recognise; a policy id, which other policies refer to), another line names what you must change
  there too.
- **Conversion notes**: places where ACAL defines something differently from XACML, and what that
  can mean for decisions. Here: ACAL's `deny-overrides` is not listed as equivalent to XACML's.
  The two agree except where a rule evaluates to Indeterminate (an error during evaluation).

A conversion that cannot carry something across refuses instead, and says why. Nothing is
dropped silently. The report covers every difference the converter knows of; it is not yet
proof that the converted policy decides exactly as its source (see the
[roadmap](ROADMAP.md)).

Here is the YACAL output, `chart-policy.yaml` (abridged; the full file is about 50 lines):

```yaml
Policy:
  PolicyId: "urn:example:tryme:policy:chart"
  Version: "1.0"
  CombiningAlgId: "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"
  Description: Access to patient charts.
  CombinerInput:
  - Rule:
      Id: urn.example.tryme.rule.rivera-chart
      Effect: Permit
      Description: Dr. Rivera may read or write the chart of patient 1234.
      Condition:
        Apply:
          FunctionId: "urn:oasis:names:tc:acal:1.0:function:and"
          Argument:
          - Apply:
              FunctionId: "urn:oasis:names:tc:acal:1.0:function:string-is-in"
              Argument:
              - Value: Dr. Rivera
              - AttributeDesignator:
                  Category: "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
                  AttributeId: "urn:oasis:names:tc:acal:1.0:subject:subject-id"
          - Apply:
              FunctionId: "urn:oasis:names:tc:acal:1.0:function:anyURI-is-in"
              # ... the chart, https://clinic.example/chart/1234
          - Apply:
              FunctionId: "urn:oasis:names:tc:acal:1.0:function:or"
              # ... the action is read, or it is write
```

Things to notice:

- **The rule's `<Target>` became a `Condition`.** ACAL rules have no target. The three
  `<AnyOf>` groups (who, which chart, which action) must all match, so they are joined with
  `and`; the two actions inside the last group are alternatives, joined with `or`.
- **XACML identifiers became ACAL ones**: `urn:oasis:names:tc:xacml:…` becomes
  `urn:oasis:names:tc:acal:1.0:…`, and XACML's `string-equal` against an attribute becomes ACAL's
  `string-is-in`, which tests a value against the attribute's bag of values.
- **Defaults are left out.** `string` is ACAL's default data type, so only the `anyURI` value
  says what it is.

`chart-policy.json` is the same document in JSON, and `chart-policy.xml` in XACML 4.0.

## 3. Convert a request

```bash
acal-convert chart-request-xacml3.xml --to yacal -o chart-request.yaml
```

There is no report this time: the request's identifiers all change, but only to the ACAL
identifiers the specifications list as their equivalents (`urn:oasis:names:tc:xacml:…` becomes
`urn:oasis:names:tc:acal:1.0:…`), which means the same thing, so nothing needs reporting. The
result:

```yaml
Request:
  RequestEntity:
  - Category: "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    RequestAttribute:
    - AttributeId: "urn:oasis:names:tc:acal:1.0:subject:subject-id"
      Value:
      - Dr. Rivera
  - Category: "urn:oasis:names:tc:acal:1.0:attribute-category:resource"
    RequestAttribute:
    - AttributeId: "urn:oasis:names:tc:acal:1.0:resource:resource-id"
      DataType: "urn:oasis:names:tc:acal:1.0:data-type:anyURI"
      Value:
      - "https://clinic.example/chart/1234"
  - Category: "urn:oasis:names:tc:acal:1.0:attribute-category:action"
    RequestAttribute:
    - AttributeId: "urn:oasis:names:tc:acal:1.0:action:action-id"
      Value:
      - read
```

## 4. Validate what you produced

`acal-validate` tells XACML 4.0, JACAL and YACAL apart by their content, so the same command
checks all of them:

```bash
acal-validate chart-policy.xml
acal-validate chart-policy.json
acal-validate chart-policy.yaml
acal-validate chart-request.yaml
```

Each passes:

```text
PASS  YACAL v1.0 (YAML) — chart-policy.yaml
        Schemas: https://github.com/oasis-tcs/xacml-spec @ v1.0-csd02 (commit 4313f0fa80af)
        Constraints: 45/45 evaluated
```

The result names the specification it checked against. "Constraints" are the ACAL model rules
checked beyond the schemas; the same rules run for all three serializations, so a policy gets
the same verdict in each.

To see a failure, break a copy of the policy and validate it:

```bash
sed 's/Effect: Permit/Effect: Allow/' chart-policy.yaml > chart-policy-broken.yaml
acal-validate chart-policy-broken.yaml
```

```text
FAIL  YACAL v1.0 (YAML) — chart-policy-broken.yaml  (1 error)
        Schemas: https://github.com/oasis-tcs/xacml-spec @ v1.0-csd02 (commit 4313f0fa80af)

  [ERR 01]  'Allow' is not one of ['Permit', 'Deny']
           Location : $.Policy.CombinerInput[0].Rule.Effect
           Rule     : jsonschema:enum
```

The exit status is 1, so a script or CI job can act on it.

## 5. Convert between ACAL serializations

XACML 4.0, JACAL and YACAL are three encodings of the same model, so converting among them loses
nothing and reports nothing:

```bash
acal-convert chart-policy.yaml --to jacal -o chart-policy-from-yaml.json
acal-convert chart-policy.json --to xacml -o chart-policy-from-json.xml
cmp chart-policy.json chart-policy-from-yaml.json && cmp chart-policy.xml chart-policy-from-json.xml && echo identical
```

Both files are identical to the ones converted directly from XACML 3.0. Edit in YAML, deploy as
XML, serve JSON: the [use cases](docs/guide/4-use-cases.md) build on this.

## 6. If the source is XACML 2.0 or 1.x

The same policy is in [`docs/tryme/`](docs/tryme/) in XACML 2.0 and XACML 1.0 syntax:

```bash
acal-convert chart-policy-xacml2.xml --to yacal -o chart-policy-from-xacml2.yaml
acal-convert chart-policy-xacml1.xml --to yacal -o chart-policy-from-xacml1.yaml
cmp chart-policy.yaml chart-policy-from-xacml2.yaml && cmp chart-policy.yaml chart-policy-from-xacml1.yaml && echo identical
```

All three produce the same ACAL policy. What differs is the report:

- **XACML 2.0 and 1.x** use XACML 1.0's `deny-overrides`, a legacy algorithm ACAL removed. The note
  says so; the consequence is the same: decisions can differ only where a rule evaluates to
  Indeterminate.

  ```text
  - urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:deny-overrides was converted to its ACAL namesake (1 use: policy 'urn:example:tryme:policy:chart'). deny-overrides is a legacy XACML 1.0/1.1 algorithm, which ACAL removed. It was converted to ACAL's deny-overrides, which combines Indeterminate children differently (XACML 3.0 Annex C.10 to C.13; ACAL Annex E): the decision can differ where a child evaluates to Indeterminate.
  ```

- **XACML 1.x** policies have no `Version`, which ACAL requires, so there is one more note:

  ```text
  - XACML 1.x policies carry no Version, which ACAL requires; each was given Version 1.0, the value XACML 2.0 gives a policy that states none. References in XACML 1.x name no version, so they still select these policies.
  ```

XACML 1.x and 2.0 write a target as `<Subjects>`, `<Resources>` and `<Actions>` rather than
`<AnyOf>`; the converter reads each version's own syntax, and XACML 1.0 and 1.1, which share a
namespace, are read the same way. [Page 3 of the guide](docs/guide/3-convert-xacml.md#xacml-10-11-and-20)
covers the rest.

## Try it on a real conformance test

The example above is shaped like OASIS conformance test IIA001 (*Julius Hibbert can read or write
Bart Simpson's medical record*). The test suites are not part of this repository; `corpus/fetch.py`
checks them out from their own repositories at pinned commits (this needs git and network
access):

```bash
python corpus/fetch.py authzforce oasis-xacml2 oasis-xacml1
```

The XACML 3.0 version (AuthzForce's upgrade of the OASIS test, Apache-2.0) is then at
`corpus/.cache/authzforce-core/pdp-testutils/src/test/resources/conformance/xacml-3.0-from-2.0-ct/mandatory/IIA001/`,
the XACML 2.0 original at
`corpus/.cache/oasis-xacml2/xacml-conformance-tests/src/test/resources/oasis-xacml20-compat-test/IIA001Policy.xml`,
and the XACML 1.0 one at `corpus/.cache/oasis-xacml1/ConformanceTests/IIA001Policy.xml`. Every step
above works on them. Their reports match this page's, with the suite's own ids in place of ours;
the three versions convert to the same ACAL apart from those ids.

## Where next

- [The user guide](docs/guide/README.md): setup, validation, converting XACML, and use cases.
- [`acal-converter`'s README](acal-converter/README.md): every option and every kind of note.
- [`corpus/`](corpus/): how conversion is tested against the full conformance suites.
