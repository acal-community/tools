# User guide

How to install the ACAL tools, check that a policy is valid ACAL, and move XACML policies you
already have onto ACAL.

ACAL 1.0 has three serializations of one policy model: **XACML 4.0** (XML), **JACAL 1.0** (JSON)
and **YACAL 1.0** (YAML). Converting between them is lossless. Earlier XACML versions (1.0, 1.1,
2.0 and 3.0) convert into all three.

| Page | For when you want to… |
|---|---|
| [1. Set up](1-setup.md) | install the tools and check they work |
| [2. Validate an ACAL policy](2-validate.md) | find out whether an XACML 4.0, JACAL or YACAL document is valid, and what is wrong if it is not |
| [3. Convert XACML 1.x–3.0](3-convert-xacml.md) | turn an existing XACML policy or request into XACML 4.0, JACAL or YACAL, and read what the conversion changed |
| [4. Use cases](4-use-cases.md) | follow a whole migration through, start to finish |

The files the examples use are in [`examples/`](examples/), written for this guide: a policy for reading patient records, in XACML 3.0 (`records-policy.xml`) and XACML 2.0 (`records-policy-xacml2.xml`), and a request in each version.

## Converted with an earlier checkout?

Convert again. Before release 0.3.0 the converter joined an XACML 3.0 Target's `<AnyOf>`
elements with OR, so converted policies could match requests their sources did not; it split
XACML 2.0 and 1.x requests' same-category subjects; and it wrote some issuers differently. See
[Upgrading from an earlier checkout](../../acal-converter/README.md#upgrading-from-an-earlier-checkout-reconvert)
for what changed and what to update.

## What a conversion promises

A conversion either produces a valid ACAL document or refuses, and it makes no change it knows
of without reporting it: every difference from the source that the converter knows of is
reported. That is
not yet proof that a converted policy decides as its source. The decisions of the converted
OASIS and AuthzForce conformance tests are compared with those suites' expected ones, for their
own requests only (see the [roadmap](../../ROADMAP.md)). The report has three parts:

- **content changes**: values the policy shares with requests and enforcement points (an
  issuer, an attribute id) that had to change so the output is valid ACAL. You must make the
  same change wherever the old value is used;
- **notes**: places where ACAL defines a construct differently from XACML, and what that means
  for the policy's decisions;
- **refusals**: constructs ACAL has nothing equivalent for, or that would change decisions
  unless you opt in.

## Other policy languages

Optional importers for ALFA and Cedar are included, but they are not part of the core migration
path, and this guide covers XACML only. They are **alpha**: they are tested, but they rest on
many decisions about how those languages map to ACAL that implementers of those languages may
not accept, and they need further discovery before they count as supported. Support for further
languages is being considered for the future (see the [roadmap](../../ROADMAP.md)).
Converting ACAL **out** to other languages is not built yet.
