---
{
  "date": "2026-06",
  "id": "yacal-graph-checker-seed-bug",
  "kind": "lesson",
  "level": "principle"
}
---
## yacal-graph-checker-seed-bug (June 2026)

**Rule:** In `_graph_no_repeat`, seed `visited` as an empty set `set()`, NOT `set(refs)` where `refs` is the current node's direct outbound edges.

**Why:** Pre-populating `visited` with the node's own refs caused the traversal to immediately flag any first-hop neighbor that appeared in the starting node's ref list as a "revisit" — producing false-positive cycle detection on valid documents (specifically ex09-bundle-shared-variable). The correct invariant is: mark a node visited only when the DFS actually visits it, not when it's queued.