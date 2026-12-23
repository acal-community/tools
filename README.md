# ACAL tools

Tools for **ACAL 1.0** access-control policies: validate any ACAL document, and migrate
policies written in earlier versions of XACML into ACAL.

ACAL 1.0 has three serializations of one policy model: **XACML 4.0** (XML), **JACAL 1.0**
(JSON) and **YACAL 1.0** (YAML). The tools:

- **validate** XACML 4.0, JACAL and YACAL policies and requests against the full
  specification, not only its schemas;
- **convert** XACML 1.0, 1.1, 2.0 and 3.0 policies and requests into XACML 4.0, JACAL and
  YACAL, reporting every difference from the source that the converter knows of, and
  refusing what has no ACAL equivalent;
- **convert between** XACML 4.0, JACAL and YACAL, losslessly.

**Converted XACML with an earlier checkout, or written YACAL with release 0.3.0?** Convert
again: see
[Upgrading from an earlier checkout](acal-converter/README.md#upgrading-from-an-earlier-checkout-reconvert).

**New here?** **[Try it](TRYME.md)**: one small policy through every core task, in ten
minutes. **Using the tools?** Start with the **[user guide](docs/guide/README.md)**: installing
them, validating, and migrating XACML. **Why it works this way?** See
**[the design overview](docs/design/README.md)** and
**[why the converter is a deterministic tool](docs/design/why-a-deterministic-converter.md)**.

## Packages

| Package | What it does |
|---|---|
| [`acal-validator`](acal-validator/) | `acal-validate`: validates a policy or request in any ACAL serialization, telling XACML 4.0, JACAL and YACAL apart by content. |
| [`xacml-validator`](xacml-validator/) | `xacml-validate`, for XACML 4.0 (XML): the published XSD 1.1 schemas, assertions included, then the ACAL constraint catalog and model checks. |
| [`jacal-validator`](jacal-validator/) | `jacal-validate`, for JACAL (JSON). |
| [`yacal-validator`](yacal-validator/) | `yacal-validate`, for YACAL (YAML). |
| [`acal-rules`](acal-rules/) | The ACAL model rules every validator shares: the constraint-catalog engine, short-identifier resolution and the supplementary checks. No command line of its own. |
| [`acal-convert`](acal-converter/) | `acal-convert`: converts XACML 1.0–3.0 into XACML 4.0, JACAL or YACAL, and between the three. |
| [`acal-core`](acal-core/) | The library behind conversion: readers, writers, the language registry, and the capability matrices. |
| [`acal-pdp`](acal-pdp/) | `acal-evaluate`: an ACAL policy decision point. Evaluates a request against a policy or bundle in any ACAL serialization and prints the Response. Every function of Annex C.3 but the optional `access-permitted`. Needs Python 3.15, whose Unicode (17.0) it evaluates with; the other tools need 3.11 or later. |
| [`acal-explain`](acal-explain/) | `acal-explain`: describes in plain English what a policy does, and what its conversion changed, using a language model you configure. Optional. |

The packages install from source, in dependency order (`acal-rules` first, then `acal-core`);
the [user guide](docs/guide/1-setup.md) gives the commands. Each package has its own tests.

[`corpus/`](corpus/) runs real XACML policies through conversion to XACML 4.0, JACAL and YACAL
and all three validators, against tables of expected outcomes: the OASIS conformance tests for
XACML 1.0/1.1 and 2.0, and AuthzForce's XACML 3.0 test resources, each fetched at a pinned commit.

### Other policy languages

`acal-core` also has importers for two languages outside the XACML family, ALFA and Cedar. They
are optional, separate from the core and not needed for anything above, and they are
**alpha**: they are tested, but they rest on many decisions about how those languages map to
ACAL that implementers of those languages may not accept, and they need further discovery before
they count as supported. Support for further policy languages is being considered for the
future.

## Other tools

### Minimal PDP API schema generation tools (for PEPs)

#### PDP API JSON Schema

For PEP implementations using JACAL (JSON) format, the [`acal-core-json-pdp-api-schema-filter.jq`](acal-core-json-pdp-api-schema-filter.jq) file is a [jq](https://jqlang.org/) filter to produce the minimal JSON schema required for supporting the PDP API's (cf. `PDP_API` UML package in ACAL Core specification's Annex G) Request/Response in JACAL format. Recommended for lightweight PEPs. 
  
  How to use on the command-line:
  ```console
  $ cat acal-core-json-v1.0-schema.json | jq -f acal-core-json-pdp-api-schema-filter.jq > acal-core-json-v1.0-pdp-api-schema.json
  ```
  `acal-core-json-v1.0-schema.json` here is the full standard JACAL schema file available from OASIS and on [XACML TC Github repository](https://github.com/oasis-tcs/acal-spec), and `acal-core-json-v1.0-pdp-api-schema.json` is the output (minimal PDP API) JSON schema to be used.

#### PDP API XML Schema
For PEP implementations using XACML (XML) format, the [`acal-core-xml-pdp-api-schema-filter.xsl`](acal-core-xml-pdp-api-schema-filter.xsl) file is an XSLT 3.0 stylesheet to be used with an XSLT engine (e.g. SAXON) to produce the minimal schema required for supporting the PDP API's (cf. `PDP_API` UML package in ACAL Core specification's Annex G) Request/Response in XACML format.
  
  How to use on the command-line (using [Saxon HE](https://github.com/Saxonica/Saxon-HE/releases) ):
  ```console
  $ java -jar saxon-he-13.0.jar -xsl:acal-core-xml-pdp-api-schema-filter.xsl -s:acal-core-xml-v4.0-schema.xsd -o:acal-core-xml-v4.0-pdp-api-schema.xsd
  ```
  `acal-core-xml-v4.0-schema.xsd` here is the full standard XACML schema file available from OASIS and on [XACML TC Github repository](https://github.com/oasis-tcs/acal-spec), and `acal-core-xml-v4.0-pdp-api-schema.xsd` is the output (minimal PDP API) XML schema to be used.

  **Python alternative (no Java).** [`acal-core-xml-pdp-api-schema-filter.py`](acal-core-xml-pdp-api-schema-filter.py) applies the same filter, keeping the same declarations, using only the Python standard library (3.9 or later):
  ```console
  $ python3 acal-core-xml-pdp-api-schema-filter.py acal-core-xml-v4.0-schema.xsd -o acal-core-xml-v4.0-pdp-api-schema.xsd --check
  ```
  `--check` reports any declaration the output still refers to but no longer contains, and fails if there is one.

#### Keeping the filters current

Both filters keep a fixed list of names from the full schemas, so they must be updated when those
schemas change between specification drafts. The XML filters' lists are tested to be identical,
and tests in `xacml-validator` and `jacal-validator` run both filters against the current
specification and check that the result refers to nothing it dropped, accepts a request and
rejects a policy.

## Design

The **structural decisions** that define how conversion works — and, just as importantly, what
they commit us to — are documented as Architecture Decision Records:

- **[Design overview and ADR index](docs/design/README.md)** — start here.
- **[Why the converter is a deterministic tool, not a model](docs/design/why-a-deterministic-converter.md)**.
- What each XACML version can and cannot say in ACAL: [`acal-core/docs/policy-language-expressiveness.md`](acal-core/docs/policy-language-expressiveness.md).
- The machine-readable capability matrices: [`acal-core/capabilities/`](acal-core/capabilities/).

The load-bearing commitment across all of it: the artifact is access-control policy, so the
toolchain **never loses or changes policy meaning silently** — it reports, or it refuses, but it
does not quietly convert a policy into a different one.

## Roadmap

See [`ROADMAP.md`](ROADMAP.md): next, a policy decision point for ACAL and a harness that
compares a converted policy's decisions with its source's; an explicit acceptance step for
conversions that change meaning; and, being considered for the future, further policy languages.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Readers live in `acal-core`, and every language is
registered once in `acal-core/src/acal_core/languages.py`.

## License

[Apache License 2.0](LICENSE).
