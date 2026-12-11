---
{
  "date": "2026-12-10",
  "id": "validators-default-to-the-pinned-spec-release",
  "index": "Validators fetch schemas by the pinned spec release's commit by default; a branch is opt-in and warns; every result names its schema source",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "schema-source-configurable"
  ]
}
---
## validators-default-to-the-pinned-spec-release (December 10, 2026)

Schema files are not vendored into the validators. Each validator resolves them at run time
from a configurable source: a GitHub repository URL with a reference, or a local spec
checkout. A local checkout is read in place and never copied. Files downloaded from a URL are
cached in `~/.cache/{tool}/schemas/`, keyed by source and reference, and `--refresh-schemas`
fetches them again.

By default, a validator fetches the schemas from the published specification draft it is
tested against: the tag CI pins, currently `v1.0-csd02`. It fetches by the commit the tag
resolved to when the release was made, because a tag can be re-pointed and a commit cannot;
naming the tag in configuration means that commit. Any other reference, such as a
branch like `main`, is opt-in configuration. A result that uses one carries the warning
`schemas:unpinned-reference`. Every result names the schema source it used, as a URL with
its reference or as a local path. A local spec checkout is read in place.

All three validators (`yacal-validator`, `jacal-validator`, `xacml-validator`) follow it.

**Why:** The specifications still move, so vendoring the schemas would need a tool release for
every spec update, and a local checkout lets contributors work offline. A downloaded schema is
cached under its source and reference. Under a commit that
cache cannot go stale. Under a branch it can, and a refresh can silently change the rules being
applied, so results would not be reproducible against a known release. Both outside reviewers
raised this, and the owner approved the change.
