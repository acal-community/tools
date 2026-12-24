---
{
  "date": "2026-12-23",
  "id": "xml-content-is-written-by-our-own-serializer",
  "index": "XML content is read with its prefixes (expat) and written by acal_core.xmltext, never ElementTree's canonicalize: every element keeps its in-scope namespaces (each binding that differs from its surroundings declared once, used or not; xmlns=\"\" where its surroundings have a default it lacks), attributes sorted, the result parsed again before it is returned; the XACML 4.0 reader reads a Body's content with its prefixes, and the writer declares no prefix around a Body",
  "kind": "decision",
  "level": "detail"
}
---
## xml-content-is-written-by-our-own-serializer (December 23, 2026)

XML content is written by `acal_core.xmltext`, a standard-library-only module that imports
nothing else from acal-core, so that it can stand alone. It replaces `ET.canonicalize` in the XACML
4.0 writer, in the XACML reader's text of a Body's content, and in the comparison helper.

- **Reading** with expat, prefixes reported, into its own small tree: every name keeps the
  prefix it was written with; comments and processing instructions are kept; a document type
  declaration is refused (such a document goes to base64 before it gets here).
- **Writing** by one rule: every element keeps its in-scope namespaces (the XML Infoset's
  [in-scope namespaces]). It declares exactly the bindings that differ from those around it,
  used by a name or not, since a value or text may use a prefix as a qualified name
  (`xsi:type="q:T"`) and no converter can see which do; a binding declared again alike is dropped;
  a prefix is a dict key, so no element declares one twice; `xmlns=""` is written where the
  element has no default namespace and its surroundings do. Writing into XACML 4.0 passes its
  default namespace as the surrounding binding, so the undeclaration follows from the parsed scope,
  never from the text of a start tag; going back, an `xmlns=""` that undoes nothing goes. At the
  document element of written text, every binding it had in scope is declared, those taken from
  outside the Body included (7.36). So content whose root inherits its carrier's default
  namespace (the XACML 4.0 namespace, or an XACML 1.x-3.0 context or policy namespace) declares
  it in the written text; the corpus's cross-version check normalizes the context namespace in
  content as it already did elsewhere.
- **No prefix around a Body.** XML 1.0 cannot undeclare a prefix, so the XACML 4.0 writer no
  longer declares the profile prefixes on the document element: each is declared on the topmost
  element that uses it, and an XPath `Namespaces` binding on the element that carries it. Attributes are
  sorted by namespace and local name; text escapes `&`, `<`, `>` and the carriage return,
  attribute values also `"`, tab, line feed and carriage return.
- **Checked:** what is written is parsed again, inside the surrounding bindings, before it is
  returned; text that would not parse raises, never reaches a file.
- **The XACML 4.0 reader** reads the source a second time with `xmltext` when a Body holds XML
  content, pairs the two trees element for element, and writes the content from the exact tree,
  so prefixes survive XACML 4.0 too; where the trees do not line up, a prefix is chosen from the
  element's scope, as before.
- **Kept as a test:** a seeded generator of XML content with nested, undeclared and rebound
  default namespaces, rebound prefixes, attributes in and out of namespaces, mixed text, comments
  and processing instructions, each document taken JACAL to XACML 4.0 to YACAL to XACML 4.0 to
  JACAL and compared, prefixes and each element's in-scope namespaces included, by comparisons
  built on the standard library's parsers.

**Why:** `ET.canonicalize` (CPython's standard library, in 3.12 and 3.15 alike) writes `xmlns` twice
on an element that follows a sibling undeclaring the default namespace and has an attribute
(`<r xmlns='urn:d'><a xmlns=''/><b x='1'/></r>`): output no XML parser reads, with exit 0.
ElementTree also forgets prefixes, and the test for whether the document element declared a
default namespace looked at the text of its start tag, which an attribute value could satisfy.
The owner chose to write a serializer of our own over checking the canonicalizer's output, since
the toolchain's conversions rest on processing the languages exactly; it is kept self-contained
so that it could become a project of its own if it proves robust.
