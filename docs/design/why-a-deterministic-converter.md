# Why the ACAL converter is a deterministic tool, not a model

**Question.** Converting earlier XACML (1.0, 1.1, 2.0, 3.0) into ACAL turned out to be full of
nuance. Would a model harness, with each user bringing their own key, do the job better than a
deterministic tool? And whichever does it, how is the user told where their policy was redefined?

**Answer.** A deterministic tool is the right foundation, and a model is the wrong place to put
the conversion. The tool's promise has to be stated narrowly, though, because no tool can promise
that every legacy policy converts to an equivalent one. For the constructs it supports, the
converter either refuses, naming why, or emits an ACAL document together with a report of every
difference it applied or assumed: each construct ACAL defines differently, each value it had to
rewrite, and the assumptions it relies on (all but one, about vendor extensions, which it does
not yet note; see below). That report is construct-level. It does not yet say
how a particular policy's decisions change, and it can only name differences the project has
identified. A model can help a person read the report. It should not write the policy, and it
should not judge whether the conversion was faithful.

## What makes conversion hard is mostly a finite list of specification differences

For the standard XACML constructs the converter supports, almost every difficulty traces to a
deliberate change that the ACAL specifications list:

- the arguments of fourteen functions (and `xpath-node-match`) were swapped;
- every combining algorithm, and `or`, `and` and `n-of`, combine Indeterminate results
  differently;
- the `x500Name` functions compare differently;
- `access-permitted` now defines its result for nested Deny, NotApplicable and Indeterminate
  decisions, where XACML defined only Permit;
- identifiers XACML allowed to be relative must be absolute URIs, and an issuer must be an XML
  Name;
- XPath 1.0 is no longer a supported version, and XPath evaluates against one category's
  content, not the whole request context; `xpath-node-match` tests descendants, which excludes
  attributes and includes text, where XACML 2.0 tested attribute and element nodes;
- a request holds one attribute per AttributeId, DataType and Issuer, so attributes XACML let a
  request repeat are merged, with one `IncludeInResult` each;
- some constructs were removed outright (`CombinerParameters`, version ranges on references,
  `only-one-applicable`).

Outside that list, the converter refuses what it can detect rather than guess: functions and
algorithms placed in the XACML namespace that ACAL does not define (vendor extensions put there,
and identifiers XACML itself never defined), and documents missing what their XACML schema
requires. A function or algorithm in a vendor's own namespace is different: ACAL allows extension
identifiers, so it is carried across as written, on the assumption that the deployment defines
it the same way in ACAL. Some defects it does not detect: an ill-typed policy, for example, converts, and the
ACAL validators then reject it. And a policy's meaning can depend on things no document shows,
such as how attributes are retrieved and which policies a reference resolves to. Those are
assumptions about the deployment, not something a converter can refuse.

The project classified each listed difference once, implemented it once, and tested it. The
identifiers ACAL lists as equivalent come from the specifications' own conformance tables. How
each remaining difference is treated (one of the outcomes in the table further down) is this
project's reading of the specifications, stated with the sections it rests on in each note and
refusal. A
normative migration table published with the specifications would replace that reading.

That is the kind of problem a deterministic tool handles well. What it can show is limited,
though, and the next sections are about those limits.

## Evidence: what the corpora show, and what they do not

Two test sets this project did not write are fetched at pinned commits and converted: AuthzForce
core's XACML 3.0 test resources, and the OASIS conformance tests, in their XACML 1.0/1.1 and 2.0
editions. Each converted document is checked by the three ACAL validators. An expectations table,
written by this project, gives the reason for every outcome other than "converts and passes".

| Test set | Valid source policies | Convert and pass by default | Refused by default | Convert and pass with the semantic-change opt-in | Refused with the opt-in (why) | Request documents converted |
|---|---|---|---|---|---|---|
| AuthzForce XACML 3.0 | 489 | 463 | 26 | 475 | 14: only-one-applicable (12), operations AuthzForce placed in the XACML namespace (2) | 489 of 489 |
| OASIS, XACML 1.0/1.1 edition | 371 | 345 | 26 | 357 | 14: only-one-applicable (8), XPath over the request's own elements (6) | 373 of 374 |
| OASIS, XACML 2.0 edition | 371 | 345 | 26 | 357 | the same 14 | 373 of 374 |

The difference between the two refusal columns is the 12 `x500Name` policies in each set, which
convert only with the opt-in. The OASIS editions also include five policies and one request that
are defective on purpose: a policy and a request missing a required attribute, and a selector
path that is not XPath, which the converter refuses as invalid input; and three ill-typed
policies, which it converts and the validators then reject.

