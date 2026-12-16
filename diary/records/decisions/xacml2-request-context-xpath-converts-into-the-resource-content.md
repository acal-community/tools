---
{
  "date": "2026-12-16",
  "id": "xacml2-request-context-xpath-converts-into-the-resource-content",
  "index": "XACML 1.0/2.0 XPath over the request context (selector RequestContextPath, xpath-node-* string arguments) converts to XPath on the resource category's Content: exactly through ResourceContent, with a noted assumption for a foreign-namespace descendant path, refused otherwise",
  "kind": "decision",
  "level": "detail"
}
---
## xacml2-request-context-xpath-converts-into-the-resource-content (December 16, 2026)

XACML 1.0/2.0 evaluate XPath 1.0 over the whole request context, with `<Request>` as context node:
a selector's `RequestContextPath` (2.0 §5.42) and the string arguments of `xpath-node-count`,
`-equal` and `-match` (§A.3.15). ACAL evaluates XPath from the document node of one category's
Content, and the request reader turns `<ResourceContent>` into the resource category's Content.
One shared rule (`_context_path` in `readers/xacml.py`) converts such a path:

| Path | Becomes | |
|---|---|---|
| through ResourceContent (`./ctx:Resource/ctx:ResourceContent/md:a`, from `/ctx:Request`, or `//ctx:ResourceContent/...`) | the part after ResourceContent, on the resource Content | exact |
| a descendant path whose first step is a foreign-namespace name (`//md:a/...`) | the same path, on the resource Content | converted with a note of its assumption, that the request holds XML in that namespace only inside ResourceContent (an `AttributeValue` may also hold XML, and 2.0 §6.4 asks such a path to name ResourceContent); refused under `--strict` |
| anything else (into the request's own elements: `/`, `.`, its Attributes) | | refused: ACAL has no XML view of the request |

The result must also be in the XPath 1.0 subset that means the same under XPath 2.0. A selector
becomes an XPath selector on the resource category; a function argument must be a string
literal and becomes an `xpathExpression` on it (one computed at evaluation time is refused).

`xpath-node-count` and `xpath-node-equal` mean the same in both (distinct nodes, node identity).
`xpath-node-match` is ancestor-first in XACML and candidate-first in ACAL, so its arguments are
swapped. Its descendant test also differs: XACML 2.0 counts "any attribute and element node
below", ACAL descendants (elements, text and comments, not attributes). They agree when the
second XACML argument selects only elements; a last step on the attribute axis or a `text()`,
`comment()` or `node()` test is a results-tier change (→ xacml-semantic-changes-are-tiered).

**Why:** conversion must yield conformance or failure, with assumptions noted. A path into the
resource content means the same on the resource Content; a descendant path does under a stated
assumption, so it converts with that assumption in the note. A path into the request's own
elements has nothing in ACAL to select.
