# Lessons Learned

Generated from `diary/records/`; edit the records.

# Principles in force

## dsl-vs-format-is-the-first-fork-for-new-readers-2 (December 19, 2026)

**Rule**: When adding a reader for a new source language, the first question is "is this a
structured data format or a DSL?" Settle it before any gap analysis or semantic mapping.

**Why**: Structured formats (XML, JSON, YAML) delegate parsing to a standard library, and the
reader's job is purely semantic mapping. A DSL needs a real parser (tokenizer and grammar), which
brings a new dependency, a new error type and a different implementation shape: a grammar and a
transformer rather than a few library calls. A DSL reader outside the XACML family and ACAL is
an optional importer, so its parser goes behind an extra, as ALFA's does. Starting with semantic
coverage before settling this produces a mapping that then has to be rebuilt around whichever
parser is chosen.

## catalog-gaps-are-filled-by-counted-supplementary-checks (December 12, 2026)

**Rule:** When the upstream constraint catalog is wrong or incomplete, implement a
supplementary check in the validators' model layer, and count it in `constraints_total` and
`constraints_evaluated`. Never document a silent false negative as a "known gap." Where a
supplementary check overlaps a catalog rule, the catalog's own finding is the one kept
(→ supplementary-checks-yield-to-overlapping-catalog-findings).

**Why:** The validators are meant to be the gold-standard reference implementation. The
catalog has repeatedly fallen short:

- There is no rule for duplicate Rule ids within a Policy.
- An earlier catalog path for ShortId-name uniqueness matched no real document form. It was
  checked locally until upstream fixed the path.
- The catalog's data-type agreement rules compare only explicit DataTypes, so a bare string
  `"42"` under an integer attribute passed (→ bare-values-must-denote-their-datatype).

Each gap became a counted check, so coverage reporting stays accurate
(→ constraint-coverage-is-always-reported).

## a-rule-level-target-is-folded-only-from-spokes (December 10, 2026)

**Rule**: In ACAL 1.0, `RuleType` has no `Target` property; only `PolicyType` does. How a
reader treats a Rule-level `<Target>` depends on where it comes from:

- **From a spoke (XACML 2.0 or 3.0).** AND it into the Rule's `Condition`. Never emit it as
  its own `Target` key on the converted Rule. A rule applies only when its Target matches and
  its Condition holds, which is a conjunction whatever the source language calls it.
- **In an XACML 4.0 document.** Refuse it (`XACML4ConformanceError`). XACML 4.0 is the hub,
  whose schema has no Rule Target, so the element is invalid input with no meaning to
  preserve.

**Why**: A July session fixed `_rule()` dropping XACML's Rule-level `<Target>`, which had
turned "permit doctors" into "permit everyone". The fix first set `rule["Target"]`, a shape
the validators reject, and the folding into `Condition` followed. That folding was then
applied to every XACML version, 4.0 included, and a 4.0 test fixture with a Rule Target
encoded it. Read against the published schemas, that fixture fails: the reader had been
converting an element that XACML 4.0 does not have
(→ xacml4-input-must-conform-to-xacml4).

## a-local-spec-checkout-is-read-in-place-not-cached (December 9, 2026)

**Rule:** A cache keyed by *source identity* (path, URL, branch) but not by *content* serves
stale results after the source changes. A test suite that reads through such a cache reports
results that are not true, in either direction. Three consequences:

- Verify anything cache-backed with the cache cleared.
- Treat CI's empty-cache runner as the trustworthy signal.
- Read a local spec checkout in place and never copy it into a cache. Copying a local
  directory buys nothing and goes stale silently. All three validators now read local
  sources in place. A downloaded copy is cached only under an immutable reference, the
  pinned release's commit (→ validators-default-to-the-pinned-spec-release).

**Why:** It has happened twice.

- **July.** Warm-cache runs reported `yacal 88/88, jacal 90/90` for a whole session. A fresh
  cache showed 85/88 and 82/90, hiding two real drifts.
- **December.** The cache entry for the plain spec checkout path still held the July copies.
  A run that went through it reported 58 yacal and 11 jacal failures that did not exist.
  Earlier runs had used a different spec path, so they hit a different entry. Moving that one
  stale entry aside restored 161/161 and 168/168. The failures looked exactly like spec drift.
  A deterministic validator gives no hint that a cache is involved.

(→ empty-fixture-directory-is-a-coverage-lie)

## test-a-library-cannot-claim-against-the-current-release (December 9, 2026)

**Rule:** A recorded claim that a library *cannot* do something is a snapshot. Before it
blocks work or shapes a roadmap, re-test it against the current release, using the real
inputs: the published schemas, not a toy example. The reverse also holds: before building
around a capability, check that the specific API exists in the edition actually installed.

Two facts still hold:

- Parsing XML and validating it against an XSD are separate operations. Converters parse with
  stdlib `ElementTree` and need no schema processor.
- `saxonche`, which is Saxon HE, has no schema validation; `new_schema_validator()` raises a
  licence error.

**Why:** In June the records said that `xmlschema` had "partial or no XSD 1.1 support" and
that XSD 1.1 needed commercial Saxon EE. That kept XML validation off the roadmap for six
months. One test of `xmlschema` 4.3 against the CSD-02 schemas showed it handles XSD 1.1. The
only failure was a single `elementpath` bug, which could be fixed
(→ xacml-validator-validates-xsd11-with-xmlschema). The earlier Saxon HE lesson was the mirror
image of the same mistake: an API was assumed present and turned out not to be.

## check-new-imports-and-ci-changes-in-a-clean-env-before-pushing (December 6, 2026)

**Rule**: Before pushing a change that edits a CI workflow, adds an `import` (in source *or*
tests), or adds a dependency, run CI's exact install-and-test sequence in a throwaway clean
environment: a fresh venv, the workflow's own `pip install` lines, an isolated `$HOME` for an
empty cache, and the spec checked out at the ref CI pins. Confirm that a package imports when it
is installed *alone*, not only beside its siblings. A dependency already on the dev machine, or
pulled in by a sibling package, hides a failure that a fresh runner hits on the first run.

**Why**: It happened twice, and the second time slipped through because the rule's wording
was too narrow.

- The CI setup installed `acal-explain`, whose `litellm` dependency failed to build in a fresh
  venv. On the dev machine (anaconda) it was already installed, so the install "worked". The
  simulation caught it, and litellm became an optional `[llm]` extra.
- A new validator test imported PyYAML. Neither validator declares it, and the conda `base` env
  has it, so every local run passed and the pushed commit failed CI at collection. The old rule
  said "before committing a CI workflow", and this was a test file, so it was never applied. The
  clean-venv run that confirmed the fix also exposed a second hidden dependency:
  `jacal-validator` imported `ruamel.yaml` without declaring it and worked only when installed
  beside `yacal-validator`.

