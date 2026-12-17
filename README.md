# ACAL tools

Tools for working with **ACAL 1.0** access-control policies: validating them, converting other
policy languages into them, and explaining what a policy does.

ACAL 1.0 is a neutral access-control model with three serializations — **XACML 4.0** (XML),
**YACAL** (YAML), and **JACAL** (JSON). These are the *hub*. Every other policy language —
XACML 1.0 to 3.0, ALFA, Cedar, and more to come — is a *spoke* that imports into the hub. That
framing is the spine of the whole toolchain; if you read one thing first, read
**[the design overview](docs/design/README.md)**.

**Using the tools?** The **[user guide](docs/guide/README.md)** covers installing them,
validating XACML 4.0, JACAL and YACAL policies, and converting XACML 1.0–3.0 into all three.

## Packages

| Package | What it does |
|---|---|
| [`acal-core`](acal-core/) | The shared library: readers (XACML, YACAL, JACAL, ALFA, Cedar), writers (YACAL, JACAL), the language registry, and the per-dialect capability matrices. |
| [`acal-convert`](acal-converter/) | CLI: convert any readable source language to YACAL, JACAL or XACML 4.0. |
| [`acal-explain`](acal-explain/) | CLI: explain what a policy does in plain English, and report what its source language could not express faithfully in ACAL. |
| [`acal-rules`](acal-rules/) | The ACAL model rules every validator shares: the constraint-catalog engine, short-identifier resolution and the supplementary checks. No command line of its own. |
| [`yacal-validator`](yacal-validator/) | Gold-standard validator for YACAL (YAML) policies. |
| [`jacal-validator`](jacal-validator/) | Validator for JACAL (JSON) policies. |
| [`xacml-validator`](xacml-validator/) | Validator for XACML 4.0 (XML) policies: the published XSD 1.1 schemas, assertions included, then the ACAL constraint catalog and model checks. |
| [`acal-validator`](acal-validator/) | `acal-validate`: one command that validates a policy in any serialization (YACAL, JACAL, XACML 4.0), detected from the file's content, and does nothing else to it. |

Each package installs on its own (`pip install -e ./<package>`) and has its own tests. Packages share code within this repo where the logic is the same for all of them, as `acal-core` does for the readers and writers.

[`corpus/`](corpus/) runs real XACML policies through conversion to XACML 4.0, JACAL and YACAL and all three validators, against tables of expected outcomes: AuthzForce's XACML 3.0 test resources and the OASIS conformance tests for XACML 1.0/1.1 and 2.0, each fetched at a pinned commit.

## Other tools

### Minimal PDP API schema generation tools (for PEPs)

#### PDP API JSON Schema

For PEP implementations using JACAL (JSON) format, the [`acal-core-json-pdp-api-schema-filter.jq`](acal-core-json-pdp-api-schema-filter.jq) file is a [jq](https://jqlang.org/) filter to produce the minimal JSON schema required for supporting the PDP API's (cf. `PDP_API` UML package in ACAL Core specification's Annex G) Request/Response in JACAL format. Recommended for lightweight PEPs. 
  
  How to use on the command-line:
  ```console
  $ cat acal-core-json-v1.0-schema.json | jq -f acal-core-json-pdp-api-schema-filter.jq > acal-core-json-v1.0-pdp-api-schema.json
  ```
  `acal-core-json-v1.0-schema.json` here is the full standard JACAL schema file available from OASIS and on [XACML TC Github repository](https://github.com/oasis-tcs/xacml-spec), and `acal-core-json-v1.0-pdp-api-schema.json` is the output (minimal PDP API) JSON schema to be used.

#### PDP API XML Schema
For PEP implementations using XACML (XML) format, the [`acal-core-xml-pdp-api-schema-filter.xsl`](acal-core-xml-pdp-api-schema-filter.xsl) file is an XSLT 3.0 stylesheet to be used with an XSLT engine (e.g. SAXON) to produce the minimal schema required for supporting the PDP API's (cf. `PDP_API` UML package in ACAL Core specification's Annex G) Request/Response in XACML format.
  
  How to use on the command-line (using [Saxon HE](https://github.com/Saxonica/Saxon-HE/releases) ):
  ```console
  $ java -jar saxon-he-13.0.jar -xsl:acal-core-xml-pdp-api-schema-filter.xsl -s:acal-core-xml-v4.0-schema.xsd -o:acal-core-xml-v4.0-pdp-api-schema.xsd
  ```
  `acal-core-xml-v4.0-schema.xsd` here is the full standard XACML schema file available from OASIS and on [XACML TC Github repository](https://github.com/oasis-tcs/xacml-spec), and `acal-core-xml-v4.0-pdp-api-schema.xsd` is the output (minimal PDP API) XML schema to be used.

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
- Per-language gap analyses: [`acal-core/docs/policy-language-expressiveness.md`](acal-core/docs/policy-language-expressiveness.md).
- The machine-readable capability matrices: [`acal-core/capabilities/`](acal-core/capabilities/).

The load-bearing commitment across all of it: the artifact is access-control policy, so the
toolchain **never loses or changes policy meaning silently** — it reports, or it refuses, but it
does not quietly convert a policy into a different one.

## Roadmap

See [`ROADMAP.md`](ROADMAP.md): an XACML 4.0 writer, an ACAL export tool, interactive
conversion (`acal-decisions` + `acal-web`), and further language imports.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). New source languages are added with the
`/import-model` process; readers live in `acal-core` and every language is registered once in
`acal-core/src/acal_core/languages.py`.

## License

[Apache License 2.0](LICENSE).
