"""Distinguished names written the way XACML 1.0 to 3.0 documents write them, in ACAL's form.

ACAL Annex C.2.1 makes the lexical space of x500Name the RFC 4514 string form. XACML 1.x to 3.0
named RFC 2253, and documents written for them commonly carry the forms RFC 1779 and RFC 2253
let an implementation accept: spaces before or after a "," "+" or "=" separator and at either
end ("cn=Julius Hibbert, o=Medico Corp, c=US"), and ";" between RDNs. RFC 4514 has none of them.

``legacy_to_rfc4514`` removes exactly those: unescaped spaces next to a separator or at either
end, and an unescaped ";" written as ",". Escaped characters and every other character are kept,
so each attribute's type and value stay as written. x500Name-equal gives the same answer before
and after, since RFC 4518 treats spaces at the ends of a value as insignificant (ACAL C.3.1, by
RFC 5280 Section 7.1); the string the value keeps changes, which the reader reports.
"""
from __future__ import annotations

from acal_rules.names import parse_x500

_HEX = "0123456789abcdefABCDEF"


def legacy_to_rfc4514(text: str) -> str | None:
    """*text* in RFC 4514 form, or None when it is not a distinguished name even then."""
    if parse_x500(text) is not None:
        return text
    out: list[tuple[str, bool]] = []  # (text, escaped)
    in_value = False

    def drop_trailing_spaces() -> None:
        while out and out[-1] == (" ", False):
            out.pop()

    def skip_spaces(j: int) -> int:
        while j < len(text) and text[j] == " ":
            j += 1
        return j

    i = skip_spaces(0)
    while i < len(text):
        c = text[i]
        if c == "\\":
            pair = text[i + 1: i + 3]
            if len(pair) == 2 and all(ch in _HEX for ch in pair):
                out.append((text[i: i + 3], True))
                i += 3
            else:
                out.append((text[i: i + 2], True))
                i += 2
            continue
        if c in ",;+":
            drop_trailing_spaces()
            out.append(("," if c == ";" else c, False))
            in_value = False
            i = skip_spaces(i + 1)
            continue
        if c == "=" and not in_value:
            drop_trailing_spaces()
            out.append(("=", False))
            in_value = True
            i = skip_spaces(i + 1)
            continue
        out.append((c, False))
        i += 1
    drop_trailing_spaces()
    candidate = "".join(part for part, _ in out)
    return candidate if parse_x500(candidate) is not None else None