"It passes on my machine" is not evidence that it passes on a clean one. This pairs with
`a-content-blind-cache-makes-a-test-suite-lie`: both are "green here, red there" failures.

## a-field-that-looks-inert-may-carry-an-error-clause (July 2026)

**Rule**: Before reusing an existing spec field as a place to park metadata, read its *own*
normative paragraph, not just its type. A field whose type is a plain attribute bag can still
carry a rule that makes populating it a hard error.

**Why**: `PolicyIssuer` is an `EntityType` — an attribute/content bag, structurally perfect for
provenance, and it was proposed as the home for exactly that. Its normative paragraph (§7.4)
requires a PDP that does not implement the Administration and Delegation profile to report an
error or return `Indeterminate` on encountering the object at all. The trigger is the field being
populated, regardless of content. Stamping conversion notes there would have made every ordinary
PDP reject or fail the policy — a converter output that breaks evaluation, which is far worse
than the reporting gap it was meant to close. The shape of a field tells you what it can hold;
only its prose tells you what happens when you hold something in it.

The same reading turned up two more constraints that shaped the design: `ContentType` support
is *optional* (§7.34, and the JSON schema tells implementers to delete the subschema if they
do not support it), so metadata carried in `Content` is metadata a conforming implementation
may drop. (→ provenance-rides-a-metadata-property-behind-an-opt-in-flag)

## a-guarantee-emergent-from-your-write-path-is-not-a-guarantee (July 2026)

**Rule**: When a module both writes and reads a structure, check the invariants on the *read*
side too. An invariant that holds because your own writer maintains it is not enforced — it is
merely true so far, for documents you happened to produce.

**Why**: `acal_core.metadata` guaranteed every property of `MetadataType` — non-empty,
attributes unique, `Metadata` an object — entirely through `attach()`. Nothing checked a
document that arrived from anywhere else, and the YACAL reader is a bare YAML load with no
schema check. So a hand-written `Metadata: {}` or a duplicated `AttributeId` passed straight
through a conversion and back out into the written document, and `attribute_values()` resolved
the duplicate by silently returning whichever came first. Worse, the asymmetry was already
visible in the code and read as caution: `read()` defensively `isinstance`-checked the field
while `attach()` called `.setdefault()` on it and crashed with a bare `AttributeError` on
`Metadata: [...]`. Two functions, same field, opposite assumptions.

The fix that made it stick was drawing the line explicitly rather than hardening everything:
**structural defects raise, opaque content degrades.** A malformed `Metadata` shape is the
thing being proposed and emitting it wrongly is a bug worth surfacing; a conversion-report blob
that will not parse is opaque by design and the enclosing policy is unaffected either way.
Without that line the choice keeps getting relitigated per-function, which is how the asymmetry
got there in the first place. (→ ADR-0002, and
unadopted-spec-changes-are-applied-by-name-never-by-leniency)

## a-restriction-may-be-a-decision-not-a-bug (July 2026)

**Rule**: Before calling a narrow allowlist "drift" and widening it, search the diary for a
decision that put it there. Reversing a deliberate decision is fine; reversing it while
believing it was an accident means the original reasoning never gets addressed.

**Why**: `acal-explain` accepted XACML/YACAL/JACAL but not ALFA, even though
`acal_core.readers.load()` supported ALFA. This looked exactly like registry drift — one of
five declaration sites had been missed — and it was reported as such. It was not: it was
`acal-explain-acal-only-input`, a deliberate decision with a written rationale.

