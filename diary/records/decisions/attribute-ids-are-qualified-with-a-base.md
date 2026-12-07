---
{
  "date": "2026-12-07",
  "id": "attribute-ids-are-qualified-with-a-base",
  "index": "Invalid spoke attribute ids become <base><percent-encoded name>, written {attr}<name> by default; ALFA/XACML rewrites are losses, Cedar's a published mapping.",
  "kind": "decision",
  "level": "detail"
}
---
## attribute-ids-are-qualified-with-a-base (December 7, 2026)

An attribute id that is not a valid identifier URI (→
spoke-identifiers-stay-if-valid-and-are-qualified-otherwise) becomes `<base><name>`. This covers
Cedar attribute names (Cedar has no ids), ALFA ids such as `id = "role"`, and XACML 2.0/3.0
relative ids such as `AttributeId="role"`. Hub input is never rewritten.

- **Base:** `--id-base`, default `https://github.com/acal-community/tools/id/attribute/`. An
  organization converting its policies owns its attribute namespace. A base that is not a valid
  URI is refused. Declared as a decision in each spoke's capability matrix.
- **Encoding:** the name is percent-encoded as UTF-8 for every character outside the RFC 3986
  unreserved set, `%` included, so the mapping is one-to-one and reversible, and a context
  handler applying the same mapping to incoming requests produces the same ids.
- **Form:** by default the base is defined once as the short identifier `attr` in a generated
  short identifier set whose Id is derived from the base, and each id is written
  `{attr}<name>`. The set can only live in a Bundle, so a single policy is wrapped in one, and
  every scope object that uses the name references the set (references are not inherited).
  `--full-uris` writes ids out in full, with no set.
- **Reporting:** the conversion report's `attribute_ids` holds the mapping, and `--provenance`
  stamps it under the tool namespace. ALFA and XACML rewrites are also lossy notes, and
  `--strict` refuses them: the author chose the id and requests sent it. Cedar's are not a
  loss: the reader made the id up.
- `acal-convert`, `acal-explain` and `convert()` all take both options.

**Why:** a deterministic prefix keeps exact-string matching intact, so requests mapped the same
way match as before. Short identifiers are the specification's own idiom (`{xs}string`), read
better and make the base a one-line change; full URIs were kept as the option. The owner chose
the GitHub URL because the project owns no domain.
