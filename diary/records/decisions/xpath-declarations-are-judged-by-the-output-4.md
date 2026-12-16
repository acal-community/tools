---
{
  "date": "2026-12-16",
  "id": "xpath-declarations-are-judged-by-the-output-4",
  "index": "Conversion drops an XPath declaration that governs nothing, converts XPath 1.0 (either spelling; undeclared in XACML 1.0/2.0) to 2.0 where every governed expression is in a location-path subset that means the same under stated preconditions, and fails otherwise; validation always fails an unsupported declaration",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "xpath-declarations-are-judged-by-the-output-3"
  ]
}
---
## xpath-declarations-are-judged-by-the-output-4 (December 16, 2026)

What matters on conversion is whether the outgoing policy conforms to the XPath profile's
versioning and means what the source meant:

- **Converting, nothing uses XPath:** an XPath version declaration is dropped silently.
- **Converting, XPath 2.0 is used:** XACML 3.0's XPath 2.0 identifier is translated to
  `https://www.w3.org/TR/xpath20/`. A nested policy that declares its own version is governed by
  that declaration, not its parent's.
- **Converting, XPath 1.0 is used:** converted to XPath 2.0, with a note, when every expression
  the declaration governs that the policy holds (selector Paths and `xpathExpression` literals)
  is a location path in the subset `readers/_xpath10.py` recognises: steps on the child,
  attribute, descendant, descendant-or-self, self and parent axes, name and wildcard tests,
  `text()`/`node()`/`comment()`, positional predicates written in ASCII digits and within
  1 .. 2^53−1, and existence or `=`/`!=` string-literal tests joined by `and`/`or`. Anything
  else fails, naming the construct. An `xpathExpression` designator fails, since it cannot be
  checked.
- **XPath 1.0's identifier** is accepted in both spellings: the W3C's `REC-xpath-19991116`
  (XACML 3.0) and `Rec-xpath-19991116`, which XACML 1.0 and 2.0 write.
- **XACML 1.0/2.0 with no declaration:** XPath 1.0, the only version they know, if anything
  uses XPath; the output declares XPath 2.0 as above, without which ACAL evaluates no selector.
  Their request-context XPath converts by
  xacml2-request-context-xpath-converts-into-the-resource-content.
- **Converting, an unknown version:** an error.
- **Validating:** a hub document that declares an unsupported XPath version fails, whether or
  not it uses XPath (`xpath-version-supported`).

The subset selects the same nodes under both versions **under these preconditions**, stated in
the code and in each conversion note: the request Content is untyped (neither XACML nor ACAL's
XPath profile types it, so this is an assumption; on schema-typed Content a string test may
compare typed values differently); the same tree, context node and namespace bindings, with no
default element namespace; codepoint string comparison.

XACML 3.0 `xpathExpression` values are converted to the XPath profile's value (XPathCategory,
XPath, in-scope Namespaces); XACML 2.0 has no such type.

**Why:** conversion must yield conformance or failure, XPath included, so XPath 1.0 converts
where it can, with a note, and fails where it cannot. Of the incompatibilities XPath 2.0 lists
(its Appendix I), those bearing on a location path come from its type system or its static
context (a default element namespace); the subset avoids the first, and the preconditions
exclude typed node values and a default namespace. Positional predicates are bounded where
XPath 1.0's double and XPath 2.0's integer agree.
