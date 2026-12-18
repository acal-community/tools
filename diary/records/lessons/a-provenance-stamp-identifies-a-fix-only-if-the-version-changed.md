---
{
  "date": "2026-12-18",
  "id": "a-provenance-stamp-identifies-a-fix-only-if-the-version-changed",
  "index": "A version stamp can tell fixed output from broken output only if the version changed after the broken code was public; check what the public branch already reports before naming a version as the fix",
  "kind": "lesson",
  "level": "detail"
}
---
## a-provenance-stamp-identifies-a-fix-only-if-the-version-changed (December 18, 2026)

**Rule**: Before telling users that a version identifies a fix, check what the public branch
already reports. If the broken code already carried that version, bump it, or the stamp says
nothing about which rules wrote a document.

**Why**: The reconvert advisory first said "`acal-convert/0.2.0` or later has these changes",
because the release was to be 0.2.0. But `acal-converter` had reported 0.2.0 on public `main`
since before the two conversion errors were fixed, so every document converted wrongly was also
stamped 0.2.0, and an operator trusting the advisory would have kept over-matching policies. An
outside review caught it; the release became 0.3.0.
