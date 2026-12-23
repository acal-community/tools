---
{
  "date": "2026-12-23",
  "id": "xml-text-escapes-carriage-returns",
  "index": "The XACML 4.0 writer writes a carriage return in any character content as &#13; (as it already did in attributes), the XACML reader keeps it when it rebuilds XML content as text, and the writer refuses, naming it, a character XML cannot carry at all, instead of writing XML no processor will read",
  "kind": "decision",
  "level": "detail"
}
---
## xml-text-escapes-carriage-returns (December 23, 2026)

The XACML 4.0 writer escapes a carriage return as `&#13;` in every element whose content is text:
values, descriptions, status messages, notice values, content bodies. Attributes already had it,
with line feed and tab. A character XML 1.0 cannot carry at all (a control character other than
tab, line feed and carriage return, U+FFFE, U+FFFF, a lone surrogate) is refused with an
`XACMLWriterError` naming it: there is no XACML 4.0 form of such a string. JACAL and YACAL, which
can escape it, still write it. The XACML reader, which rebuilds the XML content of a Body or a
Content as text, writes a carriage return in it as a reference too, so the text, parsed again,
keeps it.

**Why:** an XML processor reads a raw carriage return as a line feed (XML 1.0 Section 2.11), so a
string holding one changed through XACML 4.0 and back, which can change a comparison: a request
value, a policy literal, content text. ACAL Core 7.36 states the rule for content ("A character
that the carrier would alter is written with the carrier's escape (for example `&#13;` for a
carriage return in XML character content)"), and hub conversion being lossless (→
acal-is-a-hub-not-a-xacml-dialect) asks the same of every string. A character XML cannot hold was
written raw, giving output that no XML processor reads; refusing it by name is the honest answer.