The decision was still worth reversing (the user's feature request overturned it), and the
central registry was still worth building. But the diary entry needed to be *superseded* with
an explanation of which premise was wrong, not silently contradicted by code. The tell was
that the rejection had a helpful, hand-written error message pointing at `acal-convert` —
drift does not write itself a good error message.

## a-spec-change-can-move-an-error-between-validation-layers (July 2026)

**Rule**: When the spec changes a type's shape, don't assume the corresponding error stays in
the layer that used to report it. A structural-schema tightening can take a violation *away*
from the constraint catalog, and the YAML and JSON serializations of the same hub model do not
have to agree about which layer catches it. Re-derive the layer from the schemas rather than
carrying the old test classification forward.

**Why**: An upstream spec change flattened `RequestEntityReference` from a `{Id: …}` wrapper
to a bare `LocalIdentifier` list, and in the same change gave the JSON schema
`"uniqueItems": true` — but gave the YAML structure schema no such keyword. The duplicate-id
fixture therefore diverged: in JACAL it now fails *structurally* (`jsonschema:uniqueItems`)
before the constraint layer ever runs, while in YACAL the identical document still has to be
caught by the catalog's `uniqueByValue` rule. Both validators are correct; the fixtures needed
different classifications for the same defect. Mechanically porting JACAL's fixture the way
YACAL's was ported would have produced a test asserting a constraint rule-id that can never
fire, since `jacal-validator` only evaluates constraints when structural validation passed.

The corollary is that the constraint checker still has to exist in *both* engines even where
one can never reach it: the valid-fixture tests assert `constraints_skipped == 0`, so an
unimplemented `Kind` in the catalog fails the suite everywhere, not just where it fires.

## a-test-that-overclaims-its-protection-is-worse-than-none (July 2026)

**Rule:** Verify a regression test by breaking the thing it claims to protect. If it still passes,
fix the test or its docstring — do not leave a claim the test does not deliver.

**Why:** A test was written asserting it "pins the ordering" of a datatype-normalization post-pass
against the type logic that consumes short names. Deliberately moving normalization earlier left the
test green: the type logic runs inside the transformer, so no post-pass reordering could break it,
and the only real hazard (normalizing at the point of emission) was covered by *different* tests
entirely. The docstring was corrected to state what the test actually guarantees and the real
constraint moved into a comment at the call site. Every invariant sweep added this session was
verified the same way — revert the fix, confirm exactly the expected fixtures fail, restore.

## acal-ruleid-is-policy-scoped-not-broader (July 2026)

**Rule:** Before treating a possible identifier collision as a bug, check `LocalIdentifierType`'s documented scope in the core spec — `RuleId` is explicitly Policy-local ("no two rules in the same policy have the same identifier"), not namespace- or document-scoped.

**Why:** While fixing the ALFA reader's namespace-prefix bug, a Rule `Id` scheme was chosen that qualifies by namespace rather than by policy, meaning two rules with the same name in two different policies in the same namespace get the same `Id` string. This was flagged as a possible follow-up defect worth filing as an issue. Checking the core spec text first showed this is explicitly permitted — `RuleId` uniqueness was never required beyond "the same policy," and ALFA source can't even express a same-named-rule collision within a single policy. Filing that as an issue would have been tracking a non-problem. Read the spec's own scope declaration for an identifier type before treating a cross-container collision as a defect.

## alfa-bag-type-not-a-datatype (July 2026)

**Rule**: In ALFA attribute declarations, `type = bag` is a cardinality modifier, not an XSD datatype — clear `attr_type` to `""` when `"bag"` is detected; do not store it in the AttributeDesignator's `DataType` field.

**Why**: The existing code set `attr_type = "bag"` and then passed it to `DataType` via `if decl.type: desig["DataType"] = decl.type`. The downstream `_TYPE_IS_IN_MAP.get("bag")` returned `None`, so the bag-is-in expansion silently fell through to `string-equal` — wrong function, wrong argument order, no error. The failure was invisible because the neutral dict writer accepted any `DataType` string. Discovered only when writing a type-aware bag test and inspecting the output. The fix is in `_process_attribute` — one extra line that clears `attr_type` after setting `is_bag = True`. The lesson: DSL type keywords often have dual semantics (type vs. cardinality modifier) — verify against real attribute files before assuming a type field maps directly to a data type.

## borrowing-a-type-borrows-its-whole-identity-key (July 2026)

**Rule**: When a new construct reuses an existing type, its uniqueness key must account for
every field that type carries — not just the one field the new use case cares about.

**Why**: `MetadataType` was first specified as `Attribute: AttributeType [*]` with
`isUnique(AttributeId)`, which reads correctly and is wrong. `AttributeType` also carries an
`Issuer`, and everywhere else in ACAL two attributes sharing an `AttributeId` while differing
in `Issuer` are meaningful. Keying on `AttributeId` alone would have made a metadata container
the one place that is forbidden, rejecting an author stamp from two issuers — an ordinary
document. It would also have made a converter re-stamping its own `tool` attribute clobber
somebody else's attribute of the same name.

The corrected key is `(AttributeId, Issuer)`, which then exposed *where* the rule can live. No
structural schema can express it: JSON Schema 2020-12 has no uniqueness-by-key (the published
schema already carries a TODO saying so on `EntityType.Attribute`), and XSD's `xs:unique` skips
any tuple with an absent field — which is every `Attribute` that omits `Issuer`, i.e. almost
all of them. The constraint catalog's existing `uniqueByProperty` takes a multi-field key list
and treats an absent field as a distinct `None`, so it expressed the amended rule with no new
machinery. Worth checking which layer can actually state a constraint before writing it into
the layer you were already editing.

## capability-claims-must-be-checked-against-the-reader (July 2026)

**Rule**: When authoring a capability/gap matrix from a prose design doc, verify each claim
against the *code that actually parses the language*. Prose describes intent; the reader
describes reality, and where they differ the reader is what ships.

**Why**: I wrote `capabilities/xacml.yaml` from the expressiveness doc and asserted
`SharedVariableDefinition: exportable: false` — "XACML has no cross-policy variable sharing."
The reader parses `<Bundle><SharedVariableDefinition>` and emits it correctly. The claim was
false for XACML 4.0, and the matrix is supposed to be the *export tool's precondition gate*,
so the error would have silently mis-gated export later.

The deeper cause was a modelling error, not a typo: one matrix was being asked to answer for
XACML 2.0, 3.0, and 4.0 at once, and those are not one language.
(→ acal-is-a-hub-not-a-xacml-dialect). A matrix keyed on something coarser than the thing whose
capability varies will be wrong, and wrong *silently*, because nothing executes prose.

## check-for-fork-before-deleting-a-duplicate (July 2026)

**Rule**: Two files with the same name in two directories are not necessarily a duplicate and
an original. Before deleting the "copy", diff them *both ways* — list the headings unique to
each. If each side has content the other lacks, it is a fork, and deleting either loses work.

**Why**: `policy-language-expressiveness.md` existed in both `acal-converter/docs/` and
`acal-core/docs/` after the acal-core extraction. The obvious move was to delete the stale
converter copy. It was not stale: it held the July alfa.guide alignment (all 9 combining
algorithms, the full function map, bag overloading V2) that the core copy had never received,
while the core copy held the Cedar/IAM/Rego gap analyses the converter copy lacked. The
converter copy was also *smaller* (125 lines vs 500), which made it look obviously like the
lesser one.

A one-way `diff` showed only what core added and reinforced the wrong conclusion. `comm` on
the two heading lists showed the fork immediately. The cost of getting this wrong is silent:
the deleted content does not come back, and nothing fails.

## converter-output-must-be-fed-to-our-own-validator (July 2026)

**Rule**: A converter that has a validator in the same repo must be tested by *piping its
output into that validator*, on ordinary inputs — not just by asserting on the intermediate
dict. Passing unit tests on the dict prove nothing about whether the emitted document is
valid.

**Why**: `acal-convert` was emitting YACAL that `yacal-validate` **rejects**, for an input as
ordinary as an XACML 3.0 policy with no `Version` attribute (optional in XACML). Two distinct
faults stacked: the builders assigned `elem.get("Version")` straight into a dict literal, so an
absent attribute became `None` and serialized as a YAML null — which YACAL prohibits outright;
and even omitting it left the document invalid, because ACAL *requires* Version. The faithful
answer was neither: XACML 2.0/3.0 declare `Version` optional **with a schema default of
"1.0"**, so the absent attribute *means* 1.0.

Every unit test passed throughout. The `--validate` flag existed and nobody had pointed it at
a versionless policy. The invariant now has a test that sweeps every fixture through its reader
asserting no nulls anywhere, which will protect Cedar and IAM before their readers are written.

## defs-only-schema-validates-nothing (July 2026)

**Rule**: A JSON Schema file that is `$defs`-only — no root `type`/`$ref`/keywords, just a bag of
named definitions — accepts *any* instance when you validate directly against it. Before trusting
"the examples validate," confirm the schema you pointed the validator at actually has root
constraints; profile/fragment schemas usually don't, and must be composed onto a root schema
first.

**Why**: A set of profile example instances appeared to validate cleanly while carrying real
schema violations — `Apply` using `Expression` instead of `Argument` in 27 places, against
`additionalProperties: false`, and `PolicyDefaults`/`RequestDefaults` given as objects where an
array is required — and had gone unnoticed through a prior merge. The profile schema they were
checked against is `$defs`-only with no root constraints, so validating an instance against it is
a no-op that passes anything: the examples looked validated while nothing was being checked. A
partial fix applied to one occurrence only left a file internally inconsistent without revealing
the scale. The defects surfaced only when the instances were validated against the *composed*
core + XPath + JSONPath root schema — which is what jacal-validator assembles at runtime, and why
it catches this class of error when a direct check against a fragment does not. A check that runs
clean isn't evidence unless you've confirmed it was actually looking.

## empty-fixture-directory-is-a-coverage-lie (July 2026)

**Rule**: An empty fixture directory, or a supported format with no test referencing it, is
an untested code path wearing the costume of a tested one. Check that every value in a
version/format enum has at least one fixture exercising its *distinctive* branches — not just
the branches it shares with its siblings.

**Why**: `XACMLVersion` declared `V2_0`, `V3_0`, and `V4_0`, and the reader had genuine
4.0-only branches (no identifier remapping, `Target` as a BooleanExpression, unified
`NoticeExpression`, `PolicyReference`, no `PolicySet`). `tests/fixtures/xacml4/` was an
**empty directory** and no test mentioned 4.0. XACML 4.0 support was claimed in the README,
the docs, and the capability matrix — and never once executed.

It happened to work, which is the trap: a 4.0 document using only constructs shared with 3.0
converts correctly through the shared paths and looks fine, so nobody notices that the
4.0-specific paths have never run. The failure mode is not "the feature is broken", it is
"nobody knows whether the feature is broken." Writing the missing fixtures immediately
surfaced a shipped security-relevant bug in a *different* version.
(→ find-based-readers-drop-what-they-do-not-ask-for)

## find-based-readers-drop-what-they-do-not-ask-for (July 2026)

**Rule**: A reader built from targeted `find()` / `findall()` calls silently ignores every
element it does not explicitly look for. Pair every such reader with an explicit
known-children allowlist that **raises** on anything unrecognised. Do not rely on "we handle
all the elements" — rely on the parser refusing the ones you don't.

**Why**: `_rule()` in the XACML reader read `Description`, `VariableDefinition`, `Condition`,
and the notice elements — and never read `<Target>`. A Rule's Target scopes *when the rule
applies*, so a rule that permitted only doctors converted into a rule that permits
**everyone**. This affected XACML 2.0, 3.0, and 4.0, and had shipped.

Two things kept it invisible. First, the `Policy` element already had a
`_POLICY_NON_COMBINER_CHILDREN` allowlist that raises on unknown children — so the codebase
*looked* like it enforced no-silent-drops, and the missing guard on `Rule` did not stand out.
Second, not one XACML fixture had a Rule-level Target: every rule in the suite was either
bare or condition-only, so the whole class of bug was invisible to a passing test suite.

The lesson generalises past XACML. Any `find`-based reader is a silent-drop machine by
default; the allowlist is not a nicety, it is the only thing that converts "we forgot to
handle X" from a wrong answer into an error message. Found only because a *fixture-coverage*
gap (an empty `xacml4/` directory) was being closed — the bug was in 3.0, not 4.0.
(→ empty-fixture-directory-is-a-coverage-lie)

## gh-issue-body-heredoc-backtick-corruption (July 2026)

**Rule:** Never build a `gh issue create`/`gh issue edit --body` string via `--body "$(cat <<'EOF' ... EOF)"` when the markdown contains inline single-backtick code spans. Write the body to a file (e.g. with the Write tool) and pass `--body-file <path>` instead.

**Why:** A heredoc body containing markdown like `` `--strict` `` and `` `namespace.name` `` was silently corrupted mid-command — those two inline-code phrases were dropped, and a stray `EOF` `)` was appended to the issue body — even though the heredoc delimiter was quoted (`<<'EOF'`), which should have suppressed all expansion. The corruption had to be caught by viewing the issue back (`gh issue view N --json body`) and repaired with `gh issue edit --body-file`. Writing the body to a file up front avoids the shell entirely and is the safer default any time a `gh` body contains backticks, quotes, or other shell-meaningful characters.

## hand-written-fixtures-dont-find-the-bugs-real-corpora-do (July 2026)

**Rule**: A reader with 200+ passing tests and only hand-written fixtures has proven it handles
the constructs someone thought to write a fixture for — nothing about constructs nobody
thought of. Before trusting that green, run it against a real third-party corpus of the
language, not more fixtures in the same style as the existing ones.

**Why**: acal-core's Cedar reader had a full green suite and looked solid. Running it against
AWS's own cedar-examples repo (20 real policies, including their tinytodo reference app) before
writing a single new fixture found that 19 of 20 failed — one with a raw, unhandled `KeyError`
crash (`action in [Action::"A", Action::"B"]`, the multi-entity scope form, which no hand-written
fixture had ever exercised because the existing one only covered single-entity `in`), and the
rest on an operator — expression-position `in`/`is` — that had no handler at all despite being
core, constantly-used Cedar syntax. The gap wasn't a rare edge case; it was the reader's own
test corpus reflecting what its author had thought to write rather than what the language's
users actually write. (→ cedar-expr-in-is-reuse-scope-entity-designators)

## locate-nodes-structurally-in-tests-not-by-argument-index (July 2026)

**Rule:** Tests that reach into a converted expression tree should find the node they care about by
walking for it, not by indexing a fixed argument position.

**Why:** Eleven tests broke at once when comparisons began wrapping their operands to bridge bag
semantics — every one of them navigated `Argument[0]["AttributeDesignator"]`, and the designator had
moved. None of the assertions were wrong about *behaviour*; they were coupled to a shape that was
always subject to change. Rewriting them to search for the designator made them survive the change
and stay readable. The tell is an assertion that hardcodes a position it does not actually care
about. A helper that returns every designator under a node costs four lines and removes the whole
class of breakage.

## merge-conflict-markers-can-be-committed (July 2026)

**Rule**: A merge can be finalized with unresolved `<<<<<<<` / `=======` / `>>>>>>>` markers
still in a file if the conflict is resolved by hand carelessly or a tool auto-adds and commits.
Grep the tree for markers after any non-trivial merge — especially in prose files, where no
test or compiler will ever catch them.

**Why**: PR #9's merge committed conflict markers into `diary/session_context.md`, the file
that is the primary context source for every future session and for `/grill-me`. They sat
there through several later commits because nothing executes a diary — a broken `.py` fails
import, a broken markdown file just renders wrong, silently. The markers had wrapped the whole
pre-rewrite version of the file inside one conflict hunk, so the "current state" section was
duplicated and contradictory, and a future session would have started from a file that argued
with itself. The fix is trivial once seen; seeing it requires looking, because the working
tree reported the file as clean (the markers were in HEAD, not a pending change).

## schema-valid-is-not-type-correct (July 2026)

**Rule:** A document passing every structural rule and every constraint may still be unevaluatable.
When a converter's output validates clean, that is evidence about *shape*, not about whether the
expression tree type-checks. Read the output against what the functions actually accept.

**Why:** Converted policies passed `yacal-validate` 38/38 while passing bag-valued attribute
designators straight into `string-equal`, which takes single values — a type error no PDP can
evaluate. The catalog does not type-check function arguments at all, so nothing flagged it: not the
schema, not the constraints, not the reader's own tests, which asserted on the intermediate dict. It
surfaced only by reading the emitted expressions beside an independent implementation's. The
toolchain now enforces it (`no-bag-in-single-value-function` in both validators, plus a reader-side
sweep), but the general lesson stands for every rule the catalog does not yet cover.

## sequential-ci-steps-mask-parallel-failures (July 2026)

**Rule**: When a CI job runs each package as its own sequential step, guard the test steps with
`if: ${{ !cancelled() }}`. Without it, the first failing package aborts the job and every later
package's result is simply unknown — which reads identically to "those packages are fine."

**Why**: A spec change broke `yacal-validator` and `jacal-validator` in exactly the same way and
for exactly the same reason. CI reported only yacal's five failures; jacal's four were invisible
because the job stopped at the yacal step, and the natural reading of the log was that the
breakage was confined to one package. The real scope was only visible after reproducing locally.
The steps are sequential for a mundane reason — the packages' `tests/test_fixtures.py` modules
share a basename, so pytest cannot collect them in one invocation — so this masking is structural
to how the job is laid out, not a one-off.

## strict-must-be-threaded-through-every-pass (July 2026)

**Rule**: In a multi-pass reader, `strict` must reach *every* pass. A disposition-(b)
construct whose warning fires in a pass that never received the flag will warn correctly and
then silently fail to escalate under `--strict`. Grep for `warnings.warn` and confirm each
call site can see `strict`.

**Why**: The ALFA `xpath` datatype is documented as "(b) warning / error under `--strict`" in
the gap table. It never errored. The warning is emitted during symbol collection (pass 1), and
`_collect_symbols(tree)` took no `strict` argument — only `AlfaTransformer` (pass 2) had
`_strict` and a `_warn_or_raise` helper. The escalation path did not exist for anything pass 1
detects, and the gap table's claim had been false since the feature shipped.

This is exactly the failure the project's no-silent-drops rule exists to prevent, and it hid
in plain sight because the *warning* worked perfectly — the default path behaved as
documented, so nothing looked broken. Only exercising `--strict` end-to-end on a
warning-eligible fixture exposed it. `--strict` is a security-relevant promise here: it is
what a user turns on when they need conversion to fail rather than approximate. Test the
escalation, not just the warning. (→ dsl-vs-format-is-the-first-fork-for-new-readers)

## this-sandbox-has-no-ssh-key-use-https-for-git-push (July 2026)

**Rule**: `git push`/`git fetch` against an `ssh://git@github.com` remote fail in this sandbox
with `Permission denied (publickey)` — there is no SSH key. `gh` itself is authenticated
(`gh auth status` shows a valid token) and its stored credential works fine for HTTPS git
operations via the `osxkeychain` credential helper, so the fix is to push over HTTPS, not to
try to fix SSH. Temporarily `git remote set-url origin https://github.com/<org>/<repo>.git`,
push, then restore the original `ssh://` URL — don't leave the remote pointed at HTTPS
permanently, since that's a config change outside the scope of "push this branch."

**Why**: Hit this pushing a branch to an SSH-remote repo; an earlier session hit the identical
failure *fetching* from one and used the same HTTPS-instead-of-SSH workaround. Two separate sessions
independently rediscovering this suggests it's a standing property of this sandbox, not a
one-off — check for an SSH failure first rather than assuming a transient network issue.

One more gotcha layered on top: `gh pr create` requires the branch's tracked upstream to be the
*named* remote `origin`, not a bare URL. `git push -u https://github.com/...` succeeds but sets
tracking to that literal URL string, and `gh pr create` then refuses with "you must first push
the current branch to a remote" even though the push worked. Push with `origin`'s URL swapped
to HTTPS (as above) rather than pushing to a raw URL, so the upstream tracking stays keyed to
`origin` and `gh pr create` resolves it correctly. `gh issue create`/`gh pr create` themselves
go over the API and are unaffected by any of this — only raw `git push`/`git fetch` need the
workaround.

## validate-the-actual-document-not-just-that-the-reader-ran (July 2026)

**Rule**: "the reader didn't raise an exception" is not evidence the converted document is
correct. Feed every converted output through the project's own validator (jacal-validator /
yacal-validator), not just a try/except around the reader call — a reader can produce a
structurally wrong document while reporting complete success.

