# acal-core

The library behind `acal-convert` and the validators' format detection: it reads policies and
requests into one ACAL document model and writes that model in each ACAL serialization.

| Reads | Writes |
|---|---|
| XACML 4.0, JACAL 1.0, YACAL 1.0 (the ACAL serializations), losslessly | XACML 4.0, JACAL 1.0, YACAL 1.0 |
| XACML 1.0, 1.1, 2.0 and 3.0, converted into ACAL with a report of every difference the converter knows of | |
| optional importers: ALFA and Cedar (see below) | |

## Use

```python
from acal_core import convert, load_with_report, write_to_string

# One call: read, convert and serialize.
yacal_text = convert("policy.xml", to_fmt="yacal")

# Or step by step, keeping the conversion report.
doc, report = load_with_report("policy.xml", "xacml")
for kind, old, new in report.content_changes():   # values requests and PEPs must change too
    print(kind, old, "->", new)
for note in report.notes:                         # how the source's meaning was carried across
    print(note.message)
xacml4_text = write_to_string(doc, "xacml")
```

`load_with_report` takes the same options as `acal-convert`: `strict`,
`accept_semantic_changes`, and the bases for identifiers XACML allowed to be relative
(`id_base`, `policy_id_base`, `category_base`, `notice_id_base`). The
[converter's README](../acal-converter/README.md) explains each, and what a conversion does
with every construct ACAL defines differently from XACML.

## What is in it

| Module | |
|---|---|
| `readers/` | One reader per language. `xacml.py` reads XACML 1.0–3.0; `xacml4.py` reads XACML 4.0 as the exact inverse of the writer; `yacal.py`, `jacal.py`. |
| `writers/` | `xacml.py` (XACML 4.0), `jacal.py`, `yacal.py`. |
| `languages.py` | The registry: every language and dialect, declared once. Format detection, reader dispatch and the command-line choices all come from it. |
| `report.py` | `ConversionReport`: the notes and content changes of one conversion. |
| `compare.py` | `normalize`: compares two ACAL documents by meaning, as the round-trip tests do. |
| `metadata.py` | Stamps a conversion's provenance into a document's `Metadata` (a proposal; see `docs/proposals/metadata/`). |
| `features.py` | `used_features`, and `export_gaps`: what an ACAL document uses that a given dialect cannot express. |
| `../capabilities/` | One capability matrix per foreign dialect (see its [README](capabilities/README.md)). |

## Optional importers

`readers/alfa.py` (ALFA, the Axiomatics PDP 7.x dialect) and `readers/cedar.py` (Cedar) import
languages outside the XACML family. They are separate from the core: nothing above imports them,
each is registered once in `languages.py`, and a test runs everything above with their modules
absent. They are **alpha**: they are tested, but they rest on many decisions about how those
languages map to ACAL that implementers of those languages may not accept, and they need further
discovery before they count as supported; importing other policy languages is not part of the
library's core purpose, and support for further languages is being considered for the future.
Their parsers are extras, so the base install
carries neither: ALFA needs the `alfa` extra (`pip install -e "./acal-core[alfa]"`, for `lark`)
and Cedar the `cedar` extra (`pip install -e "./acal-core[cedar]"`, for `cedarpy`). Without
its extra, an importer still recognises its files and refuses them with that install line.

## Tests

```bash
pytest -q
```

Tests that compare against the specification need a checkout of it beside this repository
(`../xacml-spec`) or `ACAL_SPEC_DIR`.
