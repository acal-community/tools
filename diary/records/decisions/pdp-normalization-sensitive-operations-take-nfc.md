---
{
  "date": "2026-12-22",
  "id": "pdp-normalization-sensitive-operations-take-nfc",
  "index": "acal-pdp takes the string inputs of every normalization-sensitive Annex C operation in NFC (Core 8.1.1): equality, ordering, starts/ends/contains, substring positions, from-string conversions, set membership, regular expressions (subject and expression), the rfc822Name-match pattern; the insensitive ones keep the written strings",
  "kind": "decision",
  "level": "detail"
}
---
## pdp-normalization-sensitive-operations-take-nfc (December 22, 2026)

ACAL Core Section 8.1.1: an implementation "MUST behave as if each normalization-sensitive
operation normalizes input strings into Unicode Normalization Form C". An operation is sensitive
if its output depends on its inputs' normalization; a textual output counts as different only if
it stays different when normalized. `acal-pdp` applies that test to each Annex C operation:

- **Sensitive, inputs taken in NFC:**
  - string and anyURI equality (C.3.1);
  - `string-equal-ignore-case`: NFC, then lower case, then string-equal;
  - the string orderings (C.3.8) and `string-minimum`/`-maximum` (C.3.14);
  - starts-with, ends-with and contains for string and anyURI (C.3.9);
  - `string-substring` and `anyURI-substring`, whose positions count in the NFC form (the first
    character of e + U+0301 + x is U+00E9);
  - the `*-from-string` conversions (C.3.9), since NFC can move text into or out of a lexical
    space (U+037E becomes `;`, U+1FEF becomes `` ` ``);
  - the string and anyURI bag and set functions, through string-equal (C.3.10, C.3.11);
  - every `*-regexp-match`, both subject and expression (C.3.13);
  - the string pattern of `rfc822Name-match` (C.3.15);
  - Issuer matching.
- **Not sensitive, written strings kept:** `string-normalize-space`, `string-concatenate`, the
  `string-from-*` conversions, `rfc822Name-equal` (ASCII by RFC 5321), and `x500Name-equal` and
  `x500Name-match` (RFC 4518 already applies NFKC). `string-normalize-to-lower-case` takes NFC
  input, for agreement with ignore-case.
- **Not operations:** a literal in a document is read as written, as the validators read it;
  identifiers are compared codepoint by codepoint (Section 8.18).

The readings are R13, R22, R23 and R40 in `acal-pdp/README.md`; `test_normalization.py` gives
each sensitive operation decomposed and precomposed text, and three of them through the command
in all three serializations.

**Why:** substring positions had been counted in the string as written (the earlier reading
R23), so a condition comparing the first character of decomposed text with U+00E9 gave
NotApplicable where its NFC form gives Permit, and regular expressions missed the same way. The
owner asked for every operation to be checked against 8.1.1, not only the one found.
