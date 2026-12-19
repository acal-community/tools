---
{
  "date": "2026-12-19",
  "id": "a-value-that-changes-data-type-splits-its-attribute",
  "index": "When conversion gives one value of an attribute a new data type, converted requests hold that attribute under two types; check every read of it, at evaluation, on a request for that value and on one for any other",
  "kind": "lesson",
  "level": "detail"
}
---
## a-value-that-changes-data-type-splits-its-attribute (December 19, 2026)

**Rule**: When a conversion changes the data type of one value of an attribute, a converted
request holds that attribute under the new type when it carries that value, and under the old
type otherwise. A designator selects by data type, so check every comparison of the value, and
every other read of the attribute in the same policy, by evaluating it on a request for that value
and on a request for something else, against the source's result on each.

**Why**: ACAL's RBAC Profile replaces the anyURI HasPrivilegesOfRole action value with a string
one. Rewriting `anyURI-equal(value, anyURI-one-and-only(action-id))` literally to its string form
produced valid output that passed every shape test, yet was Indeterminate on every request for an
ordinary action, where the source was false, because the string action-id was empty there. A
designator with MustBePresent failed the same way, and an ordinary rule's anyURI read of
action-id saw nothing on a HasPrivilegesOfRole query. Only evaluating both kinds of request
showed it; `string-is-in` without MustBePresent is the form that holds on both.