**Why**: `principal.job == Job::"internal"` converted without any error or warning, but the
Cedar literal-entity node (`{"__entity": {"type": "Job", "id": "internal"}}`) was passed
through into the ACAL `Value` field unconverted — a non-scalar dict where JACAL requires a
scalar. The reader was completely silent about it; only running the output through
jacal-validator surfaced a schema failure ("not valid under any of the given schemas"), and even
then the top-level error message was a useless dump of the entire document (a generic `anyOf`
mismatch). Finding the actual defect required walking `jsonschema`'s error `.context` tree by
hand for the leaf error with the deepest `absolute_path`, since `best_match()`-style heuristics
and the top-level message alone don't localize a JSON Schema `anyOf`/`oneOf` failure. The fix
was one line (render `__entity` to Cedar's canonical `Type::"id"` string instead of passing the
dict through) — but nothing short of full-document validation would have caught it, because the
reader's own error handling had no way to know its own output was wrong.

**Confirmed again, independently, the same session**: working GitHub issue #5 (XACML→YACAL),
running every xacml3/xacml4 fixture through `acal-convert` *and* yacal-validator/jacal-validator
— not just the reader's own hand-written assertions — found four more instances of the identical
shape in `readers/xacml.py`: a Rule-level `Target` key the spec's `RuleType` doesn't have
(→ acal-spec-has-no-rule-level-target), `PolicyReference` emitting `PolicyId` where the spec
says `Id`, `RequestAttribute.Value` unwrapped to a bare scalar where the spec requires an array
always, and a hand-written fixture (`bundle.xml`) itself missing a schema-required attribute.
Every one of these passed the reader's own unit tests for years; none would survive being fed
back through the validator. Two readers, two unrelated bug classes, same root cause: a reader's
tests asserting facts *about its own output* can't catch the output being wrong relative to an
external spec — only re-validating against that spec can.

