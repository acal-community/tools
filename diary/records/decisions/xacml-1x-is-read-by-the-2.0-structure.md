---
{
  "date": "2026-12-16",
  "id": "xacml-1x-is-read-by-the-2.0-structure",
  "index": "XACML 1.0 and 1.1 (one namespace, dialect xacml-1.x) are read by the XACML 2.0 structure plus what 1.x differs by: Any* sections, a Condition that is an Apply, no Version, three renamed identifiers, function:present refused",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-1x-is-read-by-the-2.0-structure (December 16, 2026)

XACML 1.0 and 1.1 share the namespaces `urn:oasis:names:tc:xacml:1.0:policy` and `:context`, so
they are one dialect, `xacml-1.x` (`XACMLVersion.V1_X`), with its own capability matrix. A
comparison of the 1.0 schemas with the 2.0 ones shows 1.0 is a subset of 2.0 apart from a few
constructs, so the reader takes the XACML 2.0 path for both (`_BEFORE_3`), plus:

| XACML 1.x | Converts to |
|---|---|
| `AnySubject` / `AnyResource` / `AnyAction` | no constraint (a section with no items) |
| a `<Condition FunctionId>` (ApplyType in 1.x) | the Apply it is |
| no policy Version | `1.0`, XACML 2.0's default for an absent Version, with one note |
| `regexp-string-match` | `string-regexp-match` (1.0 A.14.13 and 2.0 A.3.13 define them in the same words), then ACAL's swapped order |
| the undated XQuery duration type URIs | the dated ones 1.1 and 2.0 use (`XACML1_RENAMES`) |
| `function:present` | refused: in 1.0's identifier table, defined nowhere |

Required attributes are checked from the 1.0 schemas (a 1.x Condition requires its FunctionId),
and request-context XPath converts as for 2.0
(→ xacml2-request-context-xpath-converts-into-the-resource-content). The qualify steps cover
the dialect, and a test requires every XACML spoke dialect to be in their sets.

**Why:** the release is to cover every earlier XACML version unless one has to be excluded for a
stated technical reason, and none was found. The OASIS 1.0/1.1 and 2.0 conformance suites expect
identical responses for every test (374), and converting each test's 1.x and 2.0 documents gives
identical ACAL for every pair both convert (705), apart from differences in the suites
themselves (reused ids, rewritten tests, whitespace in content).
