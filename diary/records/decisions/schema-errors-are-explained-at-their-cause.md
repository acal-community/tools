---
{
  "date": "2026-12-15",
  "id": "schema-errors-are-explained-at-their-cause",
  "index": "A JSON Schema failure is reported where it happens, with a short reason, by following the alternative the document meant; never as the whole document at $",
  "kind": "decision",
  "level": "detail"
}
---
## schema-errors-are-explained-at-their-cause (December 15, 2026)

`yacal-validator` and `jacal-validator` report schema failures through
`acal_rules.schema_errors.explain`. A failed `anyOf`/`oneOf` is followed into the alternative
that reaches furthest into the document (a wrong alternative fails at the choice itself; the
meant one fails inside), recursively, to the errors that are not choices. Each is reported at its
own JSONPath with a message that quotes at most a short excerpt: "unexpected property 'Bogus'"
at `$.Bundle`, "'Version' is a required property" at `$.Policy`, "repeats 'subject-one'". Where
no alternative is clearly meant, the choice is reported with the forms it allows, named as the
document writes them (`Policy`, `Bundle`, `Apply`, not the schema's `PolicyDocument` or
`ApplyTypeTree`). A test sweeps every structural invalid fixture of both validators and fails
on a message long enough to be quoting the document. The XML validator's XSD layer already
reports per element; an untyped value outside its argument's type now names the function and
argument.

**Why:** every structural failure came out as one `oneOf` error at `$` whose message was the
whole document, up to several hundred characters, with no location. Validation is to be simple
for someone checking a policy: the message has to say what is wrong and where.
