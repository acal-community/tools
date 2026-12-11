---
{
  "date": "2026-12-10",
  "id": "xacml-reading-and-validation-are-pure-python",
  "index": "XACML is read with stdlib ElementTree and validated with vendored xmlschema: no XSLT, Java or Saxon anywhere",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "xacml-converter-pure-python"
  ]
}
---
## xacml-reading-and-validation-are-pure-python (December 10, 2026)

XACML is read in pure Python with `xml.etree.ElementTree` (stdlib), and XACML 4.0 is validated
in pure Python with vendored copies of `xmlschema` and `elementpath`. The toolchain has no XSLT,
no Java runtime and no Saxon dependency.

**Why:** The original issue author suggested XSLT because XACML is XML, and an early belief
that XSD 1.1 validation needed commercially licensed Saxon EE made Java seem necessary. A
reader only parses elements and attributes, which the stdlib does for any well-formed XML. XSD
1.1 validation turned out not to need Saxon either
(→ xacml-validator-validates-xsd11-with-xmlschema). Pure Python keeps every tool in one
ecosystem and pipeline: `--validate` runs a validator straight after conversion.
