---
{
  "date": "2026-12-07",
  "id": "passing-validation-does-not-prove-a-function-exists",
  "index": "The validators do not check that a FunctionId names a defined function; check new fixture function ids against the spec's function tables.",
  "kind": "lesson",
  "level": "detail"
}
---
## passing-validation-does-not-prove-a-function-exists (December 7, 2026)

**Rule:** When a fixture or a reader emits a function identifier, check it against the
specification's function tables. A document that passes both validators may still call a
function that does not exist.

**Why:** A reader fixture for `xpath-node-match` wrapped its arguments in
`xpathExpression-one-and-only`, which neither ACAL nor XACML 3.0 defines. The converted output
passed both validators with every constraint evaluated, because neither the schemas nor the
catalog check that a `FunctionId` names a defined function. A spec lookup caught it.
