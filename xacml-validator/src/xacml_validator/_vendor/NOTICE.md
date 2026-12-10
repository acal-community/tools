# Vendored third-party code

This directory holds copies of two MIT-licensed libraries by Davide Brunato and SISSA
(International School for Advanced Studies). The full licence for each is in its directory.

| Package | Upstream | Release | Licence |
|---|---|---|---|
| `xmlschema` | <https://github.com/sissaschool/xmlschema> | 4.3.2 | MIT, [`xmlschema/LICENSE`](xmlschema/LICENSE) |
| `elementpath` | <https://github.com/sissaschool/elementpath> | 5.1.4 | MIT, [`elementpath/LICENSE`](elementpath/LICENSE) |

## Changes from upstream

1. **Imports.** Every import of `xmlschema` or `elementpath` refers to the copies here
   (`xacml_validator._vendor.xmlschema`, `xacml_validator._vendor.elementpath`), including
   one module loaded by name. Nothing else in the code was edited.
2. **One fix to elementpath**, in
   [`vendor/patches/elementpath-element-kind-test.patch`](../../../vendor/patches/elementpath-element-kind-test.patch).
   - **The bug.** The XPath kind test `element(*, T)` cast an element's typed value to `T`.
   - **What XPath 2.0 requires** (section 2.5.4.2): the element's type annotation derives from
     `T`.
   - **The effect.** When `T` is a complex type, schema building raised `TypeError`. With that
     suppressed, an element of a type derived from `T` never matched.
   - **The fix.** It tests derivation instead, and adds `is_derived` to `XsdTypeProtocol`.

## Re-syncing

`vendor/sync.py` rebuilds this tree from upstream checkouts at the releases above. It applies
the patches and rewrites the imports, and nothing more. Run it against a newer release to
take upstream changes, then review the diff.
