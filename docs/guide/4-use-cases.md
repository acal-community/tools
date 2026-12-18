# 4. Use cases

Each walk-through uses the files in [`examples/`](examples/) and runs from that directory.

## Move an XACML 2.0 deployment onto ACAL

You run an XACML 2.0 PDP and want to move its policies, and the requests your enforcement points
(PEPs) send, to ACAL.

**1. Convert the policy, and read the report.**

```text
$ acal-convert records-policy-xacml2.xml --to yacal -o records.yaml --validate
Content changed so the output conforms (old value -> new value):
  issuer  'https://directory.hospital.example'  ->  'https:_x002F__x002F_directory.hospital.example'
  Make the same change in the requests, PEPs and other documents that use them: issuer.
Conversion notes (how the source's meaning was carried across):
  - urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:deny-overrides was converted to its ACAL namesake (1 use: policy 'urn:example:policy:records'). deny-overrides is a legacy XACML 1.0/1.1 algorithm, which ACAL removed. [...] the decision can differ where a child evaluates to Indeterminate.
PASS  YACAL v1.0 (YAML) — records.yaml
        ...
```

**2. Act on the content changes.** The policy trusts the `role` attribute only when it comes from
the issuer `https://directory.hospital.example`. ACAL writes issuers as XML Names, so the policy
now expects `https:_x002F__x002F_directory.hospital.example`. Whatever supplies that attribute
(the PEP, or the context handler that adds it) must send the new value, or the rule will never
match. Requests you convert with `acal-convert` get the same rewrite.

**3. Weigh the notes.** The policy uses XACML 1.0's `deny-overrides`, which ACAL removed. It
became ACAL's `deny-overrides`, which differs only where a rule evaluates to Indeterminate, here
when `clearance` is missing (it is `MustBePresent`). If that case matters, test it against your
new PDP before switching over.

**4. Convert the requests the same way.** A request carries the same issuer, and gets the same
rewrite, so it still matches the converted policy:

```text
$ acal-convert records-request-xacml2.xml --to yacal -o records-request.yaml --validate
Content changed so the output conforms (old value -> new value):
  issuer  'https://directory.hospital.example'  ->  'https:_x002F__x002F_directory.hospital.example'
  Make the same change in the requests, PEPs and other documents that use them: issuer.
PASS  YACAL v1.0 (YAML) — records-request.yaml
        ...
```

**5. Check the whole set.** Validate each converted policy, with `--include` for any policy it
refers to, and keep the reports as the record of what changed.

## Edit in YAML, deploy as XML

YACAL is the easiest form to read and edit by hand; an XML PDP needs XACML 4.0.

```bash
acal-convert records-policy.xml --to yacal -o records.yaml     # once, from the XACML 3.0 original
$EDITOR records.yaml                                             # change the policy
acal-validate records.yaml                                       # check the edit
acal-convert records.yaml --to xacml -o records.xml --validate   # the document the PDP loads
```

Conversion between ACAL serializations is lossless: no report, no notes, nothing to act on. A
round trip changes nothing of the policy's meaning:

```bash
acal-convert records.yaml --to xacml -o step2.xml
acal-convert step2.xml --to jacal -o step3.json
acal-convert step3.json --to yacal -o step4.yaml    # the same policy as records.yaml
```

The text can differ in key order, and a value that went through XML keeps its data type
explicitly (`Value: {DataType: …integer, Value: '3'}` for `Value: 3`).

## Serve JSON clients

A service that already speaks JSON can hold its policies and send its requests as JACAL:

```bash
acal-convert records-policy.xml --to jacal -o records.json --validate
acal-convert records-request.xml --to jacal -o records-request.json
```

## Gate a policy repository in CI

`acal-validate` exits 0 only for a full pass, so it can guard a repository of policies in any
serialization:

```bash
for f in policies/*; do acal-validate "$f" || exit 1; done
```

An INCOMPLETE result (exit 2) fails this too: it means a check did not run, usually because a
policy refers to another one; pass that one with `--include`. Use `--json` to collect the
findings for a report:

```bash
acal-validate --json policies/records.yaml > records-validation.json
```
