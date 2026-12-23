# xacml-validator

Validates XACML 4.0 (XML) policy documents against the published ACAL XML schemas.

XACML 4.0 is the XML serialization of ACAL 1.0, alongside YACAL (YAML) and JACAL (JSON).
Earlier XACML versions (1.0, 2.0, 3.0) are separate languages, not older forms of XACML 4.0.
This tool recognizes them and says so.

**Scope today:** it checks documents that are already XACML 4.0. It does not yet help vet an
XACML 3.0 policy as XACML 4.0 XML: `acal-convert` can turn a 3.0 policy into YACAL or JACAL,
which `yacal-validate` or `jacal-validate` then check against the ACAL model, but no tool
writes XACML 4.0 XML yet, so the XML-specific rules are not exercised on a converted policy.
An XACML 4.0 writer is on the [roadmap](../ROADMAP.md).

## What is checked

1. **Schemas.** The document is validated against the XSD 1.1 core schema and the XPath and
   JSONPath profile schemas, exactly as published. All three, and the constraint catalog, are
   required; a missing one is a tool error, not a smaller validation. That includes the core schema's
   identity constraints (`xs:key`, `xs:unique`, `xs:keyref`) and its `xs:assert` rules.
2. **The ACAL model rules.** A document that passes the schemas is read into the ACAL
   document model and checked against the specification's constraint catalog and the
   supplementary model checks: the same rules, from the shared `acal-rules` package, that
   `yacal-validate` and `jacal-validate` apply. Their findings are located by document-model
   path (`$.Request.RequestEntity[0].RequestAttribute[1]`).

The second layer is what the schemas cannot do. They enforce many catalog rules themselves,
but they compare identifiers as written, while ACAL equality depends on short-identifier
expansion: two attributes written `{subject-id}` and
`urn:oasis:names:tc:acal:1.0:subject:subject-id` are the same attribute, which the XSD cannot
see. Nothing at the schema level checks that a short identifier resolves, either.

The same policy written in YAML, JSON or XML gets the same verdict and the same findings: a
test writes every YACAL and JACAL test policy as XACML 4.0 and compares the two runs.

A document must be a whole ACAL document: Policy, Bundle, Request, Response, ShortIdSet or
SharedVariableDefinition. Any other root, such as a bare `<Rule>`, is an error, even though
the XSD accepts it as XML.

Content bodies are checked by ACAL Core 7.36 in the shared layer: a JSON document with an object
that repeats a name, or a YAML document whose mapping repeats a key, is an error, as text or in
base64.

Documents are untrusted input: DTDs and entities are refused, and schema location hints in
the document are ignored.

## Vendored xmlschema and elementpath, with one fix

The XSD 1.1 work is done by **xmlschema** and its XPath engine **elementpath**, both
MIT-licensed. This package carries its own copies of both, in
[`src/xacml_validator/_vendor/`](src/xacml_validator/_vendor/NOTICE.md). It does not install
them from PyPI, and the copies never mix with versions installed in the same environment.

The copies are upstream's releases (xmlschema 4.3.2, elementpath 5.1.4) with one fix to
elementpath:
- **The bug:** the XPath kind test `element(*, T)` cast an element's value to `T`, where
  XPath 2.0 requires the element's type to *derive from* `T`.
- **The effect:** for a complex `T`, the published ACAL core schema fails to load at all. Even
  with that crash suppressed, the two assertions that keep `PolicyDefaults` and
  `RequestDefaults` elements unique would never fire.

[`vendor/`](vendor/) holds the fix as a patch, and `sync.py`, which rebuilds the vendored tree
from upstream checkouts. A re-sync with a newer upstream release is a reviewable diff.

The tool refuses to run unless every `xs:assert` the schemas declare was built, matched by
owning type and test.

## Usage

```bash
git clone https://github.com/acal-community/tools
cd tools/xacml-validator
pip install -e .
xacml-validate my-policy.xml
```

## CLI reference

```
xacml-validate [OPTIONS] FILE
```

| Option | Description |
|---|---|
| `--json` | Emit results as JSON instead of human-readable text |
| `--refresh-schemas` | Re-fetch schema files from the configured source before validating |
| `--include FILE` | Another XACML 4.0 document to load definitions from (repeatable): shared variables, policies or short identifier sets referenced in other files |
| `--version` | Show version and exit |
| `-h`, `--help` | Show help and exit |

**Exit codes**

| Code | Meaning |
|---|---|
| `0` | Valid, and every constraint was evaluated |
| `1` | Validation failed (one or more errors) |
| `2` | Incomplete (a constraint could not be evaluated, for example a reference to a definition in another file that `--include` would supply), or a tool error |

## Configuration

By default the schemas are fetched from the ACAL spec repository at the `v1.0-csd02` release,
the published draft this release is tested against, and cached in `~/.cache/xacml-validator/`.
They are fetched by the commit the tag pointed to when this release was made, not by the tag,
because a tag can be re-pointed and a commit cannot. The cached copy therefore cannot go
stale. Every result names the schema source it used, with the commit.

To change the source, create `xacml-validator.toml` in the current directory or
`~/.config/xacml-validator/config.toml`:

```toml
[schemas]
source = "/path/to/acal-spec"   # a local checkout, read in place and never cached,
                                 # or a GitHub URL
branch = "v1.0-csd02"            # for a GitHub URL: the release, fetched by its pinned
                                 # commit; any other reference draws a warning
```

A branch such as `main` moves: its cached copy can go out of date, and `--refresh-schemas`
can change the rules being applied. Each result using one carries the warning
`schemas:unpinned-reference`.

## Tests

```bash
ACAL_SPEC_DIR=/path/to/acal-spec pytest -q
```
