"""Equality and matching of the data types Annex C.2.1 and C.2.2 define: ``x500Name-equal``
(C.3.1, by RFC 4514 Section 3 and RFC 5280 Section 7.1 with the string preparation of RFC 4518),
``rfc822Name-equal``, and the special match functions ``x500Name-match`` and
``rfc822Name-match`` (C.3.15).

The lexical mappings of all four name types are in ``acal_rules.names``, shared with the
validators.
"""
from __future__ import annotations

import stringprep
import unicodedata

from acal_rules.names import Ava, Rdn, parse_rfc822

def rfc822_equal(a: tuple[str, str], b: tuple[str, str]) -> bool:
    """C.3.1: the domain-part normalized to lower case, then string-equal."""
    return a[0] == b[0] and a[1].lower() == b[1].lower()


def rfc822_match(name: tuple[str, str], pattern: str) -> bool:
    """C.3.15 rfc822Name-match: a complete address, a domain, or a domain with a leading ".".

    Reading R34: a pattern with a leading "." matches an address whose domain-part is that
    domain or any subdomain of it. The text's examples say both: ".east.sun.com" matches
    "Anderson@east.sun.com" and "anne.anderson@ISRG.EAST.SUN.COM".
    Reading R35: a pattern holding "@" that is not a Mailbox matches no address."""
    domain = name[1].lower()
    if "@" in pattern:
        other = parse_rfc822(pattern)
        return other is not None and rfc822_equal(name, other)
    p = pattern.lower()
    if p.startswith("."):
        return domain == p[1:] or domain.endswith(p)
    return domain == p


# --- RFC 5280 Section 7.1 and RFC 4518: comparing names -----------------------------------------

_UNDEFINED = object()  # RFC 4518 Section 2: "Failure in any step causes the assertion to
                       # evaluate to Undefined."

_MAP_TO_NOTHING = (
    [0x00AD, 0x1806, 0x034F, 0xFFFC, 0x200B, 0x06DD, 0x070F, 0x180E, 0xFEFF, 0xE0001]
    + list(range(0x180B, 0x180E)) + list(range(0xFE00, 0xFE10))
    + list(range(0x0000, 0x0009)) + list(range(0x000E, 0x0020)) + list(range(0x007F, 0x0085))
    + list(range(0x0086, 0x00A0)) + list(range(0x200C, 0x2010)) + list(range(0x202A, 0x202F))
    + list(range(0x2060, 0x2064)) + list(range(0x206A, 0x2070)) + list(range(0xFFF9, 0xFFFC))
    + list(range(0x1D173, 0x1D17B)) + list(range(0xE0020, 0xE0080)))
_MAP_TO_NOTHING_SET = frozenset(_MAP_TO_NOTHING)
_MAP_TO_SPACE = frozenset([0x0009, 0x000A, 0x000B, 0x000C, 0x000D, 0x0085])
_UCD32 = unicodedata.ucd_3_2_0


def prepare(value: str) -> object:
    """RFC 4518's six steps for caseIgnoreMatch, as RFC 5280 7.1 requires (with case folding by
    RFC 3454 B.2 and insignificant space handling by RFC 4518 2.6.1), or ``_UNDEFINED``."""
    mapped = []
    for c in value:  # 2.2 Map
        o = ord(c)
        if o in _MAP_TO_NOTHING_SET:
            continue
        if o in _MAP_TO_SPACE or _UCD32.category(c) in ("Zs", "Zl", "Zp"):
            mapped.append(" ")
            continue
        mapped.append(stringprep.map_table_b2(c))
    text = _UCD32.normalize("NFKC", "".join(mapped))  # 2.3 Normalize
    for c in text:  # 2.4 Prohibit
        if (stringprep.in_table_a1(c) or stringprep.in_table_c3(c) or stringprep.in_table_c4(c)
                or stringprep.in_table_c5(c) or stringprep.in_table_c8(c) or c == "\ufffd"):
            return _UNDEFINED
    # 2.5 Check bidi: "Bidirectional characters are ignored."
    # 2.6.1 Insignificant Space Handling, for an attribute value.
    words = [w for w in text.split(" ") if w]
    if not words:
        return "  "
    return " " + "  ".join(words) + " "


_DER_STRINGS = {0x0C: "utf-8", 0x13: "ascii", 0x16: "ascii", 0x1E: "utf-16-be",
                0x1C: "utf-32-be"}


def _der_string(octets: bytes) -> str | None:
    """The character string a hexstring's BER encodes, for the string types RFC 5280 7.1 names
    (UTF8String, PrintableString, IA5String, BMPString, UniversalString), definite length."""
    if len(octets) < 2 or octets[0] not in _DER_STRINGS:
        return None
    length, body = octets[1], octets[2:]
    if length & 0x80:
        n = length & 0x7F
        if n == 0 or n > 4 or len(body) < n:
            return None
        length, body = int.from_bytes(body[:n], "big"), body[n:]
    if length != len(body):
        return None
    try:
        return body.decode(_DER_STRINGS[octets[0]])
    except UnicodeDecodeError:
        return None


def _comparable(ava: Ava) -> object:
    """Reading R31: a string value, and a hexstring holding one of RFC 5280 7.1's string types,
    are compared as prepared strings; any other hexstring by its octets, so it equals only the
    same octets."""
    value = ava.value
    if isinstance(value, bytes):
        decoded = _der_string(value)
        if decoded is None:
            return ("octets", value)
        value = decoded
    prepared = prepare(value)
    return _UNDEFINED if prepared is _UNDEFINED else ("string", prepared)


def _ava_match(a: Ava, b: Ava) -> bool:
    """RFC 5280 7.1: "Two naming attributes match if the attribute types are the same and the
    values of the attributes are an exact match after processing with the string preparation
    algorithm." Reading R32: an Undefined preparation is no match."""
    if a.type != b.type:
        return False
    x, y = _comparable(a), _comparable(b)
    return x is not _UNDEFINED and y is not _UNDEFINED and x == y


def _rdn_match(a: Rdn, b: Rdn) -> bool:
    """RFC 5280 7.1: the same number of naming attributes, each of one matching one of the
    other. Reading R29: C.3.1 step 2's re-ordering by DER octets serves to pair the attributes;
    matching them as a set, as 7.1 states, is the result it aims at, and does not depend on an
    encoding an RFC 4514 string does not determine."""
    if len(a) != len(b):
        return False
    remaining = list(b)
    for ava in a:
        for k, other in enumerate(remaining):
            if _ava_match(ava, other):
                del remaining[k]
                break
        else:
            return False
    return True


def x500_equal(a: tuple[Rdn, ...], b: tuple[Rdn, ...]) -> bool:
    """C.3.1 x500Name-equal: the same number of RDNs, matching in order (RFC 5280 7.1)."""
    return len(a) == len(b) and all(_rdn_match(x, y) for x, y in zip(a, b))


def x500_match(name: tuple[Rdn, ...], suffix: tuple[Rdn, ...]) -> bool:
    """C.3.15 x500Name-match: the second argument matches some terminal sequence of the first's
    RDNs, by x500Name-equal. In an RFC 4514 string the terminal RDNs are written last.

    Reading R36: the empty name (zero RDNs) is the empty terminal sequence of every name."""
    k = len(suffix)
    return k <= len(name) and x500_equal(name[len(name) - k:], suffix)
