---
{
  "date": "2026-06",
  "id": "xacml-converter-pure-python",
  "kind": "decision",
  "level": "principle"
}
---
## xacml-converter-pure-python (June 2026)

The XACML → YACAL converter is implemented in pure Python using `xml.etree.ElementTree` (stdlib), with no XSLT, no Java, and no Saxon dependency.

**Why:** The issue author (Cyril Dangerville) suggested XSLT because XACML is XML. The prior lesson about Saxon EE licensing made Java/XSLT seem necessary, but that concern only applies to XML *schema validation* (checking input against XSD 1.1). A *converter* only needs to *parse* XML elements and attributes, which Python's stdlib handles for any well-formed XML regardless of version. Pure Python keeps the tool in the same ecosystem as `yacal-validator`, enabling direct pipeline integration (`--validate` flag calls yacal-validator after conversion), and eliminates a Java runtime dependency. (→ saxon-he-schema-not-licensed)