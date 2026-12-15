---
{
  "date": "2026-12-15",
  "id": "spoke-policy-ids-are-qualified-with-a-base",
  "index": "ALFA policy names and relative XACML 2.0/3.0 PolicyIds become <policy-id-base><name> URIs, references alike; the XACML rewrite is reported; anonymous ALFA rules are rule_<n>",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "alfa-policy-ids-are-qualified-with-a-base"
  ]
}
---
## spoke-policy-ids-are-qualified-with-a-base (December 15, 2026)

ACAL types a `PolicyId`, and the `Id` of a policy reference, as an absolute URI. Two spokes produce
ids that are not: an ALFA policy's id is its dotted name (namespace plus name, such as
`demo.root`), and XACML 2.0/3.0 typed PolicyId as `xs:anyURI`, which admits a relative `root`. The
readers' qualify step turns each into `<base><name>`, percent-encoded as for attribute ids, with
the same rule for what stays (→ spoke-identifiers-stay-if-valid-and-are-qualified-otherwise). The
step lives in `acal_core/readers/_policy_ids.py`.

- **What is rewritten:** every `PolicyId`, every `PolicyReference` `Id`, and the Bundle's
  entry-point reference, all by the same function.
- **ALFA references resolve first, as ALFA resolves them:** against the enclosing namespace, then
  each one outside it, then as written. The candidates are every policy that the main file and
  its `--include` files declare, so a reference to another file's policy matches the PolicyId
  that file gets with the same base. A reference that resolves to nothing is a loss note, and
  `--strict` refuses it. Unique suffix matching stays as the fallback, for references within one
  file.
- **XACML references match exactly**, so no resolution is needed: a referenced policy converted
  separately with the same base gets the same id.
- **Base:** `--policy-id-base` on `acal-convert` and `acal-explain`, and `policy_id_base` on
  `convert()`. The default is `https://github.com/acal-community/tools/id/policy/`. The option is
  separate from `--id-base`. A base that isn't a valid URI is refused.
- **Form:** always a full URI. PolicyId is typed URI, not IdentifierType, so short identifiers
  aren't allowed there.
- **Loss:** not for ALFA, whose reader made the id up. For XACML the author chose the id, so each
  rewrite is a conversion note and `--strict` refuses it. No request carries a policy id, so the
  rewrite changes no decision; what changes is how other documents and responses name the policy.
  The conversion report holds the mapping as `policy_ids`, and `--provenance` stamps it.
- **Anonymous ALFA rules:** an anonymous rule gets the Id `rule_<n>`, skipping any Id a named
  rule in the same policy has.

**Why:** ALFA conversions produced relative PolicyIds such as `axiomatics.demo.root`, which the
URI rule rejects. XACML 2.0/3.0 policies use relative ids routinely (`PolicyId="root"` throughout
the AuthzForce test corpus), and refusing them left those policies unconvertible: conversion from
earlier XACML versions is to be complete on its own terms, not limited by what ALFA needed. A
separate option keeps `--id-base` meaning one thing.
