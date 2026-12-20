---
{
  "date": "2026-12-20",
  "id": "valid-fixtures-must-be-rechecked-when-the-text-changes-a-value-rule",
  "index": "Fixtures written against an earlier draft can encode rules the current text removed or forbids; recheck them against the text when a check is added",
  "kind": "lesson",
  "level": "detail"
}
---
## valid-fixtures-must-be-rechecked-when-the-text-changes-a-value-rule (December 20, 2026)

**Rule:** When a check is added from the current text, run it over every fixture first and read each
new failure against the text before touching the check. A fixture is evidence of the draft it was
written for, not of the current one.

**Why:** An external conformance sweep found that an invalid fixture encoded a rule CSD-02 removed
(octal integers in YACAL), and that six valid fixtures used typed String and Integer forms CSD-02
forbids (a typed String, an Integer typed object with a number). They passed because nothing checked
those rules; the fixtures, not the new checks, were wrong.
