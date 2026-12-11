---
{
  "date": "2026-12-11",
  "id": "acal-validate-is-the-one-validate-only-command",
  "index": "acal-validate validates any ACAL serialization, detected by content, through the validators' own run(); one acal-validator.toml configures it",
  "kind": "decision",
  "level": "principle"
}
---
## acal-validate-is-the-one-validate-only-command (December 11, 2026)

`acal-validate` is the single command an adopter uses to test a policy in any ACAL
serialization: YACAL, JACAL or XACML 4.0. It only validates. It never converts or changes the
policy.

- **Detection is by content** (→ content-sniff-first-detection). acal-core's sniffing decides,
  except that a `.yaml`/`.yml` file opening with `{` is YACAL. `--format` skips detection.
  Cedar or ALFA content, and an empty file, are refused (exit 2) with a pointer to
  `acal-convert`.
- **The matching validator runs exactly as it would on its own.** Each validator exposes
  `run()`: its command body, without the check that refuses another serialization's document.
  `acal-validate` calls it, so the checks, stdout and exit code are identical. A test
  compares them byte for byte across the three serializations.
- **Options that do not apply are refused, not ignored.** `--include` and `--proposal`
  apply to YACAL and JACAL only.
- **One configuration file.** `acal-validator.toml` (or `~/.config/acal-validator/config.toml`)
  sets the schema source and reference for every serialization, defaulting to the pinned
  release (→ validators-default-to-the-pinned-spec-release). `run()` takes them as arguments,
  so the validators' own configuration files are not read by `acal-validate`.

The individual validators also judge a document by its content. Each refuses a document
holding another serialization, naming the command that validates it, whatever its extension
is. The sniffing is a small module kept identical in each validator until the shared model
package exists.

**Why:** Adopters need to test their policies without converting them, and three commands,
each installed and configured separately, was a barrier (owner). The validators' extension
checks contradicted the recorded content-first rule: `xacml-validate policy.json` refused a
file that held XACML 4.0. Configuring a local spec checkout took three files (owner: one
file).
