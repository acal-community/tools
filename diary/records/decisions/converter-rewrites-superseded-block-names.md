---
{
  "date": "2026-12-22",
  "id": "converter-rewrites-superseded-block-names",
  "index": "XACML 1.0-3.0 and ALFA patterns that use the Unicode 3.1 block names IsGreek, IsCombiningMarksforSymbols or IsPrivateUse are written as the same characters in current names, a content change local to the policy; \\P{IsPrivateUse} inside a class is refused; other strings holding them get a note; hub input is never rewritten",
  "kind": "decision",
  "level": "detail"
}
---
## converter-rewrites-superseded-block-names (December 22, 2026)

XACML 1.0-3.0 and ALFA regular expressions are XML Schema 1.0's, whose block names come from
Unicode 3.1. Three of those names no longer exist in ACAL's Unicode (XSD 1.1 Part 2 lists them as
superseded), so a converted policy that kept them would evaluate to processing-error
(XF 3.1 5.6.1.5). The XACML and ALFA readers (`acal_core/readers/_regex_blocks.py`) write each as
the same set of characters in current names:

| Unicode 3.1 name | Ranges (XSD 1.1) | Written as |
|---|---|---|
| `IsGreek` | 0370..03FF | `IsGreekandCoptic` |
| `IsCombiningMarksforSymbols` | 20D0..20FF | `IsCombiningDiacriticalMarksforSymbols` |
| `IsPrivateUse` | E000..F8FF, F0000..FFFFD, 100000..10FFFD | a class of `\p{IsPrivateUseArea}` and the two supplementary ranges as literal characters |

- **Where.** A pattern the policy writes: the second argument of a `*-regexp-match`, a literal in
  the bag a higher-order function applies one to, or the literal (or `string-bag`) a variable
  referenced there is defined as, looked up in the innermost rule or policy defining it.
- **Reported** as a content change of kind `regular expression`, old and new, local to the policy:
  nothing outside it changes. `--strict` refuses it.
- **Refused:** `\P{IsPrivateUse}` inside a character class, which has no exact rewrite.
- **Not rewritten, with a conversion note** (refused under `--strict`): any other string literal
  that still names one of these blocks, since its use is not known.
- **Not rewritten at all:** a pattern that arrives in a request, and any hub input (XACML 4.0,
  JACAL, YACAL), where an old name is the document's own error and conversion is lossless.
- Block names Unicode kept but whose ranges it later extended (`Specials`, `HangulSyllables` and
  others) keep their names: XSD 1.0 left the Unicode version open.

**Why:** the owner chose one Unicode version for the hub (→ pdp-uses-one-unicode-version) over
accepting the old names in the PDP. XSD 1.1 encourages processors to accept them "for
compatibility", but that would make the PDP a second Unicode version. The old names belong to the
spokes' syntax, so translating them is the converter's job (→ acal-is-a-hub-not-a-xacml-dialect).
`IsPrivateUse` is written with literal ranges because later Unicode's supplementary private use
blocks run to FFFFF and 10FFFF, which the Unicode 3.1 block did not hold; escapes alone would widen
it.
