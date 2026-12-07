---
{
  "date": "2026-12-07",
  "id": "xpath-declarations-are-judged-by-the-output",
  "index": "Conversion drops an XPath version declaration that governs nothing and fails only when XPath is used with a version ACAL lacks; validation always fails such a declaration.",
  "kind": "decision",
  "level": "detail"
}
---
## xpath-declarations-are-judged-by-the-output (December 7, 2026)

What matters on conversion is whether the outgoing policy complies with the XPath profile's
versioning, not what the incoming policy declared:

- **Converting, nothing uses XPath:** an XPath version declaration (XPath 1.0 or any other) is
  dropped silently. It governs nothing, and the output then asserts nothing.
- **Converting, XPath is used** (an attribute selector, an XPath function, an
  `xpathExpression` type anywhere the declaration governs): XACML 3.0's XPath 2.0 identifier is
  translated to `https://www.w3.org/TR/xpath20/`; XPath 1.0 or an unknown version is an error,
  since compliant output would mean rewriting the expressions. A nested policy that declares
  its own version is governed by that declaration, not its parent's.
- **Validating:** a hub document that declares an unsupported XPath version fails, whether or
  not it uses XPath (`xpath-version-supported`), because it asserts something inconsistent with
  the specification.

**Why:** the owner's rule: a declaration on an incoming policy is not a problem so long as the
outgoing policy complies; a document being validated is asserting what it says, so the
assertion itself must be correct. Many XACML 2.0/3.0 policies carry an XPath 1.0 declaration
as unused boilerplate.