These figures show **structural conversion**: that the output is valid ACAL and that the three
serializations agree with each other and with what was read. They are **not decision
conformance**. The OASIS tests come with expected responses, but no ACAL policy decision point
here evaluates the converted policies against them. "Request documents converted" counts requests
turned into valid ACAL requests, not decisions matched.

The two OASIS editions are one test set written for two versions, with identical expected
responses. The two editions share 756 documents: 382 policies (counting the policies that tests
reference) and 374 requests. Of these, 713 read the same in ACAL whichever version they came from; 29 do not
convert from either; 14 differ only because the editions themselves differ: six policies to which
the 1.x edition gives a reused test id (IIA010 to IIA015), and the policies and requests of four
tests the 2.0 edition rewrote to use strings where 1.x used rfc822Name values (IIC086, IIC087,
IIC090, IIC091). Each is listed with its reason in the corpus's expectations. That is a
**consistency** check between the two version readers. It catches a mistake one reader makes and
the other does not. It cannot catch a mistake in the mapping they share.

## Deterministic is not the same as correct

Determinism makes a conversion reproducible. It does not make it right: a converter can produce
the same wrong policy every time. The serious defects found during development were all of that
kind. The worst was the swapped arguments. For a while the corpus harness reported 467 clean
conversions, valid and identical across XACML 4.0, JACAL and YACAL, and every one that used a
swapped function was testing the reverse of what its source tested. Schema validity did not see
it, and neither did the round trip between serializations. It surfaced only because some of those
functions take two arguments of different types, which a data-type check then rejected; where both
arguments have the same type, either order is well typed, and only a check against the
specifications' list of swapped functions catches it.

So the claim this project makes is narrow:

- each identified specification difference is classified, and handled the same way every time;
- the converter refuses what it does not support, rather than guessing;
- every difference it applies or assumes is reported, with the specification sections behind it;
- its output is checked by three validators in the test suites, and by any user who passes
  `--validate` or runs `acal-validate`. A source that is itself ill-typed can produce output that
  fails validation, so validation, not conversion alone, is the gate for deployable output.

