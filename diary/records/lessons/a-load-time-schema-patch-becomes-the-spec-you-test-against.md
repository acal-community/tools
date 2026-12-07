---
{
  "date": "2026-12-06",
  "id": "a-load-time-schema-patch-becomes-the-spec-you-test-against",
  "index": "A schema patched at load time silently replaces the published one in every test",
  "kind": "lesson",
  "level": "detail"
}
---
## a-load-time-schema-patch-becomes-the-spec-you-test-against (December 6, 2026)

**Rule**: When the specification under test changes, rerun the suite with every local schema
patch disabled before trusting a green result. A patch that replaces a definition makes the
validator check the patch, not the specification, and fixtures written to pass will match the
patch.

**Why**: Adapting yacal fixtures to CSD-02's XPath profile produced a passing suite with
`AttributeSelector: {XPathAttributeSelector: ...}`. CSD-02 has no `AttributeSelector` wrapper.
The wrapper existed only because a load-time patch redefined `AttributeSelectorTypeTree`. The
spec's own example (and the jacal fixtures, unpatched) used the bare profile key. Disabling
the patches showed which tests depended on them. The fix was to remove the patches and correct
the fixtures. (→ validators-use-the-published-schemas-as-published)
