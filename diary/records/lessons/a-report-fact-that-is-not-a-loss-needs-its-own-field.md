---
{
  "date": "2026-12-07",
  "id": "a-report-fact-that-is-not-a-loss-needs-its-own-field",
  "index": "Every reader UserWarning becomes a lossy report note and may raise under --strict; a fact that is not a loss needs its own report field.",
  "kind": "lesson",
  "level": "detail"
}
---
## a-report-fact-that-is-not-a-loss-needs-its-own-field (December 7, 2026)

**Rule:** Before reporting something through a reader warning, decide whether it is a loss.
`load_with_report` files every `UserWarning` as a lossy note, and readers escalate warnings
under `--strict`. A fact that is not a loss belongs in its own `ConversionReport` field, like
`source_symbols` and `attribute_ids`.

**Why:** The plan was a "plain note" for each attribute id the Cedar reader makes up. There is
no plain note: each would have marked the conversion lossy, and under `--strict` refused every
Cedar policy that reads an attribute, although Cedar has no ids to lose.
