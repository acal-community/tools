---
{
  "date": "2026-07",
  "id": "acal-is-a-hub-not-a-xacml-dialect",
  "kind": "decision",
  "level": "principle"
}
---
## acal-is-a-hub-not-a-xacml-dialect (July 2026) (→ ADR-0001)

**The hub is ACAL itself, in every serialization it has or will have** — today XACML 4.0
(XML), YACAL (YAML), JACAL (JSON); tomorrow any further ACAL version or encoding, which joins
the hub by definition rather than by review.

**Everything else is a spoke, permanently.** XACML 2.0, XACML 3.0, ALFA, Cedar, AWS IAM,
Rego. Lineage confers nothing: XACML 1–3 are spokes, not "earlier hub." ACAL is a new,
independent endpoint that happens to have an XML serialization — it is not a dialect of XACML,
and the XML serialization being *called* XACML 4.0 is an accident of naming that has already
misled this codebase once.

Capability matrices hang off **dialects**, not languages; native dialects have no matrix at
all.

**WHY**: The registry originally had one `xacml` entry spanning 2.0–4.0, marked foreign. That
forced a single capability matrix to answer for three languages that differ enormously, and it
answered wrong: it asserted XACML "cannot express SharedVariableDefinition", which is true of
3.0 and false of 4.0 — the reader parses `<Bundle><SharedVariableDefinition>` natively. Since
the matrix is meant to be the export tool's precondition gate, an export tool built on it would
have refused to emit something it can emit perfectly well.

The code already believed the hub model before the registry did: `_remap` is False for V4_0
precisely because 4.0 identifiers are *already* ACAL URNs. The registry was the thing lagging.

Consequence worth stating plainly: **XACML 4.0 output is serialization, not export.** A
`writers/xacml.py` belongs beside the YACAL and JACAL writers. (→ xacml-writer-is-not-blocked)