---
{
  "date": "2026-12-21",
  "id": "name-type-values-are-parsed-once-in-acal-rules",
  "index": "x500Name (RFC 4514 form only), rfc822Name (RFC 5321 Mailbox), ipAddress and dnsName are parsed by acal_rules.names, which the validators and acal-pdp share; conversion writes an XACML x500Name in RFC 1779/2253 form in RFC 4514 form as a content change, and refuses any other value outside its type's syntax",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "pdp-parses-the-four-name-types-by-their-syntax"
  ]
}
---
## name-type-values-are-parsed-once-in-acal-rules (December 21, 2026)

The four data types ACAL Core Annex C.2.1 to C.2.4 define by their own syntax have one lexical
mapping each, in `acal_rules/names.py`:

- `x500Name`: RFC 4514 Section 3, its string form only. Its "MAY recognize other DN string
  representations" is not taken up, so no space before a name or around a separator.
- `rfc822Name`: the Mailbox of RFC 5321 Section 4.1.2, with 4.1.3's address literals.
- `ipAddress` and `dnsName`: the syntax C.2.3 and C.2.4 state.

Every user of these values applies the same parsers:

- **The validators** check them as lexical spaces (`acal_rules.lexical`), so a value outside its
  type's syntax fails `value-representation-matches-datatype` or `typed-value-form`, in every
  serialization.
- **acal-pdp** reads literals, request values and the `*-from-string` results with them; a value
  outside its syntax is a syntax error. Its matching (`x500Name-equal` by RFC 5280 Section 7.1
  with RFC 4518 preparation, `x500Name-match`, `rfc822Name-match`) stays in acal-pdp; its readings
  are in the acal-pdp README.
- **The XACML 1.0-3.0 reader** writes an x500Name in a form RFC 1779 and RFC 2253 allowed (spaces
  around `,` `+` `=` or at either end, `;` between RDNs) in RFC 4514 form, reported as a content
  change (kind `x500Name value`, old, new) and refused under `--strict`. Escaped characters and
  everything else are kept. Any other value of the four types outside its syntax is refused.

**Why:** C.2.1 to C.2.4 make each syntax the type's lexical space. One parser means a value the
validators accept is a value the PDP can read, and conversion yields conforming output or refuses
(→ conversions-report-content-changes-apart-2). The owner chose to rewrite the legacy x500Name
forms rather than refuse them or widen the lexical space: XACML conformance tests and real
policies write them (`cn=Julius Hibbert, o=Medico Corp, c=US`), `x500Name-equal` gives the same
answer before and after, since RFC 4518 makes spaces at a value's ends insignificant, and only
`string-from-x500Name` and `x500Name-regexp-match` see the new string, which the report states.