## verify-the-input-can-reach-the-code-path (July 2026)

**Rule**: Before mapping a source-language construct, confirm the construct can actually appear
in the input you accept. A handler for something the parser never emits on your input path is
dead code — and worse, its mere presence implies a feature works when it cannot.

**Why**: The Cedar reader had a `_template_link` handler mapping `templateLinks` to
`PolicyReference`s. Cedar template *links* are runtime instantiations supplied through the
policy-set / entities API; `policies_to_json_str` on policy *text* always returns
`templateLinks: []`. So the handler was unreachable via the reader's only input path, its EST
key names (`templateId`, `values`) were guessed and unverified, and — the real damage — the
Phase 2 design had assumed links would arrive *with* the template, which shaped the whole
template mapping. Once that premise was falsified, an uninstantiated template (dormant in
Cedar) was being emitted as a top-level `Bundle.Policy` with no entry point, an ambiguous
structure that a review caught before merge. The fix hinged on a fact about the *runtime
model*, not the syntax: a construct's existence in the grammar does not mean it reaches your
parser's output. (→ empty-fixture-directory-is-a-coverage-lie)

## verify-the-premise-before-designing-the-fix (July 2026)

**Rule:** When a defect is framed in terms of an assumed cause, spend one probe confirming the cause
before designing around it — especially when the framing implies a policy or contract decision.

