---
{
  "date": "2026-07",
  "id": "capability-claims-must-be-checked-against-the-reader",
  "kind": "lesson",
  "level": "principle"
}
---
## capability-claims-must-be-checked-against-the-reader (July 2026)

**Rule**: When authoring a capability/gap matrix from a prose design doc, verify each claim
against the *code that actually parses the language*. Prose describes intent; the reader
describes reality, and where they differ the reader is what ships.

**Why**: I wrote `capabilities/xacml.yaml` from the expressiveness doc and asserted
`SharedVariableDefinition: exportable: false` — "XACML has no cross-policy variable sharing."
The reader parses `<Bundle><SharedVariableDefinition>` and emits it correctly. The claim was
false for XACML 4.0, and the matrix is supposed to be the *export tool's precondition gate*,
so the error would have silently mis-gated export later.

The deeper cause was a modelling error, not a typo: one matrix was being asked to answer for
XACML 2.0, 3.0, and 4.0 at once, and those are not one language.
(→ acal-is-a-hub-not-a-xacml-dialect). A matrix keyed on something coarser than the thing whose
capability varies will be wrong, and wrong *silently*, because nothing executes prose.