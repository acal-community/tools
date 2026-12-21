---
{
  "date": "2026-12-20",
  "id": "run-an-oracle-through-the-path-the-command-runs",
  "index": "Run an independent check through the same path the command runs (detection, validation, reading), not through an in-memory shortcut",
  "kind": "lesson",
  "level": "detail"
}
---
## run-an-oracle-through-the-path-the-command-runs (December 20, 2026)

**Rule:** a check against an outside oracle goes through the same path users run: write the
documents out, then detect, validate and read them as the command does. An in-memory shortcut
tests something nobody runs.

**Why:** the first version of the conformance-suite decision check evaluated the converter's
in-memory model with validation off. It reported as a disagreement a case whose conversion the
validators reject, which `acal-evaluate` would refuse, and it exercised none of the readers.
Routed through the loader and all three serializations, that case is refused as the command
refuses it, and every case decides identically in JACAL, YACAL and XACML 4.0.
