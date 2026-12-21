---
{
  "date": "2026-12-21",
  "id": "check-what-a-glob-matches-before-removing-files",
  "index": "Before moving or deleting files by a glob, list what it matches; name files exactly when only some are meant",
  "kind": "lesson",
  "level": "detail"
}
---
## check-what-a-glob-matches-before-removing-files (December 21, 2026)

**Rule:** before a glob moves or deletes files, list what it matches, and name the files
exactly when only some of a family are meant.

**Why:** while new decision records were set aside to split a commit, `pdp-*.md` also matched the
existing, tracked `pdp-api-schema-filters-are-kept-current-by-tests.md` and deleted it. It was
restored from git before the commit, but only because the diff showed an unexpected deletion.
