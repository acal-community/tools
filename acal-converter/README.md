# acal-converter

Migrates XACML 1.0, 1.1, 2.0 and 3.0 policies and requests into ACAL, and converts between the ACAL
serializations: XACML 4.0, JACAL and YACAL.

## Supported conversions

| Input | Output | Direction | Notes |
|---|---|---|---|
| YACAL (`.yaml`) | JACAL (`.json`) | ↔ bidirectional | Lossless round-trip |
| JACAL (`.json`) | YACAL (`.yaml`) | ↔ bidirectional | Lossless round-trip |
| XACML 1.0, 1.1, 2.0, 3.0 and 4.0 (`.xml`) | YACAL, JACAL or XACML 4.0 | ↔ XACML 4.0 is also an output | Version detected from namespace (`XACMLVersion` enum; 1.0 and 1.1 share one); earlier identifiers convert as [XACML identifiers](#xacml-identifiers) describes |

YACAL and JACAL represent the same ACAL data model — one in YAML, one in JSON. Conversion between them is always lossless.

XACML 1.x, 2.0 and 3.0 are input-only: the converter migrates them into ACAL and never writes them. XACML 4.0 is both read and written, as the XML serialization of ACAL. See [acal-core/docs/policy-language-expressiveness.md](../acal-core/docs/policy-language-expressiveness.md) for the gap analysis and rationale.

The converter can also read other policy languages through optional importers (ALFA and Cedar
today). They are not part of the core migration path; see [Optional importers](#optional-importers).

---

## Upgrading from an earlier checkout: reconvert

If you converted XACML with a checkout of this repository from before release 0.3.0, convert
again. Three things changed in what the converter writes, and two of them were errors:

- **XACML 3.0 Targets with more than one `<AnyOf>` (an error, now fixed).** XACML 3.0 requires
  every `<AnyOf>` to match; the converter joined them with OR, so a converted policy or rule
  matched requests its source did not, and so could permit them (or, under a combining algorithm
  that lets another rule decide, change which one does). Almost every XACML 3.0 rule that names
  a subject, a resource and an action has three. Reconvert every XACML 3.0 policy.
- **XACML 2.0 and 1.x requests with several `<Subject>` elements of one category (an error, now
  fixed).** XACML 2.0 treats them as one subject; the converter wrote one ACAL entity for each,
  which ACAL treats as a syntax error, or under its Multiple Decision profile as separate
  decisions. Reconvert such requests.
- **Some issuers are written differently.** An issuer that is a URL:
  `https://directory.hospital.example` was written `https:_x002F__x002F_directory.hospital.example`
  and is now `https::directory.hospital.example`. And an issuer that contains `::` (rare): `a::b`
  was kept as written and is now `a_x003A_:b`, because `::` now marks a URL. Policies, requests
  and the values PEPs send must all use the new forms, so reconvert policies and requests
  together, update PEP configuration at the same time, and stop using policies converted
  before the change once the new ones are deployed.

**After release 0.3.0: YACAL output.** YACAL written by 0.3.0 is not conforming YACAL in two
ways, and the validator now rejects it: URIs and versions were written as plain scalars, where
YACAL requires them quoted (YACAL 5.1.3, 5.3.3); and a Double that is infinity or not-a-number
was written as `{DataType: double, Value: INF}`, where YACAL requires the scalars `.inf`, `-.inf`
and `.nan` (YACAL 5.4.4.3). The policy each document denotes is unchanged: reconvert YACAL output,
or convert it once more from YACAL to YACAL. JACAL and XACML 4.0 output is not affected.

**After release 0.3.0: XACML 4.0 written from JACAL or YACAL.** An integer literal whose
inherited data type is Double is a Double (JACAL 5.2.2.1). Release 0.3.0 wrote it in XACML 4.0
with the Integer DataType, which the validator rejects. That covered a JSON or YAML integer as
an argument where a function takes a Double, as the default of a Double parameter, and as the
argument for a Double parameter of a policy or shared variable in the same document. The policy
each source denotes is unchanged: convert its JACAL or YACAL again. The writer knows a
parameter's type only when the referenced definition is in the document it writes, so an integer
argument for a Double parameter of a policy in another document still needs its `DataType`
stated in the source.

Conversions also now report one more difference: a rule with both a Target and a Condition
(see [How conversion treats differences in meaning](#how-conversion-treats-differences-in-meaning)).
Converted documents stamped with `--provenance` name the converter version that wrote them:
`acal-convert/0.3.0` or later has the changes made before release 0.3.0, and
`acal-convert/0.4.0.dev0` or later also has the two made after it. An earlier stamp, or no stamp,
means the document may predate them; reconvert it.

---

## Usage

### Install

```bash
git clone https://github.com/acal-community/tools
cd tools/acal-converter
pip install -e .
```

After installation, `acal-convert` is on your `PATH`:

```bash
# Default: convert, or refuse anything that could change a decision in normal evaluation
acal-convert --to jacal my-policy.yaml

# Strict: convert only what the specifications list as equivalent
acal-convert --to jacal --strict my-policy.yaml
```

### CLI reference

```
acal-convert [OPTIONS] FILE
```

| Option | Description |
|---|---|
| `--from FORMAT` | Input format: `xacml`, `yacal`, or `jacal`; also `alfa` and `cedar`, the optional importers, which need their `acal-core` extras to read a file. Auto-detected from file content if omitted. |
| `--to FORMAT` | **Required.** Output format: `yacal`, `jacal` or `xacml` (always XACML 4.0, the hub's XML serialization; earlier versions are never written). |
| `--strict` / `--no-strict` | Refuse every construct that is not converted exactly: anything with a conversion note, and every content change. Because ACAL lists no XACML combining algorithm as equivalent, this refuses every XACML 1.x–3.0 policy. Default: `--no-strict`. See [How conversion treats differences in meaning](#how-conversion-treats-differences-in-meaning). |
| `--accept-semantic-changes` | Convert XACML constructs whose results ACAL defines differently in normal evaluation, reporting each. Without it they are refused. See [How conversion treats differences in meaning](#how-conversion-treats-differences-in-meaning). |
| `--id-base URI` | Base for attribute ids the source cannot supply as valid URIs (XACML 1.x–3.0 ids such as `"role"`, and the optional importers' ids). Each becomes `<base><name>`. Default: `https://github.com/acal-community/tools/id/attribute/`. See [Attribute ids](#attribute-ids). |
| `--full-uris` | Write those ids out in full instead of as `{attr}<name>`. |
| `--category-base URI` | Base for XACML 1.x–3.0 attribute categories that are not absolute URIs. Default: `https://github.com/acal-community/tools/id/category/`. See [Content changes](#content-changes). |
| `--notice-id-base URI` | Base for XACML 1.x–3.0 ObligationIds and AdviceIds that are not absolute URIs. Default: `https://github.com/acal-community/tools/id/notice/`. See [Content changes](#content-changes). |
| `--policy-id-base URI` | Base for policy ids that are not absolute URIs (an XACML 2.0 or 3.0 `PolicyId="root"`). Each becomes `<base><name>`, and every reference to it the same. Default: `https://github.com/acal-community/tools/id/policy/`. See [Policy ids](#policy-ids). |
| `-o FILE`, `--output FILE` | Write output to `FILE` (default: stdout) |
| `--provenance` | Stamp source language, tool version and the conversion report into a `Metadata` property, so fidelity travels with the document. See [Provenance](#provenance). |
| `--validate` | Validate the output with the appropriate ACAL validator (requires `-o`) |
| `--help` | Show help and exit |

`--include`, `--debug` and `--fail-closed` belong to the optional importers, and appear only when
an importer that takes them is present; see [Optional importers](#optional-importers).

### Attribute ids

An ACAL attribute id is an absolute URI, or a short identifier that resolves to one. XACML 1.x–3.0
allowed relative ids such as `role` (compared as plain strings). The converter qualifies such
ids as `<base><name>`. An id that is already valid is left as it is: an absolute URI, and for
`urn:` ids one whose namespace identifier has RFC 8141 syntax (registration is not checked).

The name is percent-encoded as UTF-8 for every character outside the RFC 3986 unreserved set
(letters, digits, `-`, `.`, `_`, `~`), `%` included, so the mapping is one-to-one and
reversible: a context handler applying the same mapping to incoming requests produces the
same ids. Other relative XACML identifiers (`Category`, `DataType`, `FunctionId`, `PolicyId`)
are refused rather than rewritten.

By default the base is defined once, as the short identifier `attr` in a generated short
identifier set, and each id is written `{attr}<name>`. The set can only live in a `Bundle`,
so a single converted policy arrives wrapped in one, and every policy that uses an id
references the set. `--full-uris` writes each id out in full instead, with no set.

Whoever builds requests for the converted policy must send the new ids. The mapping (source id
to ACAL id) is in the conversion report, and `--provenance` stamps it into the document. Each
qualified XACML id is also a fidelity note, since the author chose it, and `--strict` refuses to
convert instead. The optional importers qualify ids the same way; see
[Optional importers](#optional-importers).

### Policy ids

ACAL types a `PolicyId`, and the `Id` of a policy reference, as an absolute URI; short
identifiers are not allowed there.

XACML 2.0 and 3.0 typed PolicyId as `xs:anyURI`, which allows a relative id such as `root`.
Those are qualified as `<base>root`, percent-encoded as for attribute ids, with every `PolicyIdReference` and
`PolicySetIdReference` to them. References match exactly, so a referenced policy converted
separately with the same `--policy-id-base` gets the same id. The author chose the id, so each
rewrite is a conversion note, and `--strict` refuses it.

### XACML requests

An XACML 2.0 or 3.0 `<Request>` converts to an ACAL Request. Each XACML 3.0 `<Attributes>`, and
each XACML 2.0 `Subject`, `Resource`, `Action` or `Environment`, becomes a `RequestEntity` of its
category (ACAL Annex D.2). XACML 2.0 and 1.x `<Subject>` elements of one category are one
subject (XACML 2.0 section 5.38), so they become one RequestEntity; repeated XACML 3.0
`<Attributes>` of one category, which XACML 3.0 allows only under its Multiple Decision Profile,
stay separate, as ACAL's Multiple Decision profile reads them, and so do XACML 2.0's repeated
`<Resource>` elements, which its Multiple Resources profile governs. XACML gave every value its own DataType and let an attribute appear
more than once; an ACAL `RequestAttribute` has one DataType and is unique by AttributeId,
DataType and Issuer, so values are grouped by those three, in order. A designator selects by the
same three, so it sees the same values. `IncludeInResult`, `ReturnPolicyIdList`,
`CombinedDecision`, `xml:id`, `MultiRequests` and `<Content>` (`<ResourceContent>` in XACML 2.0)
carry across; XACML 2.0's `IssueInstant` has no ACAL counterpart and is dropped with a note. The
values a request shares with its policies (attribute ids, categories, issuers) are rewritten by
the same rules as in the policies, so a converted request still matches its converted policy.
A request cannot hold a short identifier set, so a qualified attribute id is written in full:
the URI a converted policy's `{attr}<name>` expands to.

### XACML 3.0 Entities Profile, PolicyIssuer and delegation

ACAL Core incorporates the XACML 3.0 Related and Nested Entities Profile, and the converter reads
it:

| XACML 3.0 with the Entities Profile | Converts to |
|---|---|
| `<ForAny>`, `<ForAll>`, `<Map>`, `<Select>` (domain, iterant, `VariableId`) | ACAL's quantified expressions of the same name (Core 7.27), with the same domain and iterant, and the same results (a Boolean or Indeterminate for ForAny and ForAll, a bag or Indeterminate for Map and Select); a literal domain is refused, because ACAL types the Domain as a non-literal expression |
| the `attribute-designator` function | an `EntityAttributeDesignator` (Core 7.20); its AttributeId, DataType, MustBePresent and Issuer must be literals, and are rewritten like any designator's |
| the `attribute-selector` function | an `XPathEntityAttributeSelector` (XPath Profile 5.3.4), its path's prefixes carried as `Namespaces`. A fifth argument, the AttributeId of the attribute holding the context-node XPath, becomes `ContextSelectorId`. It must be a literal, like the arguments ACAL holds as fixed properties (a computed one is refused even with `--accept-semantic-changes`). ACAL uses no such attribute with an Issuer (XPath Profile 5.3.3, applied to entities by 5.3.4), and for a category, or a source not shown to yield entities, also requires its value's XPathCategory to equal the Category (5.3.3); the profile requires neither, so a literal one is refused unless `--accept-semantic-changes` |
| a first argument that is a literal anyURI | an anyURI `Value` holding the category rewritten to ACAL's; ACAL finds the request entity by `Category` at evaluation, as the profile does |
| a first argument that is an expression | kept as the `Expression` when it is shown to yield entities (an entity-typed designator or selector, `entity-one-and-only`, a `Select` over entities, or a variable bound to one); otherwise it may compute a category URI, which conversion does not rewrite, and is refused unless `--accept-semantic-changes` |
| `entity-one-and-only`, `entity-bag-size`, `entity-bag` | ACAL's functions of the same names |
| an entity-typed value, in a policy or a request | refused: ACAL defines entity values (`EntityType`), but the CSD-02 YACAL and JACAL schemas give them no form |

XACML 3.0 core's `<PolicyIssuer>` becomes ACAL's `PolicyIssuer` (its Content and attributes, grouped
as request attributes are); an `IncludeInResult="true"` on one of its attributes means nothing
there and is noted. `MaxDelegationDepth` carries across on a Policy and on a PolicySet.

### XACML 3.0 Multiple Decision, Hierarchical Resource and RBAC Profiles

ACAL replaces these profiles with its own. Their identifiers convert by ACAL's conformance tables,
like every other identifier; where the published Hierarchical Resource Profile spelled one two
ways, both convert. A few values change as well:

| In an XACML 3.0 document | Converts to |
|---|---|
| a Multiple Decision `scope` attribute of `Immediate`, in a request | nothing: ACAL has no such value, and a resource with no `scope` is processed as it stands, as `Immediate` asked. Noted, and refused under `--strict` |
| an `Issuer` on a `content-selector` or `multiple:content-selector` request attribute | the attribute without it: ACAL forbids an Issuer there, and the node it selects is the same. Noted, and refused under `--strict` |
| a Multiple Decision `scope` ACAL does not allow otherwise (another value, or another category) | refused |
| the RBAC action value `urn:oasis:names:tc:xacml:2.0:actions:hasPrivilegesOfRole` (anyURI) | `urn:oasis:names:tc:acal:1.0:action:has-privileges-of-role` (string). In a request, as `action-id` in the action category; the request's other actions stay anyURI. In a policy, where `anyURI-is-in` (which a `<Match>` becomes) or `anyURI-equal` through `anyURI-one-and-only` compares it with that designator, the comparison becomes `string-is-in`, without `MustBePresent`, so that it holds on requests for other actions. `anyURI-is-in` without `MustBePresent` converts exactly; the other forms differ only where the source's comparison was Indeterminate, and are noted. Another anyURI read of `action-id` in the same policy sees no value on a HasPrivilegesOfRole query, and is refused unless `--accept-semantic-changes`. Any other use of the value is refused; `--strict` refuses every rewrite |

ACAL's REST Profile is a protocol, with nothing in a policy or request to convert, and its
JSONPath Profile has no XACML 3.0 predecessor.

### XACML 1.0 and 1.1

XACML 1.0 and 1.1 share one namespace and are read by the same rules as XACML 2.0, plus what 1.x
does differently:

| XACML 1.x | Converts to |
|---|---|
| `AnySubject`, `AnyResource`, `AnyAction` | no constraint, as an absent section in 2.0 |
| a `<Condition FunctionId="f">` (a Condition was itself an Apply) | a Condition holding `f(...)` |
| no policy `Version` (1.x has none) | `1.0`, XACML 2.0's default, with one note; 1.x references name no version, so they still select the policy |
| `regexp-string-match` | `string-regexp-match` (defined in the same words), then ACAL's argument order |
| the undated duration types `http://www.w3.org/TR/xquery-operators#dayTimeDuration` and `#yearMonthDuration` | the duration types, as 1.1 and 2.0 name them |
| `function:present` | refused: XACML 1.0 lists it but never defines it |

### XACML identifiers

An XACML 1.0, 2.0 or 3.0 identifier converts by what the ACAL specifications say about it, never
by pattern:

| The XACML identifier is… | It converts to |
|---|---|
| listed as the deprecated identifier of an ACAL item in ACAL's conformance tables, or one of the attribute categories ACAL Annex D.2 names for translation | that ACAL identifier |
| an XACML 1.0/2.0 identifier XACML 3.0 replaced (§10.2.9), such as the XQuery duration types | the ACAL identifier for its XACML 3.0 replacement |
| an item ACAL kept the name of but redefined so that the decision can differ only where evaluation errors (the combining algorithms, `or`, `and`, `n-of`) | its ACAL namesake, with a conversion note saying what changed; refused under `--strict` |
| an item ACAL kept the name of but redefined so that results differ in normal evaluation (the `x500Name` equality functions and `x500Name-match`, `access-permitted`) | refused, unless `--accept-semantic-changes`: then its ACAL namesake, with a note |
| one of the 14 functions whose arguments ACAL swapped (`string-starts-with`, `*-regexp-match`, …) or `xpath-node-match` | its ACAL namesake, with the arguments reordered, exactly; except `x500Name-match`, which ACAL also redefined (row above) |
| a legacy XACML 1.0/1.1 combining algorithm (`deny-overrides`, `permit-overrides`, `ordered-*`), which ACAL removed | its ACAL namesake, with a note that Indeterminate children combine differently; refused under `--strict` |
| any other standard function or combining algorithm, such as `only-one-applicable` | refused: ACAL has nothing to convert it to |
| a function or combining algorithm in your own namespace (an extension) | kept exactly as written, with a note that this assumes your deployment defines it the same way for ACAL; refused under `--strict` |
| anything else, such as an attribute id of your own | kept exactly as written |

`uri-string-concatenate` (XACML 2.0) has no ACAL function and is written out exactly as
`anyURI-from-string(string-concatenate(string-from-anyURI(uri), …))`.

### How conversion treats differences in meaning

A conversion either fails or yields a conforming policy, and every difference from the source that
the converter knows of is reported. (A converted policy's decisions are compared only for the
OASIS and AuthzForce conformance tests' own requests, with those suites' expected ones; see the
[roadmap](../ROADMAP.md).) What it does with a construct ACAL defines differently depends on when the difference
can show:

| The difference shows… | Constructs | Default | `--accept-semantic-changes` | `--strict` |
|---|---|---|---|---|
| never: converted exactly | identifiers ACAL lists as equivalent; the swapped functions, reordered (except `x500Name-match`) | converted | converted | converted |
| only where a rule, policy or argument evaluates to Indeterminate | the combining algorithms, `or`, `and`, `n-of`, the legacy XACML 1.0/1.1 algorithms; a rule with both a Target and a Condition (ACAL rules have no Target, so the two become one Condition joined with `and`: where the Target is Indeterminate and the Condition false, XACML's rule is Indeterminate and ACAL's NotApplicable) | converted, with a note | converted, with a note | refused |
| in normal evaluation | the `x500Name` equality functions and `x500Name-match`, `access-permitted`, a bag passed to an XACML 3.0 XPath function, a request attribute repeated with different `IncludeInResult` | refused | converted, with a note | refused |

So by default a converted policy decides as its source except where an evaluation error occurs,
and each such case is in the notes, which name every place it occurs. One assumption qualifies
this: an XPath 1.0 declaration is upgraded to XPath 2.0 assuming the request Content is untyped
(see [XPath 1.0](#xpath-10)), and the note says so. `--accept-semantic-changes` is an explicit opt-in for
migration: it lets results change in normal evaluation, and reports each change. `--strict`
converts only what the specifications list as equivalent, which no XACML 1.x–3.0 policy is
entirely, since every policy has a combining algorithm.

A conversion that is refused still prints the notes and content changes it had made before it
stopped, under `Conversion notes before the refusal:`, so you see everything the source needs, not
only the first error.

### Content changes

Some values in an XACML 1.x–3.0 policy are matched by equality against what requests, PEPs or
other documents say, and XACML allowed forms ACAL does not. A conversion that conforms has to
change the value itself, not only its syntax, so whoever submits the converted policy must make
the same change wherever the old value is used. `acal-convert` lists these first, old value and
new, apart from the notes about how the source's meaning was carried across:

```text
Content changed so the output conforms (old value -> new value):
  issuer   'http://www.medico.com/certification-authority'  ->  'http::www.medico.com_x002F_certification-authority'
  rule id  'urn:example:rule'  ->  'urn.example.rule'
  Make the same change in the requests, PEPs and other documents that use them: issuer.
  Rule and variable ids are used only inside the policy; nothing outside it needs to change for them.
Conversion notes (how the source's meaning was carried across):
  - urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides was converted to its ACAL namesake. …
```

| Value | XACML allowed | ACAL requires | Conversion |
|---|---|---|---|
| AttributeId | a relative URI (`role`) | an absolute URI | `<--id-base>role` |
| PolicyId and references | a relative URI (`root`) | an absolute URI | `<--policy-id-base>root` |
| Issuer | any string (`http://…/ca`) | an XML Name | a URL's `scheme://` becomes `scheme::` (a Name allows `:`), so `https://idp.example` becomes `https::idp.example`; each other character a Name forbids becomes `_xHHHH_` (`http://…/ca` becomes `http::…_x002F_ca`), as does a `:` that another `:` follows, so nothing else can produce `::`. One-to-one: distinct issuers stay distinct in every document, converted together or apart |
| Category | a relative URI (`access-subject`) | an absolute URI | `<--category-base>access-subject` |
| ObligationId, AdviceId | a relative URI (`webSiteURL`) | an absolute URI | `<--notice-id-base>webSiteURL` |
| RuleId, VariableId | any URI | a local identifier | characters a local identifier forbids become `.` |
| A regular expression's block name | XML Schema 1.0's Unicode 3.1 names: `\p{IsGreek}`, `\p{IsCombiningMarksforSymbols}`, `\p{IsPrivateUse}` | a block of its Unicode version (17.0), where these three names are undefined | the same characters in current names: `\p{IsGreekandCoptic}`, `\p{IsCombiningDiacriticalMarksforSymbols}`, and for `IsPrivateUse` a class of `\p{IsPrivateUseArea}` and the two supplementary ranges as literal characters (later Unicode's supplementary blocks are wider). Only a pattern the policy writes: the second argument of a `*-regexp-match`, a literal in the bag a higher-order function applies one to, or the literal a variable referenced there is defined as. Any other string in the policy that holds one of these names is kept, with a conversion note, since its use is not known; a pattern that comes from a request is not changed, so send it in current names. `\P{IsPrivateUse}` inside a character class has no exact rewrite and is refused. XACML 1.x–3.0 and ALFA |

Each is in the conversion report (`content_changes`), and `--provenance` stamps the mappings into
the document. `--strict` refuses all of them. Rule and variable ids and the regular expressions
the policy writes are used only inside it, so nothing outside the policy changes for them.

No rewrite may land on an identifier the document already uses: if a policy has both `role` and
`<--id-base>role`, the conversion is refused and asks for another base. One conversion cannot see
other documents, though, so choose bases that no other source uses. The defaults are under a URL
this project controls; if your own identifiers already live under a base, pass a different one, and
pass the same bases to every policy and request you convert together so their values still match.

### Content bodies

A `Content` object's `Body` is written in the target's form (ACAL Core 7.36), from whatever form
the source held it in:

| Media type | JACAL | YACAL | XACML 4.0 |
|---|---|---|---|
| `application/json` | the JSON object or array | a string holding its JSON text | character content holding its JSON text |
| `application/yaml` | a string holding its YAML text | the YAML mapping or sequence | character content holding its YAML text |
| `application/xml` | a string holding its XML text | a string holding its XML text | the child element of `Body` |

- **Text to text keeps the text**, exactly as written.
- **JSON keeps its data**, numbers at their exact value: `0.10000000000000000001` stays that, and
  `1E400` is never turned into infinity. Native JSON written as text escapes the characters XML
  cannot hold (U+FFFE, U+FFFF, a lone surrogate).
- **YAML keeps its node graph**: it is moved as YAML, never constructed into values, so every
  scalar keeps its text (`1.10`, `0x1f`, an integer of any length). A folded scalar is written
  double-quoted: the same value, line breaks included.
- **XML keeps its infoset**: every name with the prefix it was written with, comments and
  processing instructions inside the document element, and the line feeds, tabs and carriage
  returns in text and attribute values, and every element's in-scope namespaces, used by a name
  or not, since a value may hold a qualified name (`xsi:type="q:T"`). XML content is written by
  the toolchain's own serializer (`acal_core.xmltext`), which declares each binding once; Python's
  `xml.etree` canonicalizer can declare one twice on an element, which no XML parser reads.
  Written into XACML 4.0, content with no default namespace gets `xmlns=""`, so that none of its
  names joins the XACML 4.0 namespace; the writer declares the profile prefixes on the elements
  that use them, never around a `Body`, since XML cannot undeclare a prefix.
- **Base64 where the target's form cannot hold the document**: YAML text with an explicit tag,
  an anchor or an alias going to YACAL; JSON text holding a character XML cannot carry going to
  XACML 4.0; XML with a document type declaration, or a comment or processing instruction
  outside its document element, going to XACML 4.0. Base64 always stays base64.
- **An omitted `MediaType` keeps its meaning.** It means the source's default: `application/json`
  in JACAL, `application/yaml` in YACAL, `application/xml` in XACML 4.0. The output states
  `MediaType` whenever that default is not the target's, and always keeps a `MediaType` the
  source states.
- **Other media types** are defined by the profiles that use them, not by ACAL Core. A string
  `Body` is carried as it is, in every direction; native data is carried as the same data between
  JACAL and YACAL, and refused for XACML 4.0, whose `Body` holds only an element or text. This
  includes types ending in `+json`: earlier versions read such text in XACML 4.0 as native JSON
  and wrote native data into XACML 4.0 as text; they now keep the text as text and refuse the
  native data.

So conversion among XACML 4.0, JACAL and YACAL is lossless for content too.

### XPath 1.0

ACAL's XPath profile supports XPath 2.0 and later. A policy that declares XPath 1.0 is converted
to XPath 2.0, with a note, when every XPath expression it governs is a location path that selects
the same nodes under both: steps on the child, attribute, descendant, self and parent axes, name
and wildcard tests, `text()`, `node()` and `comment()`, positional predicates, and existence or
`=`/`!=` string-literal tests. Positional predicates must be ASCII digits within
1..2^53−1. The equivalence rests on stated preconditions, and the note says so: the request
Content is untyped (neither XACML nor ACAL types it; on schema-typed Content a string test could
compare differently), and no default element namespace applies to the path. Anything else
(functions, arithmetic, numeric comparisons, other axes) fails the conversion, naming the
construct; so does an XPath expression that arrives in the request at evaluation time, which
cannot be checked.

An XACML 2.0 policy that uses XPath without declaring a version is treated as XPath 1.0, the only
version XACML 2.0 knows, and declares XPath 2.0 in the output, without which ACAL never evaluates
a selector.

#### XACML 1.x and 2.0 `<AttributeSelector>`

XACML 1.x and 2.0 evaluate a selector's `RequestContextPath` from the request's `<Request>` element,
over the whole request context. ACAL evaluates a selector's `Path` from one category's Content,
and the converter turns a request's `<ResourceContent>` into the resource category's Content. So
a 2.0 selector becomes an XPath selector on the resource category when its path reaches into the
resource content, in one of two ways:

| `RequestContextPath` | ACAL `Path` | |
|---|---|---|
| through ResourceContent: `./xacml-context:Resource/xacml-context:ResourceContent/md:record/md:name/text()` (or from `/xacml-context:Request`, or `//xacml-context:ResourceContent/...`) | `md:record/md:name/text()` | exact |
| a descendant path starting with a name outside the XACML context namespace: `//md:record/md:name/text()` | the same | converted with a note of its assumption: that the request holds XML in that namespace only inside `<ResourceContent>`. XACML 2.0 also lets an `<AttributeValue>` hold XML, and its §6.4 asks a path into the resource content to name ResourceContent. Refused under `--strict`. |

Any other path, such as one into the request's own attributes, is refused, as is a path outside
the XPath 1.0 subset above.

XACML 1.0/2.0's `xpath-node-count`, `xpath-node-equal` and `xpath-node-match` take the same kind of
path, as a string. Each argument must be a string literal; it is converted by the same rules into
an `xpathExpression` on the resource category (exact, or noted with its assumption). An argument
computed at evaluation time is refused. `xpath-node-match` takes its arguments ancestor first in
XACML and candidate first in ACAL, so they are swapped. Its descendant test also differs: XACML 2.0
counts "any attribute and element node below" a node of the first argument, ACAL counts descendants
(elements, text and comments, not attributes). They agree when the second XACML argument selects
only elements; when its last step is `@…`, `text()`, `comment()` or `node()`, the result can
differ in normal evaluation, so it is refused unless `--accept-semantic-changes`.

### Format auto-detection

The input format is detected from the **file content** (not the extension) by inspecting the first non-whitespace byte:

| Leading byte | Detected format |
|---|---|
| `<` | XACML (XML) |
| `{` | JACAL (JSON) |
| anything else | YACAL (YAML) |

A UTF-8 BOM is stripped before inspection. The extension is used only as a fallback when the file is empty. This means the tool works correctly on files with wrong or missing extensions, and is ready to accept content from an HTTP request body without a filename.

Override detection at any time with `--from`.

---

## Examples

### YACAL → JACAL

```bash
acal-convert --to jacal policy.yaml
```

```json
{
  "Policy": {
    "PolicyId": "urn:example:guide:ex01",
    "Version": "1.0",
    "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-unless-permit",
    "CombinerInput": [
      {
        "Rule": {
          "Id": "rule-doctor-read",
          "Effect": "Permit"
        }
      }
    ]
  }
}
```

### JACAL → YACAL

```bash
acal-convert --to yacal policy.json
```

```yaml
Policy:
  PolicyId: "urn:example:guide:ex01"
  Version: "1.0"
  CombiningAlgId: "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-unless-permit"
  CombinerInput:
  - Rule:
      Id: rule-doctor-read
      Effect: Permit
```

### XACML 3.0 → JACAL

```bash
acal-convert --to jacal legacy-policy.xml
```

The converter handles the full structural translation from XACML 3.0:

| XACML 3.0 | ACAL 1.0 |
|---|---|
| `<PolicySet>` | `Policy:` with nested `CombinerInput` |
| `<AnyOf>/<AllOf>/<Match>` | `Apply:` boolean expression tree |
| `<ObligationExpression>` | `NoticeExpression:` with `IsObligation: true` |
| `<AdviceExpression>` | `NoticeExpression:` (no `IsObligation`) |
| `<Rule RuleId="...">` | `Rule: {Id: ...}` |
| `<AttributeValue>` | `Value:` |
| XACML URNs (`urn:oasis:names:tc:xacml:…`) | ACAL URNs (`urn:oasis:names:tc:acal:1.0:…`) |
| XSD data types (`XMLSchema#string`) | ACAL data types (`acal:1.0:data-type:string`) |

XACML 4.0 already uses ACAL 1.0 URNs internally, so only structural mapping is needed.

### Convert and validate

```bash
acal-convert --to jacal -o out.json legacy-policy.xml --validate
```

`--validate` requires `-o` (output file) because it invokes `jacal-validate`, `yacal-validate` or `xacml-validate` on the written file. Validation is skipped with a warning if the output goes to stdout.

Conversion between YACAL, JACAL and XACML 4.0 is lossless in every direction: XACML 4.0 is read and written from one element table, so everything one side handles, the other does too. Anything XACML 4.0 cannot hold raises instead of being dropped.

---

## Provenance

By default, what a conversion lost is reported to stderr and then gone. Convert an XACML 2.0
policy to YACAL and the resulting document has no memory that it was ever XACML 2.0:

```bash
acal-convert policy.xml --to yacal -o policy.yaml   # notes printed, then lost
acal-explain policy.yaml                            # no idea this was ever XACML 2.0
```

`--provenance` stamps that record into the document itself, in a `Metadata` property, so
the fact survives the process that found it:

```bash
acal-convert policy.xml --to yacal --provenance -o policy.yaml
```

(Reading it back is `acal_core.metadata.provenance()`. No CLI surfaces it yet —
`acal-explain` does not read `Metadata`.)

For [the guide's XACML 2.0 records policy](../docs/guide/examples/records-policy-xacml2.xml):

```yaml
Policy:
  PolicyId: "urn:example:policy:records"
  # ... the policy, unchanged ...
  Metadata:
    Attribute:
      - AttributeId: "urn:oasis:names:tc:acal:1.0:provenance:source-language"
        Value: [xacml]
      - AttributeId: "urn:oasis:names:tc:acal:1.0:provenance:source-dialect"
        Value: [xacml-2.0]
      - AttributeId: "urn:oasis:names:tc:acal:1.0:provenance:tool"
        Value: [acal-convert/0.4.0.dev0]
      - AttributeId: "urn:oasis:names:tc:acal:1.0:provenance:fidelity"
        Value: [lossy]
      - AttributeId: "urn:oasis:names:tc:acal:1.0:provenance:conversion-report"
        Value: ['[{"kind":"lossy","message":"…deny-overrides was converted to its ACAL namesake…"},{"kind":"content","message":"XACML Issuer ''https://directory.hospital.example'' was written as ''https::directory.hospital.example''…"}]']
      - AttributeId: "https://github.com/acal-community/tools/id/provenance/issuers"
        Value: ['{"https://directory.hospital.example":"https::directory.hospital.example"}']
```

The values the conversion rewrote are stamped as mappings, old value to new, so whoever builds
requests for the converted policy can apply them: `attribute-ids`, `policy-ids`, `issuers`,
`category-ids` and `notice-ids`, each under `https://github.com/acal-community/tools/id/provenance/`.

`Metadata` is non-normative: a PDP must evaluate the enclosing object exactly as if the
property were absent. That is what distinguishes it from `PolicyIssuer`, which a PDP
lacking the Administration and Delegation profile must reject outright.

Three shapes are deliberate and worth knowing:

- **Attributes only, never `Content`.** ACAL makes `ContentType` support optional (§7.34),
  and the JSON schema tells implementers they may delete the subschema outright. Metadata
  that lived in `Content` would depend on a feature implementations may not have.
- **No new datatype.** The conversion report is a JSON string at the default `string`
  datatype; the `AttributeId` defines its format by convention. Minting a datatype for it
  would pull a metadata blob into the type system, where datatypes carry equality and
  matching functions.
- **Two namespaces.** The generic facts sit under `urn:oasis:names:tc:acal:1.0:provenance:`
  — that namespace is TC-assigned, so only facts worth standardising belong in it. The
  mappings above, and an optional importer's symbol table, have shapes this toolchain defines,
  so they sit under `https://github.com/acal-community/tools/id/provenance/` instead.

### Validating stamped output

**This is not yet a spec feature.** The proposal is
[acal-community/tools#12](https://github.com/acal-community/tools/issues/12), written up
with its schema fragments in [`docs/proposals/metadata/`](../docs/proposals/metadata/).
Until the XACML TC adopts it, the published schemas do not admit a `Metadata` property.

The validators can apply the proposal by name:

```bash
yacal-validate policy.yaml                       # FAIL — Metadata is not admitted today
yacal-validate --proposal metadata policy.yaml   # PASS, and says which proposal it applied
```

`--provenance --validate` passes `--proposal metadata` through for you. The validator
names every applied proposal on its outcome line, so a pass under one never reads as a
conformance result:

```
PASS  YACAL v1.0 (YAML) + UNADOPTED proposal 'metadata' — policy.yaml
```

The fragments the validator applies are the same files the TC reviews, so the
demonstration cannot drift from the proposal.

---

## Optional importers

The converter's core is XACML migration and conversion between the ACAL serializations. The
importers below are optional modules, registered in `acal_core.languages`, and they are
**alpha**: they are tested, but they rest on many decisions about how those languages map to
ACAL that implementers of those languages may not accept, and they need further discovery before
they count as supported. Support for further policy languages is being considered for the
future. The core reads, writes and converts the
same way with them absent, and their options (`--include`, `--debug`, `--fail-closed`) appear
only when an importer that takes them is present.

### ALFA

ALFA (Abbreviated Language for Authorization) is a concise DSL for authoring XACML/ACAL policies, used by the Axiomatics PDP toolchain. `acal-convert` reads the **Axiomatics PDP 7.x ALFA dialect** as documented on [alfa.guide](https://alfa.guide/). It needs the `alfa` extra: `pip install -e "./acal-core[alfa]"`.

```bash
# Simple conversion
acal-convert --from alfa --to yacal my-policy.alfa

# With attribute registries (resolves shorthand attribute names)
acal-convert --from alfa --to yacal \
    --include standard-attributes.alfa \
    --include attributes.alfa \
    my-policy.alfa
```

The `--include` flag loads additional ALFA files (attribute registries, standard namespace declarations like `system.alfa`) for symbol resolution. These files are not converted — they only contribute to the attribute, obligation, and advice symbol table used by the main policy file. They also contribute the policies they declare, so a reference to one resolves. A declaration library converted on its own, as the main file, is refused: it has no policy, so there is no ACAL document to write.

See [acal-core/docs/policy-language-expressiveness.md](../acal-core/docs/policy-language-expressiveness.md) for full coverage details: all 9 combining algorithms, complete function map, bag overloading semantics, and gap dispositions.

An ALFA policy has a name, not an id: `policy root` inside `namespace demo` is `demo.root`. The
converter qualifies it with `--policy-id-base` as `<base><name>`, percent-encoded as for
attribute ids, so with the default base it becomes
`https://github.com/acal-community/tools/id/policy/demo.root`. Every reference is rewritten the
same way. A reference is first resolved the way ALFA resolves it, against its enclosing
namespace and then each one outside it. Pass the file that defines a referenced policy with
`--include`, and the reference matches the PolicyId that file gets when converted with the same
base. A reference that resolves to no declared policy is a fidelity note, and `--strict`
refuses it: without its file, the reader can't tell `records` inside `axiomatics.demo` (relative)
from `aerospace.aerospace` (absolute). The rewrite itself is not reported as a loss, since the
source had no policy id to keep, and `--strict` allows it.

ALFA lets an author declare any string as an attribute id; one that is not an absolute URI is
qualified with `--id-base`, as an XACML id is, and reported the same way.

#### ALFA declarations and provenance

An ALFA attribute declaration binds four facts, and conversion spends three of them —
the short name is resolved away, and `category` and `type` are copied onto every
referencing designator:

```alfa
attribute docPath {
  id       = "urn:example:doc-path"
  category = resourceCat
  type     = string
}
```

`--provenance` preserves the binding itself, as the source language's symbol table:

```yaml
      - AttributeId: "https://github.com/acal-community/tools/id/provenance/source-symbols"
        Value: ['{"attributes":{"docPath":{"id":"urn:example:doc-path","category":"…:attribute-category:resource","type":"string","is_bag":false}},"namespace":"com.example"}']
```

This is what lets the proposal leave `ShortIdType` alone. It **preserves** what a writer
back to ALFA would need; it does not restore ALFA, and there is no ALFA writer.

### Cedar

Cedar has attribute names but no ids. The Cedar importer qualifies each name with `--id-base`;
those ids are the importer's own convention, so they are not reported as a loss. It needs the
`cedar` extra: `pip install -e "./acal-core[cedar]"`.

---

## Conversion integrity: no silent drops

**This converter never silently drops data.** Every element in the input document is either:

1. **Fully converted** to its ACAL equivalent, or
2. **Explicitly failed** with `XACMLUnsupportedFeatureError`.

There is no third option. A silent drop — where the converter ignores an element and produces output that looks valid but is semantically different from the input — is treated as a defect. This requirement is stricter than typical format converters precisely because the output is access-control policy: a converted policy that silently omits a constraint could grant access that the original policy denied.

The two categories of failure are:

- **Removed constructs**: elements or attributes that existed in XACML 1.x–3.0 but were explicitly removed in ACAL 1.0 because their semantics were unsound or redundant. These raise with a message explaining the removal and offering alternatives.
- **Unimplemented constructs**: elements that are valid XACML but whose conversion is not yet implemented in this tool. These also raise, with a message identifying the element and inviting a bug report or TC contact.

Both categories use the same error type. Callers cannot accidentally succeed on partial conversions.

Input that the specification requires a processor to reject is refused, not read as one of its
readings:

- **A JSON object that repeats a name** (JACAL 5.2; ACAL Core 7.1.1 and 7.36), in any object: an
  ACAL object, an object that only wraps a rule, policy or document under its type name, and JSON
  content in every form, as JSON text in YACAL or XACML 4.0 and in base64. Names are compared
  after their escapes are processed. Reading on would keep only one of the members, which can
  turn a Permit rule into a Deny rule or drop a whole rule.
- **A YAML content document whose mapping repeats a key** (YAML 1.2.2 Section 3.2.1.1), as text
  or in base64, its keys compared as YACAL compares them.
- **Any other content the validators reject** under ACAL Core 7.36: Base64 data that is not
  UTF-8, an `Encoding` other than `base64`, a document that is not what its media type says.

The refusal names the repeated name and where it is. `--strict` makes no difference: such input
is never accepted.

A document nested deeper than the converter can follow is refused with a message saying so: an
input acceptance limit of the converter, not a fault of the document.

A conversion that is refused or fails writes nothing: the output is built and encoded in memory
first, so an existing `-o` file is left as it was, and a symbolic link given to `-o` keeps working.
A character the target cannot carry, such as a lone surrogate (a valid JSON escape, which XML cannot
hold) or a control character other than tab, line feed and carriage return, is refused with a
message naming it. In XACML 4.0 a carriage return is written as `&#13;`, in element content as in
attributes: written raw, an XML processor would read it as a line feed and change the string.

## Unsupported XACML constructs

When the converter encounters any of the following it **aborts with an error** (`XACMLUnsupportedFeatureError`, a subclass of `ValueError`). The error message identifies the construct and, where applicable, offers concrete alternatives.

### Removed in ACAL 1.0 (construct no longer exists)

| XACML construct | Message summary |
|---|---|
| `<CombinerParameters>` | Removed in ACAL 1.0. Contact the XACML TC. Redesign without CombinerParameters. |
| `<RuleCombinerParameters>` | Same as above. |
| `<PolicyCombinerParameters>` | Same as above. |
| `EarliestVersion` on `<PolicyIdReference>` | Use an explicit `Version`, a version pattern, or a version-encoded `PolicyId` URI. |
| `LatestVersion` on `<PolicyIdReference>` | Same as above. |
| XPath 1.0 `<XPathVersion>` in `<PolicyDefaults>`, where the policy uses XPath | ACAL's XPath profile supports XPath 2.0, 3.0 and 3.1 only. Rewrite the expressions for XPath 2.0. A declaration nothing uses is dropped. |
| XACML 2.0 `<AttributeSelector>` whose path does not reach into the resource content | ACAL evaluates a selector against one category's content. See [XACML 2.0 `<AttributeSelector>`](#xacml-1x-and-20-attributeselector). |
| XACML 1.0/2.0 `xpath-node-*` functions whose arguments are not string literals reaching into the resource content | ACAL evaluates XPath against one category's content, and an argument computed at evaluation time cannot be checked. See [XACML 2.0 `<AttributeSelector>`](#xacml-1x-and-20-attributeselector). |

### Not yet implemented (construct is valid, conversion is pending)

| XACML construct | Context | Message summary |
|---|---|---|
| Any unrecognised expression element | Inside `<Condition>`, `<Apply>`, etc. | Element name is not a known ACAL expression construct. |
| Any unrecognised child of `<Policy>` | Direct policy child | Element name is not a recognised child of `<Policy>`. |
| Any unrecognised child of `<PolicySet>` | Direct policyset child | Element name is not a recognised child of `<PolicySet>`. |
| `xpathExpression` values in an `<AttributeAssignment>` | Obligation and advice expressions | Their `XPathCategory`, version and namespaces would be lost as a plain string. (Literals and request attributes of this type convert; see [XPath 1.0](#xpath-10).) |

### Notes (conversion continues)

Everything a conversion carries across with a difference is a note, and `--strict` refuses all of
them; see [How conversion treats differences in meaning](#how-conversion-treats-differences-in-meaning)
and [Content changes](#content-changes).

See [acal-core/docs/policy-language-expressiveness.md](../acal-core/docs/policy-language-expressiveness.md) for the full rationale behind these decisions.

The converter does not validate the input against the XACML XSD schemas, but it refuses a document that lacks an attribute its XACML version requires (a designator without an `AttributeId`, an XACML 3.0 policy without a `Version`, and the like), naming the element and the attribute (`XACMLInvalidSourceError`). Such a document has no meaning to carry across. An XACML 2.0 policy without a `Version` takes the schema default, `1.0`.

---

## Development

```bash
pip install -e ".[dev]"
pytest
```

The converter's own tests (`tests/test_cli.py`) cover the CLI; the readers and writers are tested in
[acal-core](../acal-core/). Between them, the two suites cover:

- YACAL reader: CommentedMap is stripped to plain dict
- JACAL reader: standard JSON loading
- Content-based format detection (leading byte, BOM handling, empty-file fallback)
- `detect_format_from_bytes` (service/HTTP-body use case, no filename)
- YACAL → JACAL correctness against paired fixtures
- JACAL → YACAL correctness against paired fixtures
- Round-trip YACAL → JACAL → YACAL (lossless)
- Round-trip JACAL → YACAL → JACAL (lossless)
- XACML 3.0 → ACAL happy path
- XACML 1.x and 2.0 structural conversion (target, condition, obligations, requests)
- `XACMLUnsupportedFeatureError` for all removed constructs (CombinerParameters, EarliestVersion, LatestVersion, XPath 1.0 outside the convertible subset)
- RuleIds and VariableIds that are not valid ACAL local identifiers (URNs, typically) are rewritten, each forbidden character becoming `.`, with a note per identifier
- XPath: attribute selectors become `XPathAttributeSelector` with their in-scope prefix bindings as `Namespaces`; XACML 3.0's XPath 2.0 identifier is translated; `xpath-node-match` arguments are reordered
- `XACMLUnsupportedFeatureError` for all unimplemented constructs (unknown expression elements, unknown Policy children); `XACMLInvalidSourceError` for a document missing an attribute its schema requires
- `XACMLUnsupportedFeatureError` is catchable as `ValueError`
- CLI: auto-detection, `--from` override, `-o` output, error exit codes

