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

## What a conversion promises

A conversion either produces a valid ACAL document or refuses, and it never changes a policy
silently. Every difference from the source is reported:

- **content changes**: values the policy shares with requests and enforcement points (an
  issuer, an attribute id) that had to change so the output is valid ACAL. You must make the
  same change wherever the old value is used;
- **notes**: places where ACAL defines a construct differently from XACML, and what that means
  for the policy's decisions;
- **refusals**: constructs ACAL has nothing equivalent for, or that would change decisions
  unless you opt in.

## Work in progress

Converting **from other policy languages** into ACAL (ALFA, Cedar, and others on the
[roadmap](../../ROADMAP.md)) is work in progress. The readers exist, but this guide covers XACML
only. Converting ACAL **out** to other languages is not built yet.
