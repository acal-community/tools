---
{
  "date": "2026-07",
  "id": "empty-fixture-directory-is-a-coverage-lie",
  "kind": "lesson",
  "level": "principle"
}
---
## empty-fixture-directory-is-a-coverage-lie (July 2026)

**Rule**: An empty fixture directory, or a supported format with no test referencing it, is
an untested code path wearing the costume of a tested one. Check that every value in a
version/format enum has at least one fixture exercising its *distinctive* branches — not just
the branches it shares with its siblings.

**Why**: `XACMLVersion` declared `V2_0`, `V3_0`, and `V4_0`, and the reader had genuine
4.0-only branches (no identifier remapping, `Target` as a BooleanExpression, unified
`NoticeExpression`, `PolicyReference`, no `PolicySet`). `tests/fixtures/xacml4/` was an
**empty directory** and no test mentioned 4.0. XACML 4.0 support was claimed in the README,
the docs, and the capability matrix — and never once executed.

It happened to work, which is the trap: a 4.0 document using only constructs shared with 3.0
converts correctly through the shared paths and looks fine, so nobody notices that the
4.0-specific paths have never run. The failure mode is not "the feature is broken", it is
"nobody knows whether the feature is broken." Writing the missing fixtures immediately
surfaced a shipped security-relevant bug in a *different* version.
(→ find-based-readers-drop-what-they-do-not-ask-for)