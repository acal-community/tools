"""The lexical mappings of the four data types ACAL Core Annex C.2 defines by their own syntax:
x500Name (C.2.1), rfc822Name (C.2.2), ipAddress (C.2.3) and dnsName (C.2.4).

Each parser returns the value, or None for text outside the type's lexical space. The validators
check lexical spaces with them (``lexical``), and acal-pdp reads values with them, so a value is
in the lexical space for one exactly when it is for the other.
"""
from __future__ import annotations

import re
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

    The length limits of RFC 5321 4.5.3.1 are not part of the syntax that C.2.2
    cites (4.1.2), so they do not narrow the lexical space (acal-pdp's reading R33)."""
    m = _MAILBOX.fullmatch(text)
    if m is None:
        return None
    domain = m["domain"]
    if domain.startswith("[IPv6:") and not _ipv6_addr_literal(domain[6:-1]):
        return None
    return m["local"], domain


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

    Only the RFC 4514 string form is the lexical space (acal-pdp's reading R30). Its "MAY recognize other
    DN string representations" (Section 3) is not taken up: no spaces around separators."""
    try:
        return _Parser(text).dn()
    except _Invalid:
        return None


__all__ = ["Ava", "Rdn", "parse_dns_name", "parse_ip_address", "parse_rfc822", "parse_x500"]
