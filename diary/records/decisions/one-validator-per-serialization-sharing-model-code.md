---
{
  "date": "2026-12-10",
  "id": "one-validator-per-serialization-sharing-model-code",
  "index": "One validator per ACAL serialization; code shared within this repo is encouraged; the no-sharing boundary is with the spec repo",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "per-language-tools-no-xml",
    "separate-tools-per-language"
  ]
}
---
## one-validator-per-serialization-sharing-model-code (December 10, 2026)

Each ACAL serialization has its own validator:

| Validator | Serialization |
|---|---|
| `yacal-validator` | YAML |
| `jacal-validator` | JSON |
| `xacml-validator` | XACML 4.0 (XML) |

Each validator keeps its own package, CLI, config file (`{tool}.toml`), cache directory
(`~/.cache/{tool}/`), parsing and schema layer, because the serializations need different
stacks: JSON Schema for YAML and JSON, XSD 1.1 for XML.

**Sharing code inside this repo is encouraged.** The rule against sharing applies between this
repo and the specification repo, not between components of this repo. The layer that does not
depend on the serialization belongs in a shared package that every validator uses:

- the constraint-catalog engine;
- short-identifier resolution;
- the supplementary model checks.

That layer is written once over the parsed document, in the way `acal-core` already holds the
readers and writers. It lives in `acal-rules`. Each validator binds it to its own rule-id
prefix (`yacal:`, `jacal:`) and serialization name, and `xacml-validator` uses the same
package, not a third copy (GitHub issue #29).

**Alternatives weighed.**

| Alternative | Why not |
|---|---|
| A third copy of the model layer in `xacml-validator` | Every catalog change lands in three places, and the copies can drift. |
| `xacml-validator` imports `jacal-validator`'s engine | It ties one validator to another's internals instead of to a package meant to be shared. |
| XML-native checks over the element tree | They re-implement the same 37 rules and the supplementary checks over a different shape: the same duplication as a third copy, with no reuse of what the other validators already test. |
| Extract later, after the XML layer exists | The XML validator needs this layer next, so deferring means writing a third copy first and then extracting from three. |
| Put the layer in `acal-core` instead of a new package | Open. `acal-core` is the converters' library, and its readers are deliberately lenient. Whether validators should depend on it, and pull in its dependencies, is part of the mapping question below. |

**Open design questions.** The direction is decided. These questions stay open until the
first XML document runs through the shared layer:

- **The mapping.** What exactly an XML document becomes before the shared layer sees it. That
  includes attribute values the schema supplies by default, such as a `DataType` that defaults
  to string, and substitution-group profile elements.
- **acal-core's reader.** Whether acal-core's XACML reader can be the mapper. Evidence so
  far says no: as a converter it accepts shapes that XACML 4.0 no longer allows. Two of its own XACML 4.0 test files, with `<Target>` on a Rule and with
  `<Obligations>`, read without error but fail the published schemas. No mapper comparison
  has been made yet.
- **Duplicate findings.** How to avoid one problem being reported twice, once by the XSD and
  once by the catalog.
- **Acceptance test.** The same policy written in YAML, JSON and XML must give identical
  catalog and supplementary-check findings.

**Why:** The owner set the boundary: the separation that matters is between this repo and the
specification repo. Inside the repo, duplication has a real cost. Every CSD-02 catalog change
had to be made twice, and a third copy for XML would have made it three times.