What is not shown is that a converted policy *decides* as its source did. That needs a decision
oracle (see [Limits and next steps](#limits-and-next-steps)).

## What a conversion does with each difference

| The difference | Example | What the converter does |
|---|---|---|
| none: the specifications list the two as equivalent, or a reordering is exact | most functions and data types; the swapped functions, reordered (except `x500Name-match`, below) | converts |
| a value the policy shares with requests and enforcement points is not valid ACAL | an issuer that is a URL; a relative attribute, policy, category or obligation id | rewrites it so the output conforms, and reports it as a **content change**, old value and new; the same change is needed wherever the value is used (below) |
| the meaning differs only where evaluation errors | every combining algorithm; `or`, `and`, `n-of` | converts, with a **note** naming the difference, every place it occurs, and the specification sections |
| the meaning can differ in normal evaluation | `x500Name` comparison and `x500Name-match`; `access-permitted` (which agrees with XACML wherever XACML defined a result, and defines the cases XACML left open); a bag passed to an XACML 3.0 XPath function; a request attribute repeated with different `IncludeInResult`; `xpath-node-match` where the tested nodes are not elements | **refuses**, unless the user opts in with `--accept-semantic-changes`, and then reports it. Opting in does not make the result equivalent: it adopts ACAL's definition knowingly |
| an assumption is needed | XPath 1.0 upgraded to 2.0 (the request content is untyped); a descendant XPath path into the resource content (the request holds that XML nowhere else); a function or algorithm in a vendor's own namespace (the deployment defines it the same way) | converts; the first two with a note **stating the assumption**. A vendor extension is carried across without a note today, so a conversion that relies on one can look exact; noting it is a next step |
| ACAL has no equivalent, or the source is invalid | `only-one-applicable`; `CombinerParameters`; a version range on a reference; an operation placed in the XACML namespace that ACAL does not define; XPath over the request's own elements; a designator without an `AttributeId` | **refuses**, naming the construct |

**Content changes are deterministic only given the user's choices.** An issuer is encoded by a
fixed, one-to-one rule. A relative id is qualified with a base the user chooses (`--id-base` and
its siblings, with project-owned defaults), so two runs with different bases give different ids.
The converter refuses a rewrite that would land on an id the same document already uses, but it
cannot see other documents: the bases must be ones no other source uses, and the same for every
policy and request converted together. The report gives old value and new; it does not yet record
which options produced them. Saving those choices as a replayable decision profile is designed
but not built.

**A refusal stops at the first blocker.** It prints the reason and every note made before it,
but constructs after the blocker are not examined, so a source with several problems reveals
them one at a time.

### Why error-case differences convert by default

`--strict` refuses anything that is not exact. Because ACAL redefined every combining algorithm,
and every XACML policy has one, `--strict` refuses every XACML 1.x–3.0 policy. That is a property
of the specifications, and it is why "lossless conversion" is the wrong promise; the right one is
a migration with a report.

Converting error-case differences by default is a judgement, not a neutral fact. Missing
attributes, failed attribute retrieval and malformed values do occur, and they can decide access.
The alternative is to require explicit acceptance of those differences before a conversion
counts as finished: even a single blanket flag would do that, as a deliberate gate, and a
reviewable migration plan with each acceptance recorded would do it better. The tool does not
have that gate yet. Today a conversion with error-case differences succeeds like an exact one,
with the differences in its report, which `--provenance` also stamps into the output document.
So, today, **a successful conversion is not an approval to deploy**: automation must read the
report, not the exit status, to tell an exact conversion from one with differences. An explicit
acceptance gate, with a machine-readable status that marks a conversion as "converted with
differences, not accepted", is the next step listed below.

"No equivalent listed" is also not the same as "no faithful translation possible". A particular
policy may still translate exactly, for example where no child of a combining algorithm can ever
be Indeterminate. Today the tool classifies by construct, not by policy. The report distinguishes
what it converts, converts with a difference, or refuses, but not the finer status a refusal has:
not implemented yet, not yet established to be possible, or not representable in ACAL at all.

## Why not a model

The dangerous failure for this tool is a policy that is valid, looks right, and decides
differently. The swapped arguments show how easily that happens. Where two arguments have the same
type, both orders are well typed and plausible, so neither a schema nor a reader comparing two
texts notices. Hand-written rules and model-generated output can both fail this way, and no
model converter was evaluated here. The case against putting one in the conversion path rests on
assurance, not on a measured error rate:

- **A smaller, stable thing to trust.** A deterministic converter is a fixed set of rules, each
  tied to a specification difference and a test. A model-based converter adds a component whose
  behaviour depends on a model version, a prompt and sampling, which have to be pinned, archived
  and re-evaluated whenever any of them changes.
- **Regression testing without extra machinery.** Running the corpora against a deterministic
  converter gives the same answer every time, so any change in the outcome is a change in the
  code. A model's outputs can be archived and replayed, which tests the archive; testing the
  model itself means regenerating, which needs a pinned model, prompt and sampling, and either
  constrained deterministic decoding or repeated trials. That can be done; it is more to build,
  pin and keep running than the rules it would replace.
- **Traceability.** Every rewrite the tool makes comes from one rule, and when a rewrite is wrong,
  the rule is fixed once. A model can be made to cite specification sections, but a citation does
  not show that the rewrite follows from it.
- **An auditor is not evidence.** A model asked to confirm that a conversion is faithful
  compares two texts that look alike, which is the comparison that misses a swapped argument. A
  green result from it would be read as assurance, and it is not.

A model-based converter worth trusting would still need the validators, the corpora, the
comparison with the source, and the change report. For the finite, specified set of differences
in scope here, explicit rules already do the job those checks verify, so a model would add
assurance burden without a gain this project can point to. That is a judgement about this scope,
not a measurement: no model converter was compared.

## The change report is the product

Telling the user where and how their policy was redefined is the hard part, and it is mostly a
reporting problem, not an intelligence problem. A conversion reports:

- **content changes**, listed first and apart from everything else, old value and new;
- **notes** for each construct ACAL defines differently, naming every place it is used (by rule
  and policy), and the specification sections;
- **stated assumptions**;
- for a **refusal**, the reason, and the notes made before it.

Places are given in the source's own terms, by rule and policy id, not as positions in the
output. The report has no status for behaviour that is neither shown to be preserved nor known to
change; until a decision oracle exists, that is all of it.

A note today is true of the specification but blind to the policy: "the decision can differ where
a child evaluates to Indeterminate" says nothing about whether any child of *this* policy can. The
next improvement is mechanical too: say which of a policy's rules can reach each difference, from
the attributes they test and whether those must be present. That is a deterministic analysis,
whose result a model could then narrate; a model should not be what infers it.

## Where a model does belong

On top of the deterministic core, never in its place, and with the user's own key:

- **narrating the report** in plain language, in the terms of the user's policy. The project's
  `acal-explain` does this with a model the user configures; it converts in memory and never
  writes a policy. It narrates what the report contains; it does not, and should not, work out
  which rules a difference reaches, which is the deterministic analysis above;
- **suggesting a repair when a conversion is refused.** The refusal notice states the
  deterministic reason. If the user has configured a model, it may also include a suggestion,
  clearly labelled as unverified, of how the source could be changed. The process stops there.
  Applying a suggestion is the user's own decision, made outside the tool, and any resubmission
  is a new document evaluated from scratch by the same deterministic checks. The tool never
  applies, converts or validates a suggestion itself; if the user copies one into their source,
  that text is converted and validated as part of the user's new document, like anything else
  they write, and the tool keeps no record linking the resubmission to the suggestion or to the
  earlier refusal. The tool makes no claim about a suggestion: following one produces a different
  policy, whose meaning is the user's responsibility, as for any policy they write. The model does
  not assess that change of meaning; the deterministic note for the construct it would replace,
  in the same notice, is what the user judges it by. The deterministic part of the notice (the reason and the notes) stays a function of
  the document and the options; the suggestion is a separate, optional addition. This is a
  design, not yet built. The earlier assessments behind this document did not agree on it: one
  would not let a model propose repairs at all, because a repair that passes every check is how a
  silent change of meaning gains a confident author; another would allow them only with each
  acceptance recorded. This design keeps model output out of every step the tool performs on its
  own, records no acceptance, and leaves that risk, stated, with the person who chooses to apply a
  suggestion;
- **drafting messages** a person sends to the people who run their enforcement points about the
  content changes.

A model's output in these roles is labelled as a reading, kept beside the report, and never folded
into the verdict. It does not sit on the conversion path, even as an advisory default: what the
converter emits, and every reason it gives, stays a function of the document and the options
given, which is what makes it testable.

Policy languages with no closed catalog are a different case. A Rego module computes `allow`;
there is no policy id, version or combining algorithm to recover. A deterministic reader can exist
only for a subset defined in advance. A model can propose an ACAL policy for an arbitrary module,
but that proposal is an opinion until a person accepts it, and validation alone cannot show that
it decides as the module did.

## Limits and next steps

- **A decision oracle.** An ACAL policy decision point and a decision harness. The harness would
  run each source policy under an XACML PDP and its conversion under the ACAL one, against
  requests converted with the same content changes, under controlled attribute retrieval and
  references, and compare decisions, notices (obligations and advice), the attributes returned in
  the result, and the relevant status information, after normalising the response conventions
  that legitimately differ between XACML and ACAL. It must record the request mapping and the
  context each comparison used, so a result can be reproduced. It must exercise missing
  attributes, type errors, Indeterminate children, conflicting effects and reference failures,
  not only ordinary requests, and add requests chosen to tell each known difference apart. A pass would show agreement on the requests run, not equivalence in general,
  and a new ACAL PDP can share the converter's reading of the specifications. So the OASIS suites'
  expected responses, written independently of this project, are the first oracle to use.
- **Policy-level consequence** in the notes, as above.
- **An explicit acceptance gate:** a conversion with error-case or results-tier differences marked
  machine-readably as "converted with differences, not accepted" until the user accepts them,
  first as a flag and then as recorded decisions: content-change bases, the XPath upgrade and
  error-case acceptance saved as a replayable profile, and named in the report.
- **Stated assumptions remain assumptions:** untyped request content for the XPath upgrade, and
  foreign XML only inside the resource content for a descendant path.
- **A note for vendor extensions:** a function or algorithm carried across from a vendor's own
  namespace should be noted as an assumption, so that no conversion relying on one looks exact.
- **Documentation to reconcile:** the project's design overview and language-expressiveness notes
  call ACAL a superset of the languages it reads, which the removed and redefined constructs above
  contradict.
- **A normative migration table** from XACML to ACAL, published with the specifications, would let
  tools like this one be checked against the specifications rather than against one reading of
  them.

## Short version

Converting earlier XACML into ACAL is, for the standard constructs, a finite, specified, testable
translation, and a deterministic tool is the right way to do it. For each identified difference
the tool converts exactly, converts with a note, converts on a stated assumption, converts only
with consent, or refuses, and says which in its report every time; the exit status alone does not
tell an exact conversion from one with differences. Its output must pass validation
before it is deployed, and its report names each identified difference at the level of the
construct, not how a particular policy's decisions change. What it does not yet show is that the
converted policy decides as the source did: that needs a decision oracle. A model can help a person read the report;
it should not write the policy or decide that a conversion was faithful.
