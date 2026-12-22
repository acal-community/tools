---
{
  "date": "2026-12-21",
  "id": "test-a-borrowed-regex-translator-against-the-dialects-definitions",
  "index": "Before reusing a library that translates one regular expression dialect into another engine's, test its shortcut escapes and anchors (\\s, \\w, ., $) against the source dialect's definitions, outside and inside character classes",
  "kind": "lesson",
  "level": "detail"
}
---
## test-a-borrowed-regex-translator-against-the-dialects-definitions (December 21, 2026)

**Rule:** a translator from one regex dialect to another engine's is only as good as its handling
of the constructs whose meaning differs between the two. Before reusing one, test `\s`, `\w`,
`\d`, `.`, `^` and `$` against the source dialect's definitions, each both outside and inside a
character class, and an invalid pattern of each kind the source forbids.

**Why:** the elementpath translator vendored for `xacml-validator` looked complete (XPath mode,
categories, blocks, class subtraction) and passed the obvious cases. Ten probes showed it hands
`\s` and `\w` outside a class to Python unchanged, so `\s` matched a no-break space and `\w` an
underscore, and that it accepts an unknown block name under XSD 1.1 rules. Inside a class the
same escapes were expanded correctly, which is why a single test could not show it
(→ pdp-translates-xpath-regular-expressions-itself).
