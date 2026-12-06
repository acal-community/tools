---
{
  "date": "2026-07",
  "id": "bag-to-single-value-bridging-is-the-readers-job",
  "kind": "decision",
  "level": "principle"
}
---
## bag-to-single-value-bridging-is-the-readers-job (July 2026)

An attribute designator yields a *bag*; the comparison, arithmetic and logical functions take
*single* values. A reader that emits a comparison over a designator must bridge the two explicitly.
Three encodings, chosen by operand shape:

| Case | Encoding |
|---|---|
| Neither operand a bag | apply the function directly |
| Equality, exactly one bag | `<type>-is-in(single, bag)` |
| Two bags, or an ordering against a bag | `any-of-any(function, left, right)` |
| Bag passed to an explicitly *named* single-value function | `<type>-one-and-only(bag)` |

**Why:** Passing a bag straight into `string-equal` is a type error no PDP can evaluate, but it is
structurally well-formed — the schema admits it and every catalog rule passes it, so nothing in the
toolchain noticed until output was read against an independent implementation. The bridge is
mandatory, so it is the reader's job rather than something to leave to the document author.

The last row differs from the others deliberately. An infix `==` is source-language sugar whose bag
behaviour is defined existentially, so it is *lifted*. A written-out function call names a signature
that takes single values, so the faithful reading is that the author means the single value, and it
is *reduced*. Reduction also works for functions that do not return a boolean, which `any-of-any`
cannot lift at all — it requires a Boolean function.

`<type>-is-in` is preferred over `any-of-any` for the one-bag equality case because it takes two
arguments instead of three, needs no nested `Function` wrapper, and was already the idiom emitted
for attributes declared as bags — this extends a tested path rather than adding a second one.

Note that the hub's flattening makes the bridge more visible than it was in XACML, where `<Match>`
carried the bag rule inside its own semantics. With `Target` reduced to a plain boolean expression,
what an element once handled implicitly must now be written out.

(→ `schema-valid-is-not-type-correct` in [`lessons_learned.md`](lessons_learned.md))