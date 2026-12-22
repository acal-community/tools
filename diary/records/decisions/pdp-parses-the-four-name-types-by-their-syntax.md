---
{
  "date": "2026-12-21",
  "id": "pdp-parses-the-four-name-types-by-their-syntax",
  "index": "acal-pdp reads x500Name by RFC 4514's string form only, rfc822Name as an RFC 5321 Mailbox, ipAddress and dnsName by C.2.3 and C.2.4; a value outside its syntax is a syntax error; x500Name-equal follows RFC 5280 7.1 with RFC 4518 preparation",
  "kind": "decision",
  "level": "detail"
}
---
## pdp-parses-the-four-name-types-by-their-syntax (December 21, 2026)

The four data types ACAL Core Annex C.2.1 to C.2.4 define by their own syntax are parsed by
`acal_pdp/names.py`, one parser for literals, request values and the `*-from-string` functions:

- `x500Name`: RFC 4514 Section 3, its string form only. Its "MAY recognize other DN string
  representations" is not taken up, so no space before a name or around a separator (R30).
- `rfc822Name`: the Mailbox of RFC 5321 Section 4.1.2, with 4.1.3's address literals.
- `ipAddress` and `dnsName`: the syntax C.2.3 and C.2.4 state.

A value outside its type's syntax is a syntax error. `x500Name-equal` compares RDNs in order, each
as a set of naming attributes, each value after the RFC 4518 caseIgnoreMatch preparation RFC 5280
Section 7.1 requires (README readings R29 to R32). With equality, the x500Name bag and set
functions of C.3.10 and C.3.11 are available.

Consequence: the OASIS 1.x/2.0 conformance cases IIC158 and IIC160, and AuthzForce's copies,
carry x500Name values such as `  cn=Anne,OU=Sun Labs, o=Sun, c=US`. The converter passes them on
unchanged, the validators do not check these four types' lexical forms, and the PDP now answers
syntax-error, so the cases are listed as explained in `corpus/test_decisions.py`. Whether the
converter should normalize or refuse such values, and the validators' missing check, are open.

**Why:** C.2.1 to C.2.4 make each syntax the type's lexical space, and the `*-from-string`
functions must answer syntax-error outside it; reading literals by a different, looser rule
would give one value two meanings.
