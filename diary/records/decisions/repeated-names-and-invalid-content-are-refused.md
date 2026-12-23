---
{
  "date": "2026-12-23",
  "id": "repeated-names-and-invalid-content-are-refused",
  "index": "Every reader of JSON a document can reach refuses an object that repeats a name (acal_rules.json_text, names compared after escapes); acal-convert refuses content the validators reject (a JSON document with a repeated name in any form, a YAML document whose mapping repeats a key, compared by Core Schema value); acal-evaluate refuses a repeated name with or without validation",
  "kind": "decision",
  "level": "detail"
}
---
## repeated-names-and-invalid-content-are-refused (December 23, 2026)

JACAL 5.2: "A JSON processor SHALL reject a JSON object that represents an ACAL object and repeats
a name" (ACAL Core 7.1.1); Core 7.36: "A JSON document, in any form, SHALL NOT have an object with
duplicate names, and a processor SHALL reject one".

- **One JSON reader** (`acal_rules.json_text.loads`) refuses any object that repeats a name, in
  every object: an ACAL object, an object that only wraps one under its type name (`Rule`,
  `Policy`, the root), and native JSON content. Names are compared after escapes are processed.
  The refusal (`DuplicateName`, a `ValueError`) names the name and the object's path. It is used
  by acal-core's JACAL reader, its comparison helper, the XACML 4.0 reader's JSON content, and
  acal-evaluate's loader.
- **acal-convert refuses the content the validators reject.** After reading JACAL or YACAL it
  runs `acal_rules.content_rules.check_content_bodies`; the XACML 4.0 reader runs the same check
  on each Content as it reads it (`content_body_problems`). That covers JSON text in YACAL and
  XACML 4.0, base64 (decoded and checked; still written as base64), and the other 7.36 rules.
- **A YAML content document whose mapping repeats a key is refused**, as text and in base64, by
  the converter and the validators alike (YAML 1.2.2 Section 3.2.1.1: the keys of a mapping are
  unique). Keys are compared by Core Schema value, the rules yacal-validator applies to a native
  document, now held once in `acal_rules.yaml_core`: `1` and `0x1` are one key, `1` and `"1"` two.
  Comparing takes time in proportion to a key's length: base 8 and 16 convert in linear time, but
  decimal conversion is quadratic, so a decimal key of more than 4300 significant digits is
  compared by its sign and digits. Such a key is not recognised as the same key as the same value
  written in base 8 or 16; a key of a million digits in any base is read in well under a second.
- **acal-evaluate** refuses a repeated name with or without validation (`--no-validate`). It
  checks the document, not content text or base64: the evaluator does not read content, since the
  selectors are not supported.
- `--strict` makes no difference: such input is never accepted.

**Why:** Python's `json` keeps the last of two members, silently, so a JACAL rule saying Permit and
then Deny converted to a Deny rule, a repeated `Rule` dropped a whole rule, and acal-evaluate under
`--no-validate` decided by the last member: decisions changed with no note. The validators already
rejected all of these; the converter and the evaluator's own reader were the odd ones out. The
owner chose to refuse YAML content text that repeats a key as well: the native form was already
refused, and the text form, describing the same YAML document, passed every validator.
