---
{
  "date": "2026-12-20",
  "id": "xacml-validator-validates-xsd11-with-xmlschema-2",
  "index": "XACML 4.0 is validated in pure Python by vendored copies of xmlschema and elementpath, carrying one fix to elementpath",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "xacml-validator-validates-xsd11-with-xmlschema"
  ]
}
---
## xacml-validator-validates-xsd11-with-xmlschema-2 (December 20, 2026)

`xacml-validator` validates XACML 4.0 (XML) documents with `xmlschema` and its XPath engine
`elementpath`. Both are MIT-licensed and pure Python. The core, XPath and JSONPath profile
XSDs are loaded as published.

**Both libraries are vendored** under `xacml_validator._vendor`. They are not dependencies,
and they are kept under that private name, so they never mix with copies installed from PyPI.

- **What the copies are.** Upstream releases (xmlschema 4.3.2, elementpath 5.1.4), whole,
  with their licences. `_vendor/NOTICE.md` records the releases and every change.
- **The fix.** One change to `elementpath`. The XPath kind test `element(*, T)` cast the
  element's typed value to `T`; XPath 2.0 requires the element's type annotation to derive
  from `T`. With a complex `T`, the published core schema failed to load. With that failure
  suppressed, the assertions that keep `PolicyDefaults` and `RequestDefaults` elements
  unique would pass every document.
- **How the tree is built.** The fix is a patch in `xacml-validator/vendor/patches/`.
  `vendor/sync.py` rebuilds the vendored tree from upstream checkouts: it copies, applies
  the patches, rewrites the imports, and nothing else. Taking a later upstream release is a
  re-run and a reviewed diff.
- **Upstream.** The fix is offered upstream once it is fully tested and the bug is shown to
  reproduce on the published release.

The core and both profile schemas, and the constraint catalog, are all required: a missing
one is a tool error. Loading is refused unless the assertions built match, by owning type and
test, every `xs:assert` the schemas declare. A document that passes the schemas is then read
into the ACAL document model by acal-core's XACML 4.0 reader and checked by the shared model
rules, `acal-rules`, as the YAML and JSON validators are (GitHub issue #29); `--include`
supplies definitions held in other files, and the reader runs in its validation mode
(→ xacml-reader-has-a-validation-mode). A document the schemas accept but the reader refuses as
nonconforming (a value outside its data type's lexical space, or a form XACML 4.0 forbids that the
schemas cannot see) is an error. A document in a form the reader does not implement yet has its
catalog reported as not evaluated (INCOMPLETE), never passed.

**Why:** Saxon HE cannot validate against a schema at all, and Saxon PE/EE are commercial.
Tested against the CSD-02 schemas, `xmlschema` handles XSD 1.1, apart from one specific,
fixable `elementpath` bug. A runtime patch of the installed library was built first and
rejected by the owner before it was committed. It needed a probe, a version gate and a source
fingerprint to stay safe, and it stayed brittle against any upstream change. A fork removes
all of that, and ACAL needs only the XSD 1.1 features its published schemas use. The cost is
owning the code: upstream fixes, including security fixes for parsing untrusted XML, reach
us only when we re-sync.
