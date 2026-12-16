# corpus: real XACML 3.0 policies through conversion and validation

The test resources of [AuthzForce core](https://github.com/authzforce/core), an open-source
XACML 3.0 PDP (Apache License 2.0), are about 500 XACML 3.0 policies. Most are the XACML 2.0
conformance tests upgraded to XACML 3.0 by AuthzForce, whose README credits AT&T's XACML test
project (MIT License) for the originals. The rest test optional and custom features.

They are **fetched, not committed**: `fetch.py` checks out two folders of that repository at a
pinned commit, into `corpus/.cache/` (git-ignored).

```bash
python corpus/fetch.py          # or: python corpus/fetch.py DEST, or set AUTHZFORCE_CORPUS
pytest -q corpus                # needs the spec: ACAL_SPEC_DIR, or ../xacml-spec
```

## What it checks

For every case, `harness.py`:

1. reads the policy with acal-core (the XACML 2.0/3.0 reader);
2. writes it as XACML 4.0, JACAL and YACAL;
3. validates each with its own validator, with the case's referenced policies, converted the
   same way, as includes, and validates each referenced policy on its own as well;
4. reads the three outputs back and compares them, by meaning (`acal_core.compare`), with each
   other and with what was read from the source.

By default a case must convert, pass all three validators, and read back the same everywhere.
That holds for every case the suite evaluates a request against. Each case's request is judged
the same way, on its own, as `<case>#request`.

## Expectations

A case the suite expects to be rejected has no default: `expectations.toml` lists it, with what
ACAL makes of it (pass, fail with named rules, incomplete, or refused with a named reason) and
why, citing the ACAL specification where it decides. The suite's verdict is AuthzForce's
judgement and ACAL's can differ: duplicate ids among nested policies are valid ACAL (Core 7.4),
and a substring with a negative index is an evaluation-time result, not an invalid policy. The
test fails if a case gives anything other than its expectation, if an expected-invalid case is
missing from the table, or if the table lists a case the corpus does not have.

## Limits

Validity, and identity across the three hub serializations, do not show that a converted policy
decides as its source did; there is no ACAL PDP here to evaluate the suite's requests. Where
XACML and ACAL give one identifier different behaviour, the converter's tests check each
difference against the specifications directly.
