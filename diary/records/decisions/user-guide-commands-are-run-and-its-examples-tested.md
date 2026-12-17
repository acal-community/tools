---
{
  "date": "2026-12-16",
  "id": "user-guide-commands-are-run-and-its-examples-tested",
  "index": "The user guide lives in docs/guide/; its examples are written for it, every command is run in a fresh environment before it is documented, and a converter test keeps the examples converting as the pages show",
  "kind": "decision",
  "level": "detail"
}
---
## user-guide-commands-are-run-and-its-examples-tested (December 16, 2026)

Task-first user documentation lives in `docs/guide/`: setup, validation, converting XACML
1.x–3.0, and use cases. Its examples (`docs/guide/examples/`) are written for the guide, not
taken from a test corpus. Every command a page shows is run before it is documented, in a fresh
virtual environment with no local configuration and no specification checkout, and the output
shown is what it printed. `acal-converter/tests/test_cli.py` converts every example to all three
serializations and checks the notes and content changes the pages quote.

**Why:** the guide is for people outside the project, who will copy its commands as written. Run
that way, three claims in the first draft turned out wrong (a byte-identical round trip; detection
"failing" on a malformed file; one configuration file for every validator). A test on the
examples is what keeps the pages true as the converter changes.
