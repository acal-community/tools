---
{
  "date": "2026-07",
  "id": "a-content-blind-cache-makes-a-test-suite-lie",
  "kind": "lesson",
  "level": "principle"
}
---
## a-content-blind-cache-makes-a-test-suite-lie (July 2026)

**Rule**: A cache keyed by *source identity* (path, URL, branch) but not by *content* will serve
stale results after the source changes — and if a test suite reads through it, the suite reports
green on the developer's machine while failing on a clean one. Verify anything cache-backed with
the cache cleared, and treat CI's empty-cache runner as the only trustworthy signal.

**Why**: The yacal/jacal validators cache resolved spec schemas at `~/.cache/{y,j}acal-validator`,
keyed by `sha256(source@branch)`, with no content check. The local spec working copy had changed,
but the cache kept serving the pre-change schema, so warm-cache runs reported
`yacal 88/88, jacal 90/90` for an entire session — inflated by ~11 tests. The true fresh-cache
state was `85/88` and `82/90`, hiding two independent, pre-existing drifts (an alignment gap
and stale XPath fixtures). Every "452 passing" report made against a warm cache was fiction. The
cost was a session of false confidence; the tell was invisible precisely because a validator
*should* be deterministic, so nobody thought to clear a cache. Only a fresh clone (or CI) exposes
it. (→ empty-fixture-directory-is-a-coverage-lie)