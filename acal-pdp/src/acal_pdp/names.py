"""The four data types Annex C.2 defines by their own syntax: x500Name (C.2.1), rfc822Name (C.2.2),
ipAddress (C.2.3) and dnsName (C.2.4). Each lexical mapping is a parser that returns the value,
or None for text outside the lexical space (the caller makes that a syntax error).

Equality and matching: ``x500Name-equal`` (C.3.1, by RFC 4514 Section 3 and RFC 5280 Section 7.1
with the string preparation of RFC 4518), ``x500Name-match`` and ``rfc822Name-match`` (C.3.15).
"""
from __future__ import annotations

import re
import stringprep
import unicodedata
from dataclasses import dataclass

# --- C.2.2 rfc822Name: the Mailbox of RFC 5321 Section 4.1.2 -----------------------------------

_ATEXT = r"[A-Za-z0-9!#$%&'*+\-/=?^_`{|}~]"  # RFC 5322 3.2.3
_DOT_STRING = rf"{_ATEXT}+(?:\.{_ATEXT}+)*"
_QUOTED_STRING = r'"(?:[\x20\x21\x23-\x5b\x5d-\x7e]|\\[\x20-\x7e])*"'
_LET_DIG = r"[A-Za-z0-9]"
_LDH_STR = r"[A-Za-z0-9-]*[A-Za-z0-9]"
_SUB_DOMAIN = rf"{_LET_DIG}(?:{_LDH_STR})?"
_DOMAIN = rf"{_SUB_DOMAIN}(?:\.{_SUB_DOMAIN})*"
# RFC 5321 4.1.3, address literals
_SNUM = r"[0-9]{1,3}"
_IPV4_LIT = rf"{_SNUM}(?:\.{_SNUM}){{3}}"
_HEX4 = r"[0-9A-Fa-f]{1,4}"
_IPV6_FULL = rf"{_HEX4}(?::{_HEX4}){{7}}"
_IPV6_V4_FULL = rf"{_HEX4}(?::{_HEX4}){{5}}:{_IPV4_LIT}"
_DCONTENT = r"[\x21-\x5a\x5e-\x7e]"
_GENERAL_LIT = rf"{_LDH_STR}:{_DCONTENT}+"
_MAILBOX = re.compile(
    rf"(?P<local>{_DOT_STRING}|{_QUOTED_STRING})@"
    rf"(?P<domain>{_DOMAIN}|\[(?:{_IPV4_LIT}|IPv6:[0-9A-Fa-f:.]+|{_GENERAL_LIT})\])")


def _ipv6_comp(text: str, v4_tail: bool) -> bool:
    """RFC 5321 4.1.3 IPv6-comp and IPv6v4-comp: [hex *5(":" hex)] "::" [hex *5(":" hex)] with
    at most 6 groups besides "::" (4 when followed by an IPv4 literal)."""
    if v4_tail:
        head, _, v4 = text.rpartition(":")
        if not re.fullmatch(_IPV4_LIT, v4) or not head.endswith(":") and "::" not in head:
            return False
        text = head + (":" if head.endswith(":") else "")
        limit = 4
    else:
        limit = 6
    if text.count("::") != 1:
        return False
    left, right = text.split("::")
    groups = [g for g in (left.split(":") if left else []) + (right.split(":") if right else [])]
    return len(groups) <= limit and all(re.fullmatch(_HEX4, g) for g in groups)


def _ipv6_addr_literal(text: str) -> bool:
    return bool(re.fullmatch(_IPV6_FULL, text) or re.fullmatch(_IPV6_V4_FULL, text)
                or _ipv6_comp(text, False) or ("." in text and _ipv6_comp(text, True)))


def parse_rfc822(text: str) -> tuple[str, str] | None:
    """The (local-part, domain-part) pair of an RFC 5321 Mailbox, or None.

    Reading R33: the length limits of RFC 5321 4.5.3.1 are not part of the syntax that C.2.2
    cites (4.1.2), so they do not narrow the lexical space."""
    m = _MAILBOX.fullmatch(text)
    if m is None:
        return None
    domain = m["domain"]
    if domain.startswith("[IPv6:") and not _ipv6_addr_literal(domain[6:-1]):
        return None
    return m["local"], domain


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


