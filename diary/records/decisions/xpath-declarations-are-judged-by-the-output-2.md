---
{
  "date": "2026-12-15",
  "id": "xpath-declarations-are-judged-by-the-output-2",
  "index": "Conversion drops an XPath declaration that governs nothing, converts XPath 1.0 to 2.0 where every governed expression means the same, and fails otherwise; validation always fails an unsupported declaration",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xpath-declarations-are-judged-by-the-output"
  ]
}
---
## xpath-declarations-are-judged-by-the-output-2 (December 15, 2026)

What matters on conversion is whether the outgoing policy conforms to the XPath profile's
versioning and means what the source meant:

- **Converting, nothing uses XPath:** an XPath version declaration is dropped silently. It
  governs nothing, and the output then asserts nothing.
- **Converting, XPath 2.0 is used:** XACML 3.0's XPath 2.0 identifier is translated to
  `https://www.w3.org/TR/xpath20/`. A nested policy that declares its own version is governed by
  that declaration, not its parent's.
- **Converting, XPath 1.0 is used:** converted to XPath 2.0, with a note, when every expression
  the declaration governs that the policy holds (selector Paths and `xpathExpression` literals)
  is a location path in the subset `readers/_xpath10.py` recognises: steps on the child,
  attribute, descendant, descendant-or-self, self and parent axes, name and wildcard tests,
  `text()`/`node()`/`comment()`, positive integer positional predicates, and existence or
  `=`/`!=` string-literal tests joined by `and`/`or`. Anything else fails, naming the construct.
  An `xpathExpression` designator (an expression that arrives in the request) fails, since it
  cannot be checked.
- **Converting, an unknown version:** an error.
- **Validating:** a hub document that declares an unsupported XPath version fails, whether or
  not it uses XPath (`xpath-version-supported`).

XACML 3.0 `xpathExpression` values are converted to the XPath profile's value (XPathCategory,
XPath, in-scope Namespaces); XACML 2.0 has no such type.

**Why:** a declaration on an incoming policy is not a problem so long as the outgoing policy
complies; a document being validated asserts what it says. Conversion must yield conformance or
failure, XPath included, so XPath 1.0 converts where it can and fails where it cannot. XPath 2.0's
listed differences from 1.0 (its Appendix I) all come from its type system: numeric and Boolean
conversions, arithmetic, function results, comparisons with numbers. On untyped XML, which a
request's Content is, the location-path subset selects the same nodes under both. Six AuthzForce
policies with selector paths and five with xpathExpression literals convert; one with invalid
XPath (`[?]`) fails, as the suite expects.
