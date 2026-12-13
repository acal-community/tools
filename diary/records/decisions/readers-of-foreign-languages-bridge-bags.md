---
{
  "date": "2026-12-12",
  "id": "readers-of-foreign-languages-bridge-bags",
  "index": "Readers of foreign languages bridge bags to single-value functions through one shared module; the XACML 4.0 hub reader never does",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "bag-to-single-value-bridging-is-the-readers-job"
  ]
}
---
## readers-of-foreign-languages-bridge-bags (December 12, 2026)

An attribute designator or selector yields a *bag*; the comparison, arithmetic and logical
functions take *single* values. A reader of a foreign language (ALFA, Cedar, XACML 2.0 and
3.0) that emits such a function over a designator bridges the two explicitly, through one
shared module (`acal_core/readers/_bags.py`):

| Case | Encoding |
|---|---|
| Neither operand a bag | the function, directly |
| Equality, exactly one bag | `<type>-is-in(single, bag)` |
| Two bags, or a non-equality Boolean function against a bag | `any-of-any(function, a, b)`, argument order kept |
| A bag passed to a function that is not lifted | `<type>-one-and-only(bag)` |

Lifting is for infix sugar whose bag behaviour is existential: ALFA's and Cedar's `==` and
orderings, Cedar's `like`, and an XACML 2.0/3.0 `<Match>`. A Match applies its function to
the AttributeValue and each value of the bag, so it becomes `<type>-is-in(value, bag)` for a
plain equality and the lifted function otherwise. Reduction is for everything that names a
function taking single values, or returns no Boolean to lift:

- ALFA named calls and Cedar method calls;
- arithmetic operators;
- the logical operators applied to a bare Boolean attribute.

A Cedar `in` whose target is itself an attribute compares bag with bag:
`at-least-one-member-of`.

The XACML 4.0 reader never bridges. XACML 4.0 is the hub, read faithfully. A bag passed to a
single-value function there is the document's own error, which the validators report
(`no-bag-in-single-value-function`). The same holds for a 2.0 or 3.0 Condition the source
wrote without `one-and-only`: the reader converts what the source says. A sweep test checks
that no reader's output for any fixture passes a bag to a single-value function.

**Why:** Passing a bag straight into `string-equal` is a type error no PDP can evaluate, yet it
is structurally well-formed, so nothing noticed until output was read against an independent
implementation. The bridge is mandatory, so it is the reader's job, not the document author's.
Infix operators are lifted because their bag behaviour is existential. A written-out function
names a signature that takes single values, so it is reduced; reduction also serves functions
that return no Boolean, which `any-of-any` cannot lift. `<type>-is-in` is preferred for
one-bag equality because it takes two arguments and no nested `Function`. The hub's flattened
`Target` has no implicit bag rule, so what `<Match>` once handled must be written out. One
module keeps every reader's bridging identical; the Cedar reader and XACML `<Match>` had never
been brought in line with ALFA's (GitHub issue #28).
