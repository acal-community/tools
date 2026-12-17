---
{
  "date": "2026-12-17",
  "id": "optional-importers-are-separable-from-the-core",
  "index": "Readers of languages outside the XACML family and ACAL (ALFA, Cedar) are optional importers: registered once, loaded only when used, never imported by the core; a test runs the core with their modules absent",
  "kind": "decision",
  "level": "detail"
}
---
## optional-importers-are-separable-from-the-core (December 17, 2026)

The core of this toolchain is migrating XACML 1.0–3.0 into ACAL, converting between ACAL's
serializations, and validating every form of ACAL. Readers of other policy languages (ALFA,
Cedar) are **optional importers**: useful, and kept, but not part of that core, and the core
never depends on them.

- **One registry entry each** (`acal_core.languages`): the language with `optional=True`, its
  reader module, its content sniffer, and the loader options it takes; its dialect with how its
  identifiers are qualified. An optional language counts as readable only while its module file
  is present, checked without importing it.
- **Nothing in the core imports them.** The readers package dispatches, sniffs and qualifies
  through the registry; their error classes are re-exported lazily; every reader names its
  refusal error `UnsupportedFeatureError`. `acal-validate` takes its list of foreign languages
  from the registry. The CLIs offer `--include`, `--debug` and `--fail-closed` only while a
  present importer takes them.
- **Self-contained**: an importer is its reader module, its capability matrix, its fixtures,
  its tests (`tests/test_alfa.py`, `tests/test_cedar.py`, `tests/test_cedar_examples.py`) and its
  registry entries.
- **Tested**: `test_optional_importers_are_separable` blocks every optional importer's module in a
  fresh process and checks that XACML 1.x–4.0, YACAL and JACAL still read, write and round-trip,
  that detection and the three CLIs work, and that no importer dependency is imported.

**Why:** the toolchain's purpose is the XACML family and ACAL, and a tool for that purpose should
be clean and easy to use without carrying the weight or risk of other languages' readers. Keeping
the importers separable lets that core stand on its own while import of other languages remains
possible. Hand-kept per-language lists had already let a new XACML dialect slip past the
identifier rewrites; deriving everything from the registry removes that class of mistake.
