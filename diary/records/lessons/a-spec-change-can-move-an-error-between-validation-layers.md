---
{
  "date": "2026-07",
  "id": "a-spec-change-can-move-an-error-between-validation-layers",
  "kind": "lesson",
  "level": "principle"
}
---
## a-spec-change-can-move-an-error-between-validation-layers (July 2026)

**Rule**: When the spec changes a type's shape, don't assume the corresponding error stays in
the layer that used to report it. A structural-schema tightening can take a violation *away*
from the constraint catalog, and the YAML and JSON serializations of the same hub model do not
have to agree about which layer catches it. Re-derive the layer from the schemas rather than
carrying the old test classification forward.

**Why**: An upstream spec change flattened `RequestEntityReference` from a `{Id: …}` wrapper
to a bare `LocalIdentifier` list, and in the same change gave the JSON schema
`"uniqueItems": true` — but gave the YAML structure schema no such keyword. The duplicate-id
fixture therefore diverged: in JACAL it now fails *structurally* (`jsonschema:uniqueItems`)
before the constraint layer ever runs, while in YACAL the identical document still has to be
caught by the catalog's `uniqueByValue` rule. Both validators are correct; the fixtures needed
different classifications for the same defect. Mechanically porting JACAL's fixture the way
YACAL's was ported would have produced a test asserting a constraint rule-id that can never
fire, since `jacal-validator` only evaluates constraints when structural validation passed.

The corollary is that the constraint checker still has to exist in *both* engines even where
one can never reach it: the valid-fixture tests assert `constraints_skipped == 0`, so an
unimplemented `Kind` in the catalog fails the suite everywhere, not just where it fires.