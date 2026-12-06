---
{
  "date": "2026-07",
  "id": "converter-output-must-be-fed-to-our-own-validator",
  "kind": "lesson",
  "level": "principle"
}
---
## converter-output-must-be-fed-to-our-own-validator (July 2026)

**Rule**: A converter that has a validator in the same repo must be tested by *piping its
output into that validator*, on ordinary inputs — not just by asserting on the intermediate
dict. Passing unit tests on the dict prove nothing about whether the emitted document is
valid.

**Why**: `acal-convert` was emitting YACAL that `yacal-validate` **rejects**, for an input as
ordinary as an XACML 3.0 policy with no `Version` attribute (optional in XACML). Two distinct
faults stacked: the builders assigned `elem.get("Version")` straight into a dict literal, so an
absent attribute became `None` and serialized as a YAML null — which YACAL prohibits outright;
and even omitting it left the document invalid, because ACAL *requires* Version. The faithful
answer was neither: XACML 2.0/3.0 declare `Version` optional **with a schema default of
"1.0"**, so the absent attribute *means* 1.0.

Every unit test passed throughout. The `--validate` flag existed and nobody had pointed it at
a versionless policy. The invariant now has a test that sweeps every fixture through its reader
asserting no nulls anywhere, which will protect Cedar and IAM before their readers are written.