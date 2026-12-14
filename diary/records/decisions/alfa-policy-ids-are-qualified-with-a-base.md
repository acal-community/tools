---
{
  "date": "2026-12-14",
  "id": "alfa-policy-ids-are-qualified-with-a-base",
  "index": "ALFA policy names become <policy-id-base><name> URIs, references alike; not a loss; anonymous rules are rule_<n>",
  "kind": "decision",
  "level": "detail"
}
---
## alfa-policy-ids-are-qualified-with-a-base (December 14, 2026)

An ALFA policy's id is its dotted name (namespace plus name, such as `demo.root`). The readers'
qualify step turns it into `<base><name>`, percent-encoded as for attribute ids, with the same
rule for what stays (→ spoke-identifiers-stay-if-valid-and-are-qualified-otherwise). The step
lives in `acal_core/readers/_policy_ids.py`.

- **What is rewritten:** every `PolicyId`, every `PolicyReference` `Id`, and the Bundle's
  entry-point reference, all by the same function.
- **References resolve first, as ALFA resolves them:** against the enclosing namespace, then
  each one outside it, then as written. The candidates are every policy that the main file and
  its `--include` files declare, so a reference to another file's policy matches the PolicyId
  that file gets with the same base. A reference that resolves to nothing is a loss note, and
  `--strict` refuses it. Without the defining file, the reader can't tell `records` inside
  `axiomatics.demo` (relative) from `aerospace.aerospace` (absolute), and qualifying the name
  as written silently mis-linked it. Unique suffix matching stays as the fallback, for
  references within one file.
- **Base:** `--policy-id-base` on `acal-convert` and `acal-explain`, and `policy_id_base` on
  `convert()`. The default is `https://github.com/acal-community/tools/id/policy/`. The option is
  separate from `--id-base`, whose meaning is unchanged. A base that isn't a valid URI is
  refused.
- **Form:** always a full URI. PolicyId is typed URI, not IdentifierType, so short identifiers
  aren't allowed there.
- **Not a loss:** the reader made the id up, as it does for Cedar's attribute ids. So the
  rewrite is no fidelity note, and `--strict` allows it. The conversion report holds the
  mapping as `policy_ids`, and `--provenance` stamps it.
- **Scope:** ALFA only. A relative XACML 2.0/3.0 PolicyId was the author's choice, and is still
  refused.
- **Anonymous rules:** an anonymous ALFA rule gets the Id `rule_<n>`, skipping any Id a named
  rule in the same policy has. The previous `<PolicyId>:rule_<n>` wasn't a valid local
  identifier, and the JSON schema rejected it.

**Why:** uri-values-are-valid (→ uri-values-must-be-valid-identifier-uris) showed that every
ALFA conversion produced relative PolicyIds such as `axiomatics.demo.root`. The owner chose a
separate option, so that `--id-base` keeps its meaning, and resolution through `--include`
for references to other files. They also chose not to treat the rewrite
as a loss, since treating it as one would make `--strict` refuse every ALFA policy. A test now
sweeps every reader fixture through the validators' URI rule, and checks every rule Id
against the local-identifier pattern.
