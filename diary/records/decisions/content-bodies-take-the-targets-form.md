---
{
  "date": "2026-12-23",
  "id": "content-bodies-take-the-targets-form",
  "index": "A Content Body keeps its source form in the document model and is given the target's 7.36 form when written (acal_core.content): text kept, JSON numbers exact, YAML moved as its node graph, XML comments and processing instructions kept, base64 where the target cannot hold the document; an omitted MediaType keeps the source's default and is stated where the target's differs; other media types carried as they are, native data refused for XACML 4.0",
  "kind": "decision",
  "level": "detail"
}
---
## content-bodies-take-the-targets-form (December 23, 2026)

ACAL Core 7.36: "A converter that moves a Body to another representation SHALL keep base64 as
base64, and otherwise SHALL write the target's form from the table above, or base64 where that
form cannot hold the document ... When both forms are text, the converter keeps the text. When one
form is native, the other holds the same data: for JSON, ... numbers with the same exact value; for
YAML, the same node graph; for XML, the same infoset."

- **The model keeps a Body in its source form.** Native JSON from JACAL is a dict or list whose
  numbers are `JsonNumber`s, their exact text (`acal_rules.json_text`); a native YAML Body from
  YACAL is `NativeYaml`, the YAML text of its node graph, composed and never constructed; every
  text form is a str. The XACML 4.0 reader no longer parses JSON text.
- **The writers give each Body the target's form** (`acal_core.content.prepare`, called by every
  writer): text to text keeps the text; native JSON written as text keeps exact numbers and
  escapes U+FFFE, U+FFFF and surrogates; YAML moves as its node graph (the YACAL writer splices
  it in), a folded scalar written double-quoted, the same value, since one written back folded can
  lose a line break; XML text going into XACML 4.0 keeps the comments and processing instructions
  inside its document element, and gets `xmlns=""` unless its document element declares a default
  namespace, so that no name in it joins XACML 4.0's; the XACML 4.0 reader keeps those comments and
  instructions, and the line feeds, tabs and carriage returns in attribute values, when it writes
  the element back as text.
- **Base64 where the target's form cannot hold the document:** YAML text with an explicit tag, an
  anchor or an alias going to YACAL; JSON text holding a character XML cannot carry going to XACML
  4.0; XML with a document type declaration, or a comment or processing instruction outside its
  document element, going to XACML 4.0 (its Body holds the one child element).
- **An omitted MediaType keeps its meaning.** It is the source representation's default
  (application/json in JACAL, application/yaml in YACAL, application/xml in XACML 4.0); the writers
  are told the source (`write(..., source=)`), and the output states MediaType when that default is
  not the target's. A stated MediaType is always kept, so a document converted to its own format
  comes back as it was. Without a source an omitted MediaType has no known meaning, and writing
  such content is refused (`ContentFormError`), never guessed; `acal_core.convert` and
  `acal-convert` pass the source they read.
- **Other media types are a profile's to define**, as the validators treat them: a string Body is
  carried as it is; native data moves as the same data between JACAL and YACAL and is refused for
  XACML 4.0 (`ContentFormError`, naming the media type). That includes `+json` types, which the
  XACML 4.0 reader used to parse.

**Why:** the converter wrote the model as it read it, so JSON content went into YACAL as a native
mapping, into JACAL from YACAL as a string, and YAML content the same way round: output the
target's own validator rejected. An omitted MediaType took the target's default, silently turning
JSON content into YAML content in a document that still validated. Numbers went through floats
(`1E400` became `Infinity`, which is not JSON), and comments, processing instructions and
document type declarations in XML content were lost or mangled. The owner approved writing the
target's form for every pair, keeping a stated MediaType (otherwise a document would not come
back as it was from a conversion to its own format), and treating media types outside the three as
the validators do.
