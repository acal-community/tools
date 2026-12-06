---
{
  "date": "2026-07",
  "id": "strict-must-be-threaded-through-every-pass",
  "kind": "lesson",
  "level": "principle"
}
---
## strict-must-be-threaded-through-every-pass (July 2026)

**Rule**: In a multi-pass reader, `strict` must reach *every* pass. A disposition-(b)
construct whose warning fires in a pass that never received the flag will warn correctly and
then silently fail to escalate under `--strict`. Grep for `warnings.warn` and confirm each
call site can see `strict`.

**Why**: The ALFA `xpath` datatype is documented as "(b) warning / error under `--strict`" in
the gap table. It never errored. The warning is emitted during symbol collection (pass 1), and
`_collect_symbols(tree)` took no `strict` argument — only `AlfaTransformer` (pass 2) had
`_strict` and a `_warn_or_raise` helper. The escalation path did not exist for anything pass 1
detects, and the gap table's claim had been false since the feature shipped.

This is exactly the failure the project's no-silent-drops rule exists to prevent, and it hid
in plain sight because the *warning* worked perfectly — the default path behaved as
documented, so nothing looked broken. Only exercising `--strict` end-to-end on a
warning-eligible fixture exposed it. `--strict` is a security-relevant promise here: it is
what a user turns on when they need conversion to fail rather than approximate. Test the
escalation, not just the warning. (→ dsl-vs-format-is-the-first-fork-for-new-readers)