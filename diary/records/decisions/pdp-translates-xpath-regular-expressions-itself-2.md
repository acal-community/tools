---
{
  "date": "2026-12-22",
  "id": "pdp-translates-xpath-regular-expressions-itself-2",
  "index": "acal-pdp evaluates C.3.13's fn:matches with its own translator from the XPath 3.1 regex syntax to explicit code point sets, block escapes included (exact names of acal-pdp's one Unicode version, surrogate blocks excluded; an undefined name is FORX0002); every pattern is translated when it is evaluated",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "pdp-translates-xpath-regular-expressions-itself"
  ]
}
---
## pdp-translates-xpath-regular-expressions-itself-2 (December 22, 2026)

The regular-expression functions of ACAL Core Annex C.3.13 are `fn:matches` of XPath and XQuery
Functions and Operators 3.1 (Section 5.6.3) with no flags. `acal-pdp` evaluates them with its own
module (`acal_pdp/regex.py`). It parses the XPath 3.1 regex syntax (XML Schema's, with anchors,
reluctant quantifiers, groups and back-references) and writes a Python pattern in which every
character class, `\s`, `\w`, `\d`, `\i`, `\c`, `.`, the categories and the block escapes included,
is an explicit set of code point ranges. `$` is the end of the whole string. A match anywhere in
the input counts.

- **Block escapes.** `\p{IsX}` is the block named X in acal-pdp's one Unicode version
  (→ pdp-uses-one-unicode-version), from a table generated from that version's Blocks.txt; `\P{IsX}`
  is its complement. X is the block's name with white space removed, hyphens and case kept,
  matched exactly (XSD 1.1 Part 2): `IsLatin-1Supplement`, not `IsLatin1Supplement`. The three
  surrogate blocks are not nameable (XSD 1.0 Appendix F).
- **An undefined block name** is an invalid expression (XF 3.1 5.6.1.5), as is any other pattern
  outside the syntax: err:FORX0002, processing-error (reading R24). That includes the Unicode 3.1
  names XML Schema 1.0 used and Unicode later replaced (`IsGreek`, `IsCombiningMarksforSymbols`,
  `IsPrivateUse`); the converter writes those in current names
  (→ converter-rewrites-superseded-block-names).
- **Every pattern is translated when it is evaluated.** Nothing in the regex syntax is a gap, so
  there is no check of literal patterns before evaluation; reading R38, which placed such a gap, is
  withdrawn.

**Why:** the translator in the vendored elementpath passes `\s` and `\w` outside a character class
straight to Python's `re`, where `\s` matches U+00A0 and `\w` matches `_`, both outside the XPath
definitions; with XSD 1.1 rules it also accepts an unknown block name, which XF 3.1 makes an
error. Importing a private module of `xacml-validator` from `acal-pdp` would also tie one package
to another's vendored internals. Block names need a table because Python's `unicodedata` carries
no block property. Exact matching follows XSD 1.1's own rule ("retaining hyphens and preserving
case distinctions"), not Unicode's loose matching. The owner chose to remove the pre-evaluation
check once block escapes were implemented, since nothing was left for it to find.
