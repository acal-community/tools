---
{
  "date": "2026-12-16",
  "id": "an-upgraded-corpus-hides-the-original-versions-reader-gaps",
  "index": "A test corpus upgraded from one version to the next says nothing about reading the original version; test each version's reader on documents in that version",
  "kind": "lesson",
  "level": "detail"
}
---
## an-upgraded-corpus-hides-the-original-versions-reader-gaps (December 16, 2026)

**Rule:** test the reader of each source version on real documents in that version, even when
a suite derived from them passes in a later version.

**Why:** the AuthzForce corpus is the XACML 2.0 conformance tests upgraded to XACML 3.0, and it
passed, but it never touched the XACML 2.0 reader. The original 2.0 suite immediately showed
three reader bugs: XACML 2.0's own spelling of the XPath 1.0 identifier was refused,
`<Obligations>` on a PolicySet was not read, and a missing required attribute crashed the
writer instead of being refused.
