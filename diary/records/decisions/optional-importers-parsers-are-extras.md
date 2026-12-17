---
{
  "date": "2026-12-17",
  "id": "optional-importers-parsers-are-extras",
  "index": "lark (ALFA) and cedarpy (Cedar) are acal-core extras, not base dependencies; without its extra an importer still recognises its files and refuses them with the install line",
  "kind": "decision",
  "level": "detail"
}
---
## optional-importers-parsers-are-extras (December 17, 2026)

The base install of acal-core (XACML migration and the ACAL serializations) carries no parser
for an optional importer. ALFA's parser, `lark`, is the `alfa` extra; Cedar's, `cedarpy`, is the
`cedar` extra. Both are in `dev`, and CI checks both import, so their tests run.

- **The importer stays importable without its parser.** Everything in `readers/alfa.py` that
  needs `lark` (the grammar, the parser, symbol collection and the transformer) lives in
  `readers/_alfa_parser.py`, which `alfa.load` imports when it loads a file. Sniffing, the error
  classes and the symbol-table projection need no parser.
- **Without the extra, a file is refused, not misread.** An `.alfa` file is still detected as
  ALFA, so it is not read as YAML and `acal-validate` still points it at `acal-convert`; loading
  it raises `ALFAUnsupportedFeatureError` with `pip install 'acal-core[alfa]'`, as Cedar already
  did with its own extra.
- **Tested** by `test_an_optional_importer_without_its_parser_refuses_with_an_install_hint`,
  which blocks both parsers in a fresh process; it fails if `alfa.py` imports `lark` eagerly.

**Why:** hiding the importer when its parser is missing would have made an ALFA file fall
through to the YAML reader with a confusing error, and the validator would stop recognising it.
Keeping detection and moving only the parser keeps the core install free of the importers'
dependencies while every user still gets a clear answer.
