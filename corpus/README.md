# corpus: real XACML policies through conversion and validation

Three test corpora, all **fetched, not committed**: `fetch.py` sparse-checks-out each at a pinned
commit into `corpus/.cache/` (git-ignored).

| Source | What | From | Licence of the repository |
|---|---|---|---|
| `authzforce` | about 500 XACML 3.0 policies: most are the XACML 2.0 conformance tests upgraded to XACML 3.0 by AuthzForce, whose README credits AT&T's XACML test project (MIT License) for the originals; the rest test optional and custom features | [authzforce/core](https://github.com/authzforce/core), `pdp-testutils/src/test/resources` | Apache License 2.0 |
| `oasis-xacml1` | the OASIS Conformance Tests for XACML 1.0 and 1.1, in the 1.0 namespaces: 374 tests, each a policy (or, for two, a pair of initial policies) with any policies it references, a request and the expected response | [apache/casbin-xacml-to-casbin-translator](https://github.com/apache/casbin-xacml-to-casbin-translator), `ConformanceTests` | Apache License 2.0 |
| `oasis-xacml2` | the OASIS XACML 2.0 conformance tests, in the 2.0 namespaces: the same 374 tests | [policy4j/xacml4j](https://github.com/policy4j/xacml4j), `xacml-conformance-tests/src/test/resources/oasis-xacml20-compat-test` | GNU LGPL 3.0 |

```bash
python corpus/fetch.py                  # every source; or name some: python corpus/fetch.py oasis-xacml2
pytest -q corpus                        # needs the spec: ACAL_SPEC_DIR, or ../xacml-spec
```

Each source's checkout can be moved with an environment variable: `AUTHZFORCE_CORPUS`,
`OASIS_XACML1_CORPUS`, `OASIS_XACML2_CORPUS`.

## What it checks

For every case, `harness.py`:

1. reads the policy with acal-core (the XACML 1.x, 2.0 or 3.0 reader);
2. writes it as XACML 4.0, JACAL and YACAL;
3. validates each with its own validator, with the case's referenced policies, converted the
   same way, as includes, and validates each referenced policy on its own as well;
4. reads the three outputs back and compares them, by meaning (`acal_core.compare`), with each
   other and with what was read from the source.

By default a case must convert, pass all three validators, and read back the same everywhere.
Each case's request is judged the same way, on its own, as `<case>#request`.

The OASIS suites are flat: `IIA001Policy.xml`, `IIA001Request.xml`, and the policies a test
references as `IIA001Policy*.xml`. A test with no root policy (IID029, IID030) gives a PDP
several initial policies, each its own case (`IID029/Policy1`).

**Versions as each other's oracle.** The 1.x and 2.0 suites are one test set written for two
versions, and every expected response is the same in both. So each test's 1.x and 2.0 documents,
where both convert, must read the same in ACAL, after normalising what the suites themselves
vary (their test namespaces and ids, Descriptions, the empty Environment section 2.0 requires,
indentation in request content). A document that converts from one version and not the other
fails too.

The same holds between the 2.0 suite and AuthzForce's XACML 3.0 copies of it
(`conformance/xacml-3.0-from-2.0-ct`), for the 689 documents that have a counterpart in both
(AuthzForce renamed, dropped and added tests; the test pins which documents pair). That comparison
matters more: XACML 1.x and 2.0 are read by the same code, but XACML 3.0 by separate code, so a
mistake in one reader that the other does not share, and that the normalisation keeps, shows as
a difference. It is how a reader that joined a Target's `AnyOf` elements with OR, where XACML 3.0
requires all of them, was found and fixed. Agreement shows the two readers agree, not that both
follow the specification; tests that evaluate converted expressions carry that.

## Expectations

A case the suite calls defective has no default and must be listed, with what ACAL makes of it
(pass, fail with named rules, incomplete, or refused with a named reason) and why, citing the
ACAL specification where it decides.

- `expectations.toml`: the AuthzForce cases. AuthzForce marks a case invalid by its file names
  (`Request.xml.ignore`, or no request). Its verdict is AuthzForce's judgement and ACAL's can
  differ: duplicate ids among nested policies are valid ACAL (Core 7.4), and a substring with a
  negative index is an evaluation-time result, not an invalid policy.
- `expectations-oasis.toml`: the OASIS tests, one table for both versions, keyed by test id. A
  test's `Special.txt` that says it contains a syntax error or a static type error marks it
  defective. Its `cross-version` table lists the documents whose 1.x and 2.0 conversions differ
  because the suites do (reused ids, rewritten tests), and its `cross-version-3` table those
  whose 2.0 and XACML 3.0 conversions differ because AuthzForce changed its copies, each with
  the reason and the JSON paths that differ, each with a fingerprint of both sides' values
  there; only those paths may differ, and only as recorded.

A case refused by default as a results-tier change is listed as refused with `accepted = "pass"`
and judged again with `--accept-semantic-changes`. The tests fail if a case gives anything other
than its expectation, if a defective case is missing from the table, or if a table lists a case
or document the corpus does not have.

## Decisions

`test_decisions.py` writes each converted case out as JACAL, YACAL and XACML 4.0, evaluates it
through `acal-pdp`'s own loader (detection, validation of the JACAL, reading), and compares the
Decision with the case's expected response (the OASIS 1.x and 2.0 suites, and AuthzForce's
single-result cases). The three serializations must give the same decision. A case agrees, or the
evaluation reached a function or object type `acal-pdp` does not implement or support (and is
then Indeterminate), or it is listed in `EXPLAINED` with its reason: a test that needs an
attribute from outside the request, XACML 1.0's policy-combining deny-overrides (the converter
reports the difference), and AuthzForce's expectation that NaN equals NaN (ACAL Core 8.6 says it
does not). A listed case that agrees fails the test. A case the converter refuses, or whose
conversion is not valid ACAL (which `acal-evaluate` refuses), is not evaluated.

## Limits

Validity, identity across the three hub serializations and across versions, and agreement with
the suites' expected decisions do not show that a converted policy decides as its source did
for every request: only for the suites' requests, and only the Decision (not the status,
notices or returned attributes). Where XACML and ACAL give one identifier different behaviour,
the converter's tests check each difference against the specifications directly.
