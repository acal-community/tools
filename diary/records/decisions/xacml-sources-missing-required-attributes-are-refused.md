---
{
  "date": "2026-12-16",
  "id": "xacml-sources-missing-required-attributes-are-refused",
  "index": "An XACML 2.0/3.0 document missing an attribute its schema requires is refused before conversion, naming the element and attribute; only XACML 2.0 gives an absent Version a default",
  "kind": "decision",
  "level": "detail"
}
---
## xacml-sources-missing-required-attributes-are-refused (December 16, 2026)

Before converting, the XACML reader checks every attribute the source's own schema marks
`use="required"` (`_REQUIRED_ATTRIBUTES` in `readers/xacml.py`, taken from the XACML 2.0 policy
and context schemas and the XACML 3.0 core schema). The table is keyed by namespace: an XACML 2.0
policy `AttributeValue` needs a `DataType`, a 2.0 request value does not (its `Attribute`
carries it). A missing one raises `XACMLInvalidSourceError`, naming the element (with its
rule, policy or policy set id where it has one) and the attribute.

Policy and PolicySet `Version`: XACML 2.0 declares it optional with a schema default of `1.0`,
which is supplied; XACML 3.0 requires it (its schema and §5.14, "Version [Required]"), so a
versionless 3.0 policy is refused. The reader had applied the 2.0 default to 3.0 as well.

**Why:** a document missing a required attribute has no meaning to carry across; the
conformance suites use such documents to test that a PDP rejects them (IIA004, IIA005). The
reader passed the missing value through and the writer crashed on it. Refusing names the
defect in the source instead.
