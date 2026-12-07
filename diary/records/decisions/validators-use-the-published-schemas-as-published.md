---
{
  "date": "2026-12-06",
  "id": "validators-use-the-published-schemas-as-published",
  "index": "Validators load the spec's schemas unmodified; only a named --proposal may change what they admit",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "yacal-profile-and-statusdetail-hooks-need-local-normalization"
  ]
}
---
## validators-use-the-published-schemas-as-published (December 6, 2026)

The validators load the specification's structure schemas exactly as published. There are no
load-time repairs. The only change a schema may undergo is a proposal applied by name
(`--proposal`), which is reported on the outcome line (→ unadopted-spec-changes-are-applied-by-name-never-by-leniency).

A defect found in a published schema is raised upstream and worked around, if at all, by a
named, visible mechanism. It is never fixed by a silent patch.

**WHY**: `yacal-validator` used to rewrite the core schema at load time. It replaced the
attribute-selector trees, `IdReferenceType`, `ExactMatchIdReferenceType` and the Defaults
shapes with its own definitions, and it repaired YAML authoring bugs. Each change was
reasonable against the draft it was written for. Against CSD-02 the replaced definitions
silently *became the spec*. YACAL documents were validated against a selector shape (an
`AttributeSelector` wrapper around the profile key) that CSD-02 does not have. A fixture
rewrite then followed the patched schema instead of the published one and passed, which is
exactly how a patch hides drift. Removing every patch left all fixtures passing against the
published CSD-02 schemas once the fixtures used the published shapes. The JSON validator had
already dropped its equivalent patch.
