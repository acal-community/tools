---
{
  "date": "2026-12-22",
  "id": "a-new-validator-check-is-a-new-requirement-on-conversion-output",
  "index": "A check added to the validators, even one moved from elsewhere, is a new requirement on everything the converter writes; run the conversion corpus before calling it a refactor",
  "kind": "lesson",
  "level": "detail"
}
---
## a-new-validator-check-is-a-new-requirement-on-conversion-output (December 22, 2026)

**Rule:** when the validators start checking something they did not check before, including
a check moved in from another package unchanged, run the conversion corpus before committing.
Conversion promises output the validators accept, so every new check is a new requirement on the
converter, and only real documents show what it already writes.

**Why:** moving acal-pdp's name-type parsers into acal-rules looked like a refactor: the same
parsers, every package suite green. The conversion corpus then failed 74 tests: the XACML
conformance suites write x500Names in the spaced RFC 1779/2253 style, which the converter had
copied into ACAL unchanged and no validator had ever checked. The fix (normalize and report, the
owner's choice) was a converter change the move made necessary
(→ name-type-values-are-parsed-once-in-acal-rules, converter-output-must-be-fed-to-our-own-validator).
