---
{
  "date": "2026-12-19",
  "id": "rbac-has-privileges-of-role-converts-in-known-forms",
  "index": "The RBAC hasPrivilegesOfRole action value (anyURI) becomes ACAL's has-privileges-of-role (string) in requests, and in policies where anyURI-is-in or anyURI-equal compares it with action-id, which becomes string-is-in; other anyURI reads of action-id in that policy are results-tier; any other use is refused",
  "kind": "decision",
  "level": "detail"
}
---
## rbac-has-privileges-of-role-converts-in-known-forms (December 19, 2026)

ACAL's RBAC Profile replaces the action value `urn:oasis:names:tc:xacml:2.0:actions:hasPrivilegesOfRole`,
of data type `anyURI`, with `urn:oasis:names:tc:acal:1.0:action:has-privileges-of-role`, of data
type `string`. It records the old one as a deprecated value, not an equivalent identifier, so it
is not in the generated identifier map, and converting it changes the data type of what compares
it.

- **Requests.** An `action-id` attribute value in the action category becomes the ACAL value,
  of data type `string`. The request's other actions stay `anyURI`.
- **Policies.** Where `anyURI-is-in` (which a `<Match>` becomes) or `anyURI-equal` through
  `anyURI-one-and-only` compares the value with the `action-id` designator of the action
  category, the comparison becomes `string-is-in` of the ACAL value in the designator, now of
  data type `string`, without `MustBePresent`. A converted request for another action has no
  string `action-id`, so `string-one-and-only` or `MustBePresent` would be Indeterminate on it
  where the source was false.
  - `anyURI-is-in` without `MustBePresent` converts exactly: a content change.
  - With `MustBePresent`, or through `anyURI-one-and-only`, the result differs only where the
    source's was Indeterminate (no `action-id`, or for `one-and-only` several): errors tier.
- **Other reads of `action-id` in the same policy.** A converted HasPrivilegesOfRole query holds
  no `anyURI` `action-id`, so any other `anyURI` read of it, except as the bag of an
  `anyURI-is-in` without `MustBePresent`, sees no value where the source saw one: results tier,
  refused unless `--accept-semantic-changes`, naming where.
- **Anything else is refused,** naming where: the value of another attribute, another data type,
  or another function around it. Nothing is rewritten by pattern.

Each rewrite is reported, and refused under `--strict`.

**Why:** ACAL changes the value's data type as well as its spelling, so a converted request
splits `action-id` into a string value for the query and `anyURI` values for every other action.
A comparison stays faithful only if it tolerates that split: `string-is-in` without
`MustBePresent` does, and is what each known form becomes. A PEP that sends ACAL's value, as the
profile requires, matches the converted policy. Only forms whose rewrite is known are converted;
refusing the rest keeps the converter from guessing at a comparison it does not understand.
