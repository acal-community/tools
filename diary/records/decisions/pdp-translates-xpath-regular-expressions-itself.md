---
{
  "date": "2026-12-21",
  "id": "pdp-translates-xpath-regular-expressions-itself",
  "index": "acal-pdp evaluates C.3.13's fn:matches with its own translator from the XPath 3.1 regex syntax to explicit code point sets, not the elementpath copy xacml-validator vendors; Unicode block escapes are a gap, checked before evaluation where the policy writes the pattern",
  "kind": "decision",
  "level": "detail"
}
---
## pdp-translates-xpath-regular-expressions-itself (December 21, 2026)

The regular-expression functions of ACAL Core Annex C.3.13 are `fn:matches` of XPath and XQuery
Functions and Operators 3.1 (Section 5.6.3) with no flags. `acal-pdp` evaluates them with its own
module (`acal_pdp/regex.py`). It parses the XPath 3.1 regex syntax (XML Schema's, with anchors,
reluctant quantifiers, groups and back-references) and writes a Python pattern in which every
character class, `\s`, `\w`, `\d`, `\i`, `\c`, `.` and the categories included, is an explicit
set of code point ranges. `$` is the end of the whole string. A match anywhere in the input counts.

- A Unicode block escape (`\p{IsBasicLatin}`) is not implemented: it is a gap.
- A pattern the policy writes as a literal (directly, or in a `string-bag` of literals a
  higher-order function applies a `*-regexp-match` to) is translated when the policy is checked
  before evaluation, so a gap in it makes the whole policy Indeterminate, as an unimplemented
  function does.
- A pattern that arrives only at evaluation, from an attribute or a variable, is translated
  then, and its gap is that expression's Indeterminate (README reading R38).
- An invalid expression (XF err:FORX0002) is processing-error (R24).

**Why:** the translator in the vendored elementpath passes `\s` and `\w` outside a character
class straight to Python's `re`, where `\s` matches U+00A0 and `\w` matches `_`, both outside
the XPath definitions; with XSD 1.1 rules it also accepts an unknown block name, which XF 3.1
makes an error. Importing a private module of `xacml-validator` from `acal-pdp` would also tie
one package to another's vendored internals. The CSD-02 schemas' own pattern facets write
explicit character classes, so the validators are not affected today.
