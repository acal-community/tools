---
{
  "date": "2026-12-21",
  "id": "packages-share-one-version-and-a-release-tag-2",
  "index": "All nine packages carry one version; a release is a vX.Y.Z tag on main, made only after CI passes on the pushed commits, with release notes on GitHub; the first release is v0.3.0",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "packages-share-one-version-and-a-release-tag"
  ]
}
---
## packages-share-one-version-and-a-release-tag-2 (December 21, 2026)

All nine packages (`acal-rules`, `acal-core`, `acal-converter`, `acal-explain`,
`yacal-validator`, `jacal-validator`, `xacml-validator`, `acal-validator`, `acal-pdp`) carry one
version, in each `pyproject.toml` and `__version__`. A release is an annotated `vX.Y.Z` tag on
`main`, made only after CI has passed on the pushed commits, and a GitHub release whose notes link
to the tag's own files. The version must change whenever conversion output changes in a way users
must act on, since `--provenance` stamps `acal-convert/<version>` and that stamp is how a
converted document says which rules wrote it.

The first release is v0.3.0, not v0.2.0: `main` already reported `acal-converter` 0.2.0 before
the fixes the release carries (→ a-provenance-stamp-identifies-a-fix-only-if-the-version-changed).
