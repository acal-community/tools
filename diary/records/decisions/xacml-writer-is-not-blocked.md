---
{
  "date": "2026-07",
  "id": "xacml-writer-is-not-blocked",
  "kind": "decision",
  "level": "principle"
}
---
## xacml-writer-is-not-blocked (July 2026)

An XACML 4.0 writer is not blocked by Saxon EE licensing, and is not part of the hard
`acal-export` problem.

**WHY**: The expressiveness doc claimed XACML output was blocked because the toolchain for
authoritative XML generation (Saxon EE) is commercially licensed. That is the same conflation
this project already caught once for *reading* (→ xml-parsing-vs-xml-schema-validation): Saxon
EE is required to **validate** XML against XSD 1.1, not to **write** it. Generating XACML 4.0
XML is `ElementTree`, exactly as parsing it is.

Two payoffs make this worth doing early: it enables `XACML 4.0 → YACAL → XACML 4.0` round-trip
tests, which are the strongest correctness check available to this codebase and are currently
impossible to write; and it closes GitHub issue #1 (XACML 3.0 → XACML 4.0), which is just
import-a-spoke then serialize-the-hub, and was wrongly believed to depend on the export tool.