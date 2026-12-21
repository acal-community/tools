---
{
  "date": "2026-12-21",
  "id": "docs-lead-with-xacml-migration-and-acal-2",
  "index": "User-facing docs and CLI help lead with XACML 1.0-3.0 migration, conversion between the ACAL serializations and validation; ALFA and Cedar appear only as optional importers, marked alpha; further languages are being considered for the future",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "docs-lead-with-xacml-migration-and-acal"
  ]
}
---
## docs-lead-with-xacml-migration-and-acal-2 (December 21, 2026)

The documentation describes the toolchain by its purpose: migrating XACML 1.0–3.0 into ACAL,
converting between XACML 4.0, JACAL and YACAL, and validating every form of ACAL. The ALFA and
Cedar readers are described as optional importers in **alpha**: tested, but resting on many
decisions about how those languages map to ACAL that their implementers may not accept, and
needing further discovery before they count as supported (see
`optional-importers-are-separable-from-the-core`). Support for further languages is described
as being considered for the future.

- **Examples are XACML.** Where a doc needs an example (attribute and policy id bases,
  provenance, import-fidelity output), it uses an XACML source, not ALFA or Cedar. `--help`
  prose gives XACML examples only; the optional importers' formats still appear among the
  `--from` choices, which come from the registry.
- **Importer material is grouped.** Each README and `acal-core/docs/policy-language-expressiveness.md`
  keeps what is specific to ALFA or Cedar in one "optional importers" / "other policy languages"
  section, after the XACML material.
- **The expressiveness notes were corrected** where they had fallen behind the code: XACML 4.0 is
  written as well as read; XPath 1.0 converts within a location-path subset; ACAL keeps
  `IncludeInResult`; validating XACML 4.0 needs no commercial tooling. The XACML 3.0
  capability matrix had the same stale XPath statement and was corrected too.
- **Fidelity claims are bounded.** The docs say the report covers every difference the
  converter knows of, and that a converted policy is not shown to decide as its source in
  general: its Decision is compared with the expected one only for the OASIS and AuthzForce
  suites' own requests (→ pdp-decisions-are-checked-against-the-conformance-suites).

**Why:** a reader should find the core tasks first and see them described as the project's
purpose, without having to separate them from optional work. The stale expressiveness facts show
that prose describing behaviour drifts unless it is checked when the behaviour changes.
