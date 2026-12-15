---
{
  "date": "2026-12-15",
  "id": "yacal-writer-never-wraps-lines",
  "index": "The YACAL writer never wraps long strings: ruamel.yaml's wrapping could change a string's content",
  "kind": "decision",
  "level": "detail"
}
---
## yacal-writer-never-wraps-lines (December 15, 2026)

The YACAL writer sets ruamel.yaml's line width to its maximum, so no scalar is ever folded across
lines. Long lines are the price.

**Why:** ruamel.yaml (0.19.1) can fold a long double-quoted scalar straight after an escape such as
`\t` without a `\` continuation; a reader then turns that line break into a space, and the string
has changed. Whether it happens depends on where the wrap falls, so on indentation depth. Writing
a hub serialization is lossless by definition, and the cross-serialization comparison of the
AuthzForce corpus found one Description changed this way. A test sweeps whitespace-heavy strings
across twelve depths, and fails without the setting.
