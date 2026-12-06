---
{
  "date": "2026-12-06",
  "id": "validator-cli-does-not-read-acal-spec-dir",
  "index": "ACAL_SPEC_DIR steers the test suites, not the validator CLIs",
  "kind": "lesson",
  "level": "detail"
}
---
## validator-cli-does-not-read-acal-spec-dir (December 6, 2026)

**Rule**: `ACAL_SPEC_DIR` is read by the validators' test `conftest.py`, not by
`yacal-validate` / `jacal-validate`. To check a document against a particular spec version,
run it through the test suite or the Python API with an explicit `SchemaStore(source=...)`.
Do not use the CLI with `ACAL_SPEC_DIR` set.

**Why**: While checking new fixtures against both the CI-pinned spec and spec `main`, the
CLI runs under an isolated `HOME` reported a rule that does not exist in the pinned catalog.
The CLI had ignored `ACAL_SPEC_DIR`, found no config file, and fetched its default source.
Both "versions" were the same spec, and the comparison looked like it had succeeded.
