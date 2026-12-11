---
{
  "date": "2026-12-09",
  "id": "a-local-spec-checkout-is-read-in-place-not-cached",
  "index": "A cache keyed by source identity serves stale schemas; read a local spec checkout in place, and trust only empty-cache runs",
  "kind": "lesson",
  "level": "principle",
  "supersedes": [
    "a-content-blind-cache-makes-a-test-suite-lie"
  ]
}
---
## a-local-spec-checkout-is-read-in-place-not-cached (December 9, 2026)

**Rule:** A cache keyed by *source identity* (path, URL, branch) but not by *content* serves
stale results after the source changes. A test suite that reads through such a cache reports
results that are not true, in either direction. Three consequences:

- Verify anything cache-backed with the cache cleared.
- Treat CI's empty-cache runner as the trustworthy signal.
- Read a local spec checkout in place and never copy it into a cache. Copying a local
  directory buys nothing and goes stale silently. All three validators now read local
  sources in place. A downloaded copy is cached only under an immutable reference, the
  pinned release's commit (→ validators-default-to-the-pinned-spec-release).

**Why:** It has happened twice.

- **July.** Warm-cache runs reported `yacal 88/88, jacal 90/90` for a whole session. A fresh
  cache showed 85/88 and 82/90, hiding two real drifts.
- **December.** The cache entry for the plain spec checkout path still held the July copies.
  A run that went through it reported 58 yacal and 11 jacal failures that did not exist.
  Earlier runs had used a different spec path, so they hit a different entry. Moving that one
  stale entry aside restored 161/161 and 168/168. The failures looked exactly like spec drift.
  A deterministic validator gives no hint that a cache is involved.

(→ empty-fixture-directory-is-a-coverage-lie)