**Why:** An "unresolvable attribute" defect presented as *six fixtures reference undeclared
attributes*, which pointed at a CLI-contract question about how leniently to fail. Checking whether
those attributes were actually undeclared showed 17 of 19 were declared all along, in an include
that was already loaded — the reader simply could not resolve the partially-qualified form real
policies are written in. The real defect was a resolver gap; the contract question was secondary and
much smaller. One probe changed the entire shape of the fix. The same session repeated the pattern
in miniature: a "known deferral" blocked on missing type-resolution logic turned out to be
unblocked, because a fix landed earlier that day had built exactly that logic.

## bash-quoted-script-hash-corruption (June 2026)

**Rule:** Never pass multi-line Python (or any script) to `python3 -c "..."` with `#` comment lines inside the double-quoted argument. Write to a temp file and execute that instead.

**Why:** Bash's path validation warns "Newline followed by # inside a quoted argument can hide arguments from path validation." The `#` after a newline inside a double-quoted string can be silently stripped or misinterpreted by the shell. This corrupted debug scripts in this session, producing inconsistent results that looked like validation logic bugs and contributed to an extended debug loop. The fix is to write `script.py` to `/tmp/` and run `python3 /tmp/script.py`. This session discovered this the hard way after several rounds of `python3 -c "..."` scripts giving wrong answers.

## debugging-nested-jsonschema-anyof-errors (June 2026)

**Rule**: When a JACAL document fails with `jsonschema:anyOf` at `$`, always inspect `err.context` sub-errors to find the real failure path — the top-level message just says "not valid under any of the given schemas."

**Why**: The JACAL top-level schema is `anyOf: [PolicyWrapper, BundleWrapper, RequestWrapper, ResponseWrapper]`. ANY structural error anywhere in the document surfaces as a top-level `anyOf` failure because all four branches fail. The actual error (e.g., `dependentRequired: Policy required when PolicyReference present`) is buried several levels deep in `err.context`. The `validate()` function currently only reports the top-level error; investigating requires either `--output json` with post-processing, or direct `jsonschema` API usage with `err.context` traversal.

## empty-combinerinput-masks-as-profile-bug (June 2026)

**Rule:** When a JACAL root-level `anyOf` fails, check required cardinality constraints on top-level arrays before assuming the failure is in deep schema composition.

**Why:** `CombinerInput: []` (an empty array) violates a `minItems` constraint in `CombinerInputType`. This produces a root-level `anyOf` failure with the entire document reported as the failing instance — which looks exactly like a schema composition or `$dynamicRef` failure. In this session, this caused the `$dynamicRef` profile-composition mechanism to be suspected as broken for several debug cycles. The `$dynamicRef` was working correctly all along.

## entity-attribute-selector-requires-expression (June 2026)

**Rule**: `EntityAttributeSelectorType` requires BOTH `Path` (inherited from `BaseAttributeSelectorType`) AND `Expression` (added by `EntityAttributeSelectorType` itself) — unlike `AttributeSelectorType` which only needs `Path` and `Category`.

**Why**: When building an `XPathEntityAttributeSelector` fixture, omitting `Expression` produces a top-level `jsonschema:anyOf` failure with no direct pointer to the missing field. The distinction from `AttributeSelector` is easy to overlook since both descend from `BaseAttributeSelectorType` and look structurally similar at the property level.

## lark-rule-alias-passthrough-trap (June 2026)

**Rule**: In a Lark rule with alternation aliases (`rule: A -> alias_a | B`), the alternative WITHOUT an alias (`| B`) still invokes the method named after the RULE, not after B. Check for the distinguishing token in the items list rather than assuming the method is only called for the primary alternative.

**Why**: `not_expr: NOT_OP not_expr -> not_expr | cmp_expr` — when `| cmp_expr` matches (no `NOT_OP`), Lark still calls the `not_expr()` transformer method with `items = [cmp_expr_result]`. The method was unconditionally wrapping the result in `{"Apply": {"FunctionId": "not", ...}}`, producing `not(not(string-equal(...)))` for any comparison expression. The bug was invisible until inspecting the full output dict because parse and transform both completed without error. Fix: `has_not = any(isinstance(i, Token) and i.type == "NOT_OP" for i in items)`.

## lark-symbol-collection-use-token-type-not-position (June 2026)

**Rule**: When walking a raw Lark parse tree (before a Transformer runs), find Token children by `.type` attribute rather than by index position.

**Why**: In the symbol collection pre-pass (`_collect_symbols`), the initial code used `node.children[0]` to get the namespace name, expecting the first child to be DOTTED_ID. But grammar terminals appear in children in definition order — `namespace_decl: _NAMESPACE_KW DOTTED_ID "{" ...` — so with `_NAMESPACE_KW` NOT yet discarded (the raw tree includes all tokens regardless of `_` prefix), `children[0]` was the keyword token `Token('_NAMESPACE_KW', 'namespace')` and `children[1]` was the DOTTED_ID. Position-based access breaks whenever the grammar is reordered. Using `next(c for c in node.children if isinstance(c, Token) and c.type == 'DOTTED_ID')` is robust to grammar changes.

## lark-visit-error-wrapping (June 2026)

**Rule**: In Lark Transformers, any exception raised inside a transformer method is caught by Lark and re-raised wrapped in `lark.exceptions.VisitError`. Catch `VisitError` in the `load()` entry point and unwrap the inner exception before propagating.

**Why**: `ALFAUnsupportedFeatureError` raised inside `applying_kw()` surfaced to callers as `VisitError`, not as the expected exception type. The `strict=True` test that called `pytest.raises(ALFAUnsupportedFeatureError)` would have failed silently — the exception IS raised but under a different type. The fix is a single try/except around `transformer.transform(tree)` that checks `exc.__context__` for known application exception types and re-raises them directly. Without this unwrap, every downstream caller (CLI, tests, external code) would need to know about `VisitError` — a Lark implementation detail that should not leak.

## litellm-module-level-import-for-mocking (June 2026)

**Rule**: Import `litellm` (and any other third-party library you need to mock in tests) at module level, not inside the function that uses it. Use a try/except at the top of the module to handle the not-installed case.

**Why**: `unittest.mock.patch("acal_explain.llm.litellm")` requires `litellm` to exist as a module-level attribute of `acal_explain.llm`. When the import was inside the `explain()` function body, `patch` raised `AttributeError: module does not have the attribute 'litellm'` — even though the function would have imported it correctly at call time. Moving to module level with `try: import litellm / except ImportError: litellm = None` gives the mock a stable target without losing the graceful-degradation behaviour for users who don't have it installed.

