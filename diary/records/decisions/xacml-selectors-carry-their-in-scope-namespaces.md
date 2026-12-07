---
{
  "date": "2026-12-07",
  "id": "xacml-selectors-carry-their-in-scope-namespaces",
  "index": "XACML attribute selectors convert to XPathAttributeSelector carrying every prefixed in-scope namespace binding; a foreign default namespace is reported, not carried.",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-selectors-carry-their-in-scope-namespaces (December 7, 2026)

An XACML 3.0 `<AttributeSelector>` (or XACML 4.0 `<XPathAttributeSelector>`) converts to the
XPath profile's `XPathAttributeSelector`, keeping `ContextSelectorId`. Its `Namespaces` map holds
**every prefixed namespace binding in scope** at the selector element, including those declared
on ancestors, minus `xml`. The reader records in-scope bindings while parsing, because
ElementTree discards `xmlns` declarations.

The default namespace is not carried. When the in-scope default is something other than the
document's own XACML namespace, the reader warns (an error under `--strict`).

**Why:** YACAL and JACAL have no XML namespaces; the profile's per-selector `Namespaces` map is
the only place a Path's prefix bindings can live. Carrying all of them avoids guessing usage
from XPath text, which could miss one, and an unused binding is harmless. The default namespace
in an XACML document is normally the XACML namespace itself, and binding unprefixed Path names
to it would change what they select; whether XACML ever gave unprefixed Path names a foreign
default is not settled, so that case is reported rather than guessed. XACML 2.0 selectors
(XPath 1.0 over the whole request context) have no faithful translation and are refused.
