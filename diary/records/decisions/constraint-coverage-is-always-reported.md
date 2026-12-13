---
{
  "date": "2026-12-12",
  "id": "constraint-coverage-is-always-reported",
  "index": "Every validator reports how many constraints it evaluated and skipped; one invocation validates one document",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "constraint-coverage-always-surfaced"
  ]
}
---
## constraint-coverage-is-always-reported (December 12, 2026)

`evaluate()` returns `(issues, total, evaluated, skipped)`, and `ValidationResult` carries the
three counters. Both human and JSON output always include a constraint coverage line when
constraints ran. A validator validates one document per invocation; validating many is left
to the caller (a shell loop, `xargs`).

**Why:** Some constraints cannot always be evaluated from the document alone. The two
argument data-type agreement rules, for example, compare a reference's arguments with the
referenced definition's parameters. They resolve a definition held in the same document, but a
reference to one in another file cannot be checked unless `--include` supplies it. Without an
explicit coverage line, users get no signal that their document received only partial
semantic validation, which is unacceptable for tools meant to be the gold standard. Keeping
each invocation to one document means each produces a complete, accurate verdict. The tool's
job is to report truthfully; orchestration is the caller's
(→ validators-check-schema-then-catalog-with-three-exit-codes).