## real-world-files-expose-synthetic-fixture-blind-spots (June 2026)

**Rule**: Import real-world source files as test fixtures as early as possible — synthetic fixtures cover only the grammar paths the writer thought of, not the ones a real tool vendor chose.

**Why**: The ALFA grammar built against synthetic fixtures had six gaps that would have failed on any real Axiomatics policy file: missing `target clause` keyword, `apply` inside body rather than before `{`, `and`/`or` as keyword operators, inline `{ }` advice blocks, bare policyset cross-references, and system.alfa-style declarations. None of these were invented by Axiomatics — they are all in the ALFA spec or common tooling conventions. Discovering them only requires running the converter on a real file. The cost of not importing real files early was building and debugging a grammar that was functionally useless on real input.

## schema-dependent-required-vs-constraint (June 2026)

**Rule**: When building JACAL test fixtures for constraints that the schema also enforces structurally (e.g., via `dependentRequired`, `uniqueItems`, `dependentSchemas`), the constraint catalog rule will never fire — the schema catches it first. Categorize these fixtures as "structural" in the test suite rather than "constraint."

**Why**: Several constraints from the ACAL catalog were implemented twice: once in the JSON Schema (as structural enforcement) and once in the constraint catalog (as a semantic rule). Examples: `bundle-policyreference-requires-policy` uses both `dependentRequired` in schema and a `nonEmptyWhenPresent` catalog rule; `shortidset-reference-no-repeat` (duplicate path) is caught by `uniqueItems: true`. Discovering this required validating the same fixture in multiple ways and examining sub-errors, not just top-level error messages. The fixture still demonstrates "invalid document" behavior; it just isn't a constraint-layer test.

## spec-examples-may-predate-schema (June 2026)

**Rule:** Treat spec example files as documentation, not ground truth for schema conformance. Validate them rather than assuming they are correct.

**Why:** The JACAL example files (`Rule1.json`, `Rule2.json`, `Rule3.json`) use `Apply.Expression` but the normative schema defines `Apply.Argument` with `additionalProperties: false`. The examples predate a field rename. A test that validated these files against the schema would fail correctly — but if the test was written to assert PASS, it would hide the validator's correct rejection as a false failure. The adoption guide (not the examples) is authoritative for intended usage.

## typed-value-boolean-is-not-valid (June 2026)

**Rule**: In JACAL `TypedValueType`, `Value` must be a number or string — boolean `true`/`false` are NOT valid. Use the raw boolean `true`/`false` (PrimitiveValueType) instead of `{"DataType": "{boolean}", "Value": true}`.

**Why**: `TypedValueType` in the JACAL schema uses `{"type": ["number", "string"]}` for primitive Value. Boolean values always have a fixed DataType (`{boolean}`) so they don't need one specified; the schema comment says "Boolean values not included here because they have a fixed DataType: ACAL Boolean." Writing `{DataType: "{boolean}", Value: true}` causes `jsonschema:anyOf` failures that look like top-level document errors, making it very hard to diagnose without inspecting sub-errors.

## yacal-constraint-catalog-AppliesTo-nesting (June 2026)

**Rule:** In `acal-core-yaml-v1.0-constraints.yaml`, path fields for non-graph constraint kinds (`uniqueByProperty`, `uniqueByConcreteSubtype`, `nonEmptyWhenPresent`, `conditionalPresence`, `referenceMustResolve`, `uniqueByDerivedSet`, `noNestedExpressionKind`) live under `rule["AppliesTo"]`, not at `rule` top level.

**Why:** Reading from the wrong level caused all 7 non-graph checkers to emit `Path must start with '$'` warnings and skip every document silently. The constraint catalog documentation is not explicit about this nesting. Always use `rule.get("AppliesTo", {}).get("CollectionPath", "")` etc., not `rule.get("CollectionPath", "")`.

## yacal-constraint-catalog-fields-under-appliesTo (June 2026)

**Rule:** When reading fields from the YACAL constraint catalog, `propertyAgreement` rule fields (`ContainerLocations`, `ParentProperty`, `ChildCollectionPath`, `ChildProperty`, `ChildExpressionPath`) live under `AppliesTo`, not at the rule's top level.

**Why:** The catalog structure is not uniform across rule kinds. Most rule kinds (`uniqueByProperty`, `referenceMustResolve`, etc.) have their configuration at the rule's top level. `propertyAgreement` rules wrap everything under `AppliesTo`. Reading from the wrong level caused all four `propertyAgreement` rules to silently return without checking anything — a false PASS for every document. The silent failure was particularly dangerous because no exception was raised, making it invisible until a deliberate review of the checker code.

## yacal-graph-checker-seed-bug (June 2026)

**Rule:** In `_graph_no_repeat`, seed `visited` as an empty set `set()`, NOT `set(refs)` where `refs` is the current node's direct outbound edges.

**Why:** Pre-populating `visited` with the node's own refs caused the traversal to immediately flag any first-hop neighbor that appeared in the starting node's ref list as a "revisit" — producing false-positive cycle detection on valid documents (specifically ex09-bundle-shared-variable). The correct invariant is: mark a node visited only when the DFS actually visits it, not when it's queued.


# Index of the other entries in force