# --- C.2.3 ipAddress and C.2.4 dnsName --------------------------------------------------------

_DEC_OCTET = r"(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9][0-9]|[0-9])"
_IPV4 = rf"{_DEC_OCTET}(?:\.{_DEC_OCTET}){{3}}"  # RFC 3986 IPv4address
_H16 = r"[0-9A-Fa-f]{1,4}"
_LS32 = rf"(?:{_H16}:{_H16}|{_IPV4})"
_IPV6 = "(?:" + "|".join([  # RFC 3986 IPv6address, its nine alternatives
    rf"(?:{_H16}:){{6}}{_LS32}",
    rf"::(?:{_H16}:){{5}}{_LS32}",
    rf"(?:{_H16})?::(?:{_H16}:){{4}}{_LS32}",
    rf"(?:(?:{_H16}:){{0,1}}{_H16})?::(?:{_H16}:){{3}}{_LS32}",
    rf"(?:(?:{_H16}:){{0,2}}{_H16})?::(?:{_H16}:){{2}}{_LS32}",
    rf"(?:(?:{_H16}:){{0,3}}{_H16})?::{_H16}:{_LS32}",
    rf"(?:(?:{_H16}:){{0,4}}{_H16})?::{_LS32}",
    rf"(?:(?:{_H16}:){{0,5}}{_H16})?::{_H16}",
    rf"(?:(?:{_H16}:){{0,6}}{_H16})?::",
]) + ")"
_PORT = r"[0-9]{1,5}"
_PORTRANGE = rf"(?:{_PORT}|-{_PORT}|{_PORT}-(?:{_PORT})?)"
_IP_ADDRESS = re.compile(
    rf"(?:(?P<v4>{_IPV4})(?:/{_IPV4})?|\[(?P<v6>{_IPV6})\](?:/\[{_IPV6}\])?)"
    rf"(?::(?P<ports>{_PORTRANGE})?)?")
_LDH_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?")


def _ports_valid(ports: str | None) -> bool:
    return ports is None or all(int(p) <= 65535 for p in ports.split("-") if p)


def parse_ip_address(text: str) -> str | None:
    """C.2.3: address ["/" mask] [":" [portrange]], the address and mask of one family
    (RFC 3986 IPv4address, or an IP-literal holding an IPv6address)."""
    m = _IP_ADDRESS.fullmatch(text)
    if m is None or not _ports_valid(m["ports"]):
        return None
    return text


def parse_dns_name(text: str) -> str | None:
    """C.2.4: hostname [":" portrange]. Labels are LDH labels of at most 63 characters; only
    the left-most may be the wildcard "*", which is not the only label; at most 253 characters,
    not counting one trailing "." for the root."""
    host, colon, ports = text.partition(":")
    if colon and (not re.fullmatch(_PORTRANGE, ports) or not _ports_valid(ports)):
        return None
    if host.endswith("."):
        host = host[:-1]
    if not host or len(host) > 253:
        return None
    labels = host.split(".")
    if labels[0] == "*":
        if len(labels) == 1:
            return None
        labels = labels[1:]
    if not all(len(label) <= 63 and _LDH_LABEL.fullmatch(label) for label in labels):
        return None
    return text


# --- C.2.1 x500Name: RFC 4514 Section 3 -------------------------------------------------------

# RFC 4514 Section 3: the descriptors an implementation MUST recognize, with their OIDs.
_DESCRIPTORS = {
    "cn": "2.5.4.3", "l": "2.5.4.7", "st": "2.5.4.8", "o": "2.5.4.10", "ou": "2.5.4.11",
    "c": "2.5.4.6", "street": "2.5.4.9", "dc": "0.9.2342.19200300.100.1.25",
    "uid": "0.9.2342.19200300.100.1.1",
}
_DESCR = re.compile(r"[A-Za-z][A-Za-z0-9-]*")
_NUMERICOID = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))+")
_HEX = "0123456789abcdefABCDEF"
_ESCAPED = '"+,;<>'
_SPECIAL = _ESCAPED + " #="


class _Invalid(Exception):
    pass


@dataclass(frozen=True)
class Ava:
    """One attributeTypeAndValue: its type (an OID, or a lower-cased descriptor RFC 4514 does
    not list) and its value, either a string or the octets of a hexstring (BER)."""

    type: str
    value: str | bytes


