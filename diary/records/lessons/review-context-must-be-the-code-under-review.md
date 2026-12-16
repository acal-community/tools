---
{
  "date": "2026-12-16",
  "id": "review-context-must-be-the-code-under-review",
  "index": "Regenerate what a reviewer is shown from the current code before every review round; a snapshot taken before the fixes makes the round judge code that no longer exists",
  "kind": "lesson",
  "level": "detail"
}
---
## review-context-must-be-the-code-under-review (December 16, 2026)

**Rule:** before every round of an external review, regenerate the supporting material (code
excerpts, tables) from the current tree, and check that it shows the fixes being judged.

**Why:** the second round of a red-team review was sent code excerpts snapshotted before the
first round's fixes. Both reviewers judged every fix "not present" against code that no longer
existed, and raised a dozen duplicate findings; a whole round was spent on it. The excerpt files
were separate from the artifact, so revising the artifact in place did not refresh them.