- [Moving to a new Python can change standard-library behaviour a test relied on without saying so: run every suite on it and explain each changed count, not only each failure](records/lessons/a-new-python-changes-what-tests-relied-on.md)
- [A check added to the validators, even one moved from elsewhere, is a new requirement on everything the converter writes; run the conversion corpus before calling it a refactor](records/lessons/a-new-validator-check-is-a-new-requirement-on-conversion-output.md)
- [Before moving or deleting files by a glob, list what it matches; name files exactly when only some are meant](records/lessons/check-what-a-glob-matches-before-removing-files.md)
- [Before reusing a library that translates one regular expression dialect into another engine's, test its shortcut escapes and anchors (\s, \w, ., $) against the source dialect's definitions, outside and inside character classes](records/lessons/test-a-borrowed-regex-translator-against-the-dialects-definitions.md)
- [A keyword overridden with jsonschema.validators.extend is not used inside a $ref'd resource that declares $schema](records/lessons/extending-a-jsonschema-validator-class-does-not-reach-other-resources.md)
- [Run an independent check through the same path the command runs (detection, validation, reading), not through an in-memory shortcut](records/lessons/run-an-oracle-through-the-path-the-command-runs.md)
- [Fixtures written against an earlier draft can encode rules the current text removed or forbids; recheck them against the text when a check is added](records/lessons/valid-fixtures-must-be-rechecked-when-the-text-changes-a-value-rule.md)
- [When conversion gives one value of an attribute a new data type, converted requests hold that attribute under two types; check every read of it, at evaluation, on a request for that value and on one for any other](records/lessons/a-value-that-changes-data-type-splits-its-attribute.md)
- [A generator that finds spec table columns by exact header text drops a whole table when one document words the header differently; match the column by meaning, and test with an independent reading of the spec](records/lessons/read-spec-tables-by-column-meaning.md)
- [A version stamp can tell fixed output from broken output only if the version changed after the broken code was public; check what the public branch already reports before naming a version as the fix](records/lessons/a-provenance-stamp-identifies-a-fix-only-if-the-version-changed.md)
- [When one test set exists in two source versions read by separate code, require both to convert to the same ACAL; it found a Target joined with OR in the XACML 3.0 reader that validity and round trips had passed for months](records/lessons/two-readers-of-one-test-are-each-others-oracle.md)
- [A test corpus upgraded from one version to the next says nothing about reading the original version; test each version's reader on documents in that version](records/lessons/an-upgraded-corpus-hides-the-original-versions-reader-gaps.md)
- [Regenerate what a reviewer is shown from the current code before every review round; a snapshot taken before the fixes makes the round judge code that no longer exists](records/lessons/review-context-must-be-the-code-under-review.md)
- [Before encoding what a function or algorithm means, read its definition in the source spec; a recalled definition can be wrong, and an oracle case may not tell](records/lessons/check-recalled-semantics-against-the-source-text.md)
- [A hand-kept list of what a check covers drifts silently; derive it from the spec, or test it against the spec in both directions](records/lessons/hand-kept-coverage-lists-drift-test-them-against-the-spec.md)
- [A hand-written fixture can encode the bug it should catch, an invalid source policy or the reader's own mistake; check fixtures against the model rules and real documents, not only the schemas](records/lessons/hand-written-fixtures-can-encode-the-bug-under-test-2.md)
- [A conversion that validates and round-trips identically across the hub can still decide differently from its source; only a type clash or a decision oracle shows it](records/lessons/valid-and-lossless-is-not-the-same-decision.md)
- [Validating the same policy in every serialization and comparing the verdicts finds conversion losses no single suite sees](records/lessons/a-differential-test-across-serializations-finds-what-each-misses.md)
- [Round-tripping every fixture through a writer and back finds the reader's silent drops that its own tests cannot](records/lessons/a-writer-is-the-strongest-test-of-a-reader.md)
- [Fixtures that only use strings hide every value-typing bug; test each DataType's representation explicitly](records/lessons/a-suite-without-typed-values-cannot-see-type-loss.md)
- [A hand-written hub fixture is a claim about the spec; check it against the published schemas or it teaches the code the wrong rule](records/lessons/hub-fixtures-must-pass-the-published-schemas.md)
- [Every reader UserWarning becomes a lossy report note and may raise under --strict; a fact that is not a loss needs its own report field.](records/lessons/a-report-fact-that-is-not-a-loss-needs-its-own-field.md)
- [A capability-matrix entry is matched against document keys, so a spec key rename leaves the entry matching nothing, silently.](records/lessons/capability-matrices-are-keyed-by-document-keys.md)
- [A urn: identifier can be a valid URI and an invalid URN; check RFC 8141 namespace syntax before adopting one.](records/lessons/check-urn-syntax-before-adopting-a-namespace.md)
- [The validators do not check that a FunctionId names a defined function; check new fixture function ids against the spec's function tables.](records/lessons/passing-validation-does-not-prove-a-function-exists.md)
- [A schema patched at load time silently replaces the published one in every test](records/lessons/a-load-time-schema-patch-becomes-the-spec-you-test-against.md)
- [A rule-driven checker must report rules it skipped or crashed on, never count them as run](records/lessons/an-unevaluated-rule-must-never-count-as-evaluated.md)
- [Text-level JSON lints must skip string literals: a URL contains //](records/lessons/lint-json-outside-string-literals.md)
- [ACAL_SPEC_DIR steers the test suites, not the validator CLIs](records/lessons/validator-cli-does-not-read-acal-spec-dir.md)

# No longer in force

Superseded or retired: history and what did not work, never current rules.

- A fixture written to exercise a reader can itself be an invalid source policy; check fixtures against the model rules, not only the schemas — superseded by [hand-written-fixtures-can-encode-the-bug-under-test-2](records/lessons/hand-written-fixtures-can-encode-the-bug-under-test-2.md)
- a-content-blind-cache-makes-a-test-suite-lie — superseded by [a-local-spec-checkout-is-read-in-place-not-cached](records/lessons/a-local-spec-checkout-is-read-in-place-not-cached.md)
- acal-spec-has-no-rule-level-target — superseded by [a-rule-level-target-is-folded-only-from-spokes](records/lessons/a-rule-level-target-is-folded-only-from-spokes.md)
- simulate-a-ci-workflow-in-a-clean-env-before-committing-it — superseded by [check-new-imports-and-ci-changes-in-a-clean-env-before-pushing](records/lessons/check-new-imports-and-ci-changes-in-a-clean-env-before-pushing.md)
- dsl-vs-format-is-the-first-fork-for-new-readers — superseded by [dsl-vs-format-is-the-first-fork-for-new-readers-2](records/lessons/dsl-vs-format-is-the-first-fork-for-new-readers-2.md)
- expression-value-datatype-is-context-dependent — retired 2026-12-12: Since CSD-02 no JACAL container forbids a typed Value under a parent that declares a DataType; the DataType-agreement rules fire, and jacal-never-errors-datatype-constraints was retired for the same reason.
- saxon-he-schema-not-licensed — superseded by [test-a-library-cannot-claim-against-the-current-release](records/lessons/test-a-library-cannot-claim-against-the-current-release.md)
- supplementary-shortidset-check-dead-for-bundles — retired 2026-12-06: The supplementary ShortIdSet checks are removed: the CSD-02 catalog's own rules reach every ShortIdSet form.
- xml-parsing-vs-xml-schema-validation — superseded by [test-a-library-cannot-claim-against-the-current-release](records/lessons/test-a-library-cannot-claim-against-the-current-release.md)
- yacal-catalog-gaps-must-be-patched-locally — superseded by [catalog-gaps-are-filled-by-counted-supplementary-checks](records/lessons/catalog-gaps-are-filled-by-counted-supplementary-checks.md)
- yacal-policy-reference-catalog-paths-do-not-cover-bundle-nested — retired 2026-12-12: The catalog now locates PolicyReference with $..PolicyReference, which matches at any depth, including inside a Bundle's policies.
- yacal-profile-and-statusdetail-hooks-need-local-normalization — superseded by [validators-use-the-published-schemas-as-published](records/decisions/validators-use-the-published-schemas-as-published.md)
- yacal-spec-schema-has-three-yaml-bugs — retired 2026-12-06: The three YAML authoring bugs are fixed in the CSD-02 schema, and the patch that worked around them is removed.
