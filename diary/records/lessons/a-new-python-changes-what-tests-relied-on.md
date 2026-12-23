---
{
  "date": "2026-12-22",
  "id": "a-new-python-changes-what-tests-relied-on",
  "index": "Moving to a new Python can change standard-library behaviour a test relied on without saying so: run every suite on it and explain each changed count, not only each failure",
  "kind": "lesson",
  "level": "detail"
}
---
## a-new-python-changes-what-tests-relied-on (December 22, 2026)

**Rule:** Moving to a new Python version, run every suite on it and account for every difference
from the old interpreter: each failure, and each changed count of passes and skips. A test can
lean on standard-library behaviour that the release notes describe only in passing.

**Why:** moving acal-pdp to Python 3.15 changed three things the suites relied on, none of them
related to the work at hand:

- **JSON nesting.** 3.15's `json` follows nesting until the C stack runs out, not to the
  recursion limit, so a 20,000-deep document that 3.12 refused at parsing now reached the
  evaluator, which crashed with a traceback copying it; a validator test that meant to reach the
  parser's limit no longer did. Fixed by refusing what the evaluator cannot follow and by a depth
  beyond every parser.
- **Literal glob names on a case-insensitive disk.** Since 3.13 a literal name in `glob`/`rglob`
  is matched through the file system, so on macOS `rglob("Response.xml")` found eight
  `response.xml` cases that Linux CI never sees: the pass count was unchanged and only the skip
  count moved, 91 to 99.
- **`iterparse` given a path** now raises a ResourceWarning when the iterator is collected
  unless it was closed explicitly, even after it was read to the end (the file is closed; the
  warning is not). A test that recorded every warning caught one from another test's parser
  through a temporary path that happened to hold the word it was checking for. The warnings were
  first blamed on the vendored xmlschema, which passes open files and never triggers it; a probe
  of every call found the three that passed a path. Opening the file and passing the file object
  removes them on every version.

The skip count was the only sign of the second. A difference in counts nobody explains is a
difference in what is being tested.
