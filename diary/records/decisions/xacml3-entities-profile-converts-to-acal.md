---
{
  "date": "2026-12-18",
  "id": "xacml3-entities-profile-converts-to-acal",
  "index": "XACML 3.0 Entities Profile constructs convert to what ACAL Core made of them (quantified expressions, EntityAttributeDesignator, XPathEntityAttributeSelector); PolicyIssuer and MaxDelegationDepth carry across; entity values are refused until the YACAL/JACAL schemas give them a form",
  "kind": "decision",
  "level": "detail"
}
---
## xacml3-entities-profile-converts-to-acal (December 18, 2026)

ACAL Core incorporates the XACML 3.0 Related and Nested Entities Profile (CS02), so the XACML 3.0
reader converts it rather than refusing it:

- `<ForAny>`, `<ForAll>`, `<Map>`, `<Select>` become ACAL's quantified expressions (Core 7.27):
  first child the `Domain`, second the `Iterant`, `VariableId` rewritten like every VariableId so
  its references still match. The same results: a Boolean or Indeterminate for ForAny and
  ForAll, a bag or Indeterminate for Map and Select. A literal domain is refused (ACAL types the
  Domain as a non-literal expression). XACML 1.x and 2.0 never had them, and refuse them.
- The `attribute-designator` function becomes an `EntityAttributeDesignator` (Core 7.20). Its
  AttributeId, DataType, MustBePresent and Issuer are fixed properties in ACAL, so they must be
  literals; a computed one is refused. AttributeId and Issuer get the usual rewrites.
- The `attribute-selector` function becomes the XPath profile's `XPathEntityAttributeSelector`
  (5.3.4), its path's in-scope prefixes carried as `Namespaces` and its XPath version the
  policy's (the path counts as XPath the declaration governs, so an XPath 1.0 declaration is
  checked and upgraded, not dropped). Its optional fifth argument is, by the profile's argument
  definition, the AttributeId of the attribute holding the context-node XPath, and becomes
  `ContextSelectorId` (it must be a literal). ACAL uses no such attribute with an Issuer (XPath
  Profile 5.3.3, which 5.3.4 applies to entities), and for a category, or a source not shown to
  yield entities, also requires its value's XPathCategory to equal the Category (5.3.3); the
  profile requires neither, so it is a results-tier change.
- A literal anyURI first argument is a category, rewritten to ACAL's; ACAL finds the request
  entity by `Category` at evaluation, as the profile does. A computed first argument is kept when
  its type shows it yields entities (an entity-typed designator or selector,
  `entity-one-and-only`, a Select over entities, or a variable bound to one); otherwise it may
  compute a category URI, which conversion does not rewrite, a results-tier change. Variable types are scoped to the policy
  being read; a definition that uses a later definition sees no type, and is treated as
  unproven.
- String literals (an Issuer) keep their whitespace; an `<Apply>`'s Description on these two
  functions is noted, as the replacing expression has none. `entity-one-and-only`,
  `entity-bag-size` and `entity-bag` map to ACAL's functions of the same names.
- XACML 3.0 core's `<PolicyIssuer>` becomes ACAL's `PolicyIssuer` (an `EntityType`, attributes
  grouped as request attributes are); a true `IncludeInResult` on one of its attributes is noted;
  a second `PolicyIssuer` or a second Content in one is refused (XACML 3.0 allows one), and an
  empty one too (ACAL 7.47 requires Content or an attribute).
  `MaxDelegationDepth` carries across on a PolicySet as well as a Policy (a PolicySet's had been
  silently dropped).
- Entity-typed values, as policy literals or request attributes, are refused: ACAL defines them
  (`EntityType`), but the CSD-02 YACAL and JACAL schemas give an entity value no form, so the
  output could not be written in every serialization.

**Why:** ACAL Core's list of changes from XACML 3.0 says it incorporated the profile's quantified
expressions and entity data type and reinvented its two functions as these expressions; refusing
them treated as foreign what ACAL took over, and one refusal said ACAL had nothing to convert to.
A set of XACML 3.0 example policies using the profile went from one convertible file in six to
six. The remaining profile gaps (Hierarchical identifiers, an RBAC value, undefined data types,
entity values) are on the roadmap.
