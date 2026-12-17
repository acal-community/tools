---
{
  "date": "2026-12-17",
  "id": "pdp-api-schema-filters-are-kept-current-by-tests",
  "index": "The PDP API schema filters (jq, XSLT) stay as PEP helpers outside the core, with a standard-library Python alternative to the XSLT; tests run them against the current specification so their kept names cannot drift unnoticed",
  "kind": "decision",
  "level": "detail"
}
---
## pdp-api-schema-filters-are-kept-current-by-tests (December 17, 2026)

The two helpers at the repository root that cut the full ACAL schemas down to the PDP API subset
(`acal-core-json-pdp-api-schema-filter.jq`, `acal-core-xml-pdp-api-schema-filter.xsl`) are for PEP
implementers. They stand apart from the conversion and validation core and are kept.

- **A Python alternative to the XSLT**, `acal-core-xml-pdp-api-schema-filter.py`, applies the
  same filter with the same kept names, using only the standard library. Its output is identical,
  after canonicalisation, to the stylesheet's under Saxon-HE. It carries the root namespace
  declarations across explicitly, since XSD attribute values use prefixes ElementTree cannot see.
  `--check` reports references to declarations the output dropped.
- **Tests guard the kept names.** `xacml-validator/tests/test_pdp_api_schema_filter.py` checks
  that the stylesheet and the Python script keep the same names, and that the result refers to
  nothing it dropped, loads as an XSD 1.1 schema, accepts a request and rejects a policy.
  `jacal-validator/tests/test_pdp_api_schema_filter.py` runs the jq filter (when jq is installed)
  and checks the same for JSON.

**Why:** each filter keeps a fixed list of names from the full schemas, and nothing failed when
CSD-02 changed them. Against CSD-02 the stylesheet's output did not load (`DefaultsType` had
become `RequestDefaultsType`, and the new `BaseAttributeType` was not kept), and the jq filter's
output accepted no document (it chose top-level forms by their first key, which became the new
`$schema` property). Both were fixed, and the tests make the next such change visible. A Python
alternative serves implementers who do not run Java.
