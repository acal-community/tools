# acal-validator

One command to validate an ACAL policy in any of its serializations, and do nothing else to
it: no conversion, no rewriting.

```bash
acal-validate policy.yaml    # YACAL
acal-validate policy.json    # JACAL
acal-validate policy.xml     # XACML 4.0
```

The serialization is detected from the file's **content**, not its extension, so XACML 4.0
saved as `.json` is still validated as XACML 4.0. A `.yaml` or `.yml` file is YACAL even if it
is written in JSON-compatible syntax. `--format yacal|jacal|xacml` skips detection.

`acal-validate` runs the matching validator (`yacal-validate`, `jacal-validate` or
`xacml-validate`) exactly as running it directly would: the same checks, the same output and
the same exit code. A file in another policy language (ALFA or Cedar, which the optional importers read) is refused with a pointer to `acal-convert`.

All three serializations are checked against the same ACAL model rules (the shared
`acal-rules` package), after their own schemas, so the same policy gets the same verdict
whichever serialization it is written in.

## Options

| Option | Description |
|---|---|
| `--format yacal\|jacal\|xacml` | Skip detection and validate as this serialization |
| `--json` | Emit results as JSON instead of human-readable text |
| `--refresh-schemas` | Re-fetch schema files from the configured source |
| `--include FILE` | YACAL/JACAL only: another document to load definitions from (repeatable) |
| `--proposal NAME` | YACAL/JACAL only: admit an unadopted schema proposal (repeatable) |

**Exit codes:** 0 valid and fully evaluated; 1 invalid; 2 incomplete, or a tool error.

## Configuration

One file configures every serialization: `acal-validator.toml` in the current directory, or
`~/.config/acal-validator/config.toml`.

```toml
[schemas]
source = "https://github.com/oasis-tcs/xacml-spec"   # or a local spec checkout, read in place
branch = "v1.0-csd02"   # the default; a branch such as "main" draws a warning
```

Without one, the published `v1.0-csd02` release is used. `acal-validate` does not read the
individual validators' files (`yacal-validator.toml` and the like); those apply only when a
validator is run on its own.

## Install

The validators are not on PyPI yet. Install them from a clone, then this package:

```bash
git clone https://github.com/acal-community/tools
cd tools
pip install -e ./acal-core -e ./yacal-validator -e ./jacal-validator -e ./xacml-validator
pip install -e ./acal-validator
```
