---
{
  "date": "2026-12-16",
  "id": "readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions-2",
  "index": "Foreign readers bridge bags to single-value functions through one module; XACML 3.0 XPath functions handed a bag are lifted only with --accept-semantic-changes; the XACML 4.0 hub reader never bridges",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions"
  ]
}
---
## readers-of-foreign-languages-bridge-bags-and-lift-xpath-functions-2 (December 16, 2026)

An attribute designator or selector yields a *bag*; most functions take *single* values. A reader
of a foreign language (ALFA, Cedar, XACML 2.0 and 3.0) that emits such a function over a bag
bridges the two explicitly, through one shared module (`acal_core/readers/_bags.py`):

| Case | Encoding |
|---|---|
| Neither operand a bag | the function, directly |
| Equality, exactly one bag | `<type>-is-in(single, bag)` |
| Two bags, or a non-equality Boolean function against a bag | `any-of-any(function, a, b)`, argument order kept |
| A bag passed to a function that is not lifted | `<type>-one-and-only(bag)` |

Lifting is for infix sugar whose bag behaviour is existential: ALFA's and Cedar's `==` and
orderings, Cedar's `like`, and an XACML 2.0/3.0 `<Match>`. Reduction is for everything that names
a function taking single values (ALFA named calls, Cedar method calls, arithmetic, the logical
operators on a bare Boolean attribute). Whether an expression is a bag, and whether a position
takes a single value, come from the validators' function-signature table.

**XACML 3.0 XPath functions handed a bag are lifted only on request.** XACML 3.0 policies
commonly hand an xpathExpression designator straight to `xpath-node-match`, `xpath-node-equal`
or `xpath-node-count`, which take single values, and ACAL has no `xpathExpression-one-and-only`.
The source is a type error, so any lift decides where the source could not: it is a results-tier
change (→ xacml-semantic-changes-are-tiered), refused by default. With
`--accept-semantic-changes` the comparisons become `any-of-any(function, a, b)`, as the ACAL
XPath profile's own examples write them, keeping `xpath-node-match`'s swapped argument order;
`xpath-node-count` becomes `integer-one-and-only(map(xpath-node-count, bag))`. By bag size: an
empty bag makes a comparison false and a count Indeterminate; a singleton gives the function's
own result; several values make a comparison true if any holds, and a count Indeterminate. In a
mixed call the literal is a single value, which `any-of-any` treats as a one-value bag, so the
existential ranges over the bag argument only. A test evaluates the converter's actual output
over bags of each size. Any other XACML 2.0/3.0 Condition is converted as the source wrote it.

The XACML 4.0 reader never bridges. XACML 4.0 is the hub, read faithfully; a bag passed to a
single-value function there is the document's own error, which the validators report. A sweep
test checks that no reader's output for any fixture passes a bag to a single-value function.

**Why:** Passing a bag straight into `string-equal` is a type error no PDP can evaluate, yet it is
structurally well-formed. The bridge is mandatory, so it is the reader's job. Infix operators are
lifted because their bag behaviour is existential; a written-out function names a signature that
takes single values, so it is reduced. Converting the XPath call as written left those XACML 3.0
policies with output that fails validation; lifting with `any-of-any` is what the profile itself
shows, but it gives meaning to a source type error, so it needs the submitter's consent. One module keeps every reader's bridging identical.