Rdn = tuple[Ava, ...]


def _excluded(c: str, position: str) -> bool:
    """RFC 4514 LUTF1, TUTF1 and SUTF1: the ASCII characters a string may hold unescaped,
    first, last and elsewhere. Every non-ASCII character (UTFMB) is allowed."""
    o = ord(c)
    if o >= 0x80:
        return False
    if o == 0 or c in '"+,;<>\\':
        return True
    if c == " ":
        return position != "middle"
    if c == "#":
        return position == "lead"
    return False


class _Parser:
    def __init__(self, text: str) -> None:
        self.s = text
        self.i = 0

    def peek(self) -> str:
        return self.s[self.i] if self.i < len(self.s) else ""

    def dn(self) -> tuple[Rdn, ...]:
        if self.s == "":
            return ()  # zero RDNs: the empty distinguished name
        rdns = [self.rdn()]
        while self.peek() == ",":
            self.i += 1
            rdns.append(self.rdn())
        if self.i != len(self.s):
            raise _Invalid
        return tuple(rdns)

    def rdn(self) -> Rdn:
        avas = [self.ava()]
        while self.peek() == "+":
            self.i += 1
            avas.append(self.ava())
        return tuple(avas)

    def ava(self) -> Ava:
        m = _NUMERICOID.match(self.s, self.i) or _DESCR.match(self.s, self.i)
        if m is None:
            raise _Invalid
        self.i = m.end()
        name = m.group()
        if _NUMERICOID.fullmatch(name):
            type_ = name
        else:
            type_ = _DESCRIPTORS.get(name.lower(), name.lower())  # descriptors ignore case
        if self.peek() != "=":
            raise _Invalid
        self.i += 1
        if self.peek() == "#":
            return Ava(type_, self.hexstring())
        return Ava(type_, self.string())

    def hexstring(self) -> bytes:
        self.i += 1
        start = self.i
        while self.peek() and self.peek() in _HEX:
            self.i += 1
        digits = self.s[start:self.i]
        if not digits or len(digits) % 2:
            raise _Invalid
        return bytes.fromhex(digits)

    def string(self) -> str:
        """string = [ (leadchar / pair) [ *(stringchar / pair) (trailchar / pair) ] ]; a pair's
        hexpairs are octets, and the octets of the whole value must be UTF-8."""
        out = bytearray()
        units: list[tuple[str, bool]] = []  # (character or "" for an escaped octet, escaped)
        while self.i < len(self.s) and self.s[self.i] not in ",+":
            c = self.s[self.i]
            if c == "\\":
                nxt = self.s[self.i + 1: self.i + 2]
                if nxt and (nxt == "\\" or nxt in _SPECIAL):
                    out += nxt.encode()
                    units.append((nxt, True))
                    self.i += 2
                elif (len(self.s) >= self.i + 3 and self.s[self.i + 1] in _HEX
                      and self.s[self.i + 2] in _HEX):
                    out.append(int(self.s[self.i + 1: self.i + 3], 16))
                    units.append(("", True))
                    self.i += 3
                else:
                    raise _Invalid
                continue
            units.append((c, False))
            out += c.encode("utf-8", "surrogatepass")
            self.i += 1
        for n, (c, escaped) in enumerate(units):
            if escaped:
                continue
            position = "lead" if n == 0 else ("trail" if n == len(units) - 1 else "middle")
            if len(units) == 1:
                if _excluded(c, "lead") or _excluded(c, "trail"):
                    raise _Invalid
            elif _excluded(c, position):
                raise _Invalid
        try:
            return out.decode("utf-8")
        except UnicodeDecodeError:
            raise _Invalid from None


def parse_x500(text: str) -> tuple[Rdn, ...] | None:
    """The RDN sequence of an RFC 4514 string, or None (C.2.1: the lexical space is the strings
    conforming to RFC 4514's syntax; the lexical mapping is its Section 3 parsing rules).

    Reading R30: only the RFC 4514 string form is the lexical space. Its "MAY recognize other
    DN string representations" (Section 3) is not taken up: no spaces around separators."""
    try:
        return _Parser(text).dn()
    except _Invalid:
        return None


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
