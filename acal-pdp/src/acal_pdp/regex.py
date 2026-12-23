"""The regular expressions of Annex C.3.13: ``fn:matches`` of XPath and XQuery Functions and
Operators 3.1, Section 5.6.3, with no flags.

The syntax is that of XML Schema Part 2 (Appendix F of XSD 1.0, which XF 5.6.1 cites) with
XF's extensions: ``^`` and ``$`` anchors (5.6.1.1), reluctant quantifiers (5.6.1.2), capturing
and non-capturing groups (5.6.1.3) and back-references (5.6.1.4). It is translated here into a
Python ``re`` pattern in which every character class is written out as explicit code point
ranges, so nothing depends on what Python's own ``\\s``, ``\\w``, ``.`` or ``$`` mean:

- With no flags (XF 5.6.2), ``.`` matches any character but #x0A and #x0D, ``^`` and ``$``
  match only at the start and end of the whole string, and matching is case-sensitive.
- fn:matches is true when the input or some substring of it matches (it is not anchored).
- ``\\s`` is [#x20#x9#xD#xA]; ``\\d`` is \\p{Nd}; ``\\w`` is every character but \\p{P}, \\p{Z}
  and \\p{C}; ``\\i`` and ``\\c`` are the name characters of XML (reading R27).
- Character class subtraction ``[a-z-[aeiou]]`` is supported.
- A block escape ``\\p{IsX}`` names a block of the same Unicode version as the categories (17.0,
  reading R26) by its name with white space removed, hyphens and case kept (XSD 1.1 Part 2;
  reading R41). The surrogate blocks are not nameable.

A pattern outside this syntax is invalid (XF err:FORX0002), which ``RegexInvalid`` carries; so
is a block name that is not defined (XF 5.6.1.5).
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from ._unicode_blocks import BLOCKS

MAX = 0x10FFFF
Ranges = tuple[tuple[int, int], ...]


class RegexInvalid(Exception):
    pass


# --- Code point sets --------------------------------------------------------------------------

def _norm(ranges) -> Ranges:
    out: list[list[int]] = []
    for lo, hi in sorted(ranges):
        if out and lo <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return tuple((lo, hi) for lo, hi in out)


def _complement(r: Ranges) -> Ranges:
    out, start = [], 0
    for lo, hi in r:
        if lo > start:
            out.append((start, lo - 1))
        start = hi + 1
    if start <= MAX:
        out.append((start, MAX))
    return tuple(out)


def _minus(a: Ranges, b: Ranges) -> Ranges:
    return _intersect(a, _complement(b))


def _intersect(a: Ranges, b: Ranges) -> Ranges:
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if lo <= hi:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return tuple(out)


@lru_cache(maxsize=None)
def _categories() -> dict[str, Ranges]:
    """Every general category's code point ranges, from the Unicode database Python carries.
    Reading R26: the character properties are those of that Unicode version (XF 3.1 leaves the
    version to the implementation)."""
    acc: dict[str, list[tuple[int, int]]] = {}
    current, start = None, 0
    for cp in range(MAX + 1):
        cat = unicodedata.category(chr(cp))
        if cat != current:
            if current is not None:
                acc.setdefault(current, []).append((start, cp - 1))
            current, start = cat, cp
    acc.setdefault(current, []).append((start, MAX))
    out = {k: _norm(v) for k, v in acc.items()}
    for major in "LMNPSZC":
        out[major] = _norm(r for k, v in out.items() if len(k) == 2 and k[0] == major for r in v)
    return out


# XSD Appendix F: the categories a \p{...} may name. "Cs" (surrogates) is not among them.
_CATEGORY_NAMES = frozenset(
    "L Lu Ll Lt Lm Lo M Mn Mc Me N Nd Nl No P Pc Pd Ps Pe Pi Pf Po Z Zs Zl Zp "
    "S Sm Sc Sk So C Cc Cf Co Cn".split())


def _category(name: str) -> Ranges:
    cats = _categories()
    if name == "C":
        # XSD's C is Cc, Cf, Co and Cn (the surrogate code points are not characters).
        return _norm(r for k in ("Cc", "Cf", "Co", "Cn") for r in cats.get(k, ()))
    return cats.get(name, ())


def _block(name: str) -> Ranges | None:
    """The code points of the block a block escape names, matched exactly (reading R41), or
    None if no block has that name."""
    r = BLOCKS.get(name)
    return None if r is None else _norm(r)


# XML 1.0 (Fifth Edition) NameStartChar and NameChar (reading R27).
_NAME_START = _norm([
    (ord(":"), ord(":")), (ord("A"), ord("Z")), (ord("_"), ord("_")), (ord("a"), ord("z")),
    (0xC0, 0xD6), (0xD8, 0xF6), (0xF8, 0x2FF), (0x370, 0x37D), (0x37F, 0x1FFF),
    (0x200C, 0x200D), (0x2070, 0x218F), (0x2C00, 0x2FEF), (0x3001, 0xD7FF), (0xF900, 0xFDCF),
    (0xFDF0, 0xFFFD), (0x10000, 0xEFFFF)])
_NAME_CHAR = _norm(list(_NAME_START) + [
    (ord("-"), ord("-")), (ord("."), ord(".")), (ord("0"), ord("9")), (0xB7, 0xB7),
    (0x300, 0x36F), (0x203F, 0x2040)])
_SPACE = _norm([(0x20, 0x20), (0x9, 0xA), (0xD, 0xD)])
_DOT = _complement(_norm([(0xA, 0xA), (0xD, 0xD)]))


def _multi(letter: str) -> Ranges:
    lower = letter.lower()
    if lower == "s":
        r = _SPACE
    elif lower == "i":
        r = _NAME_START
    elif lower == "c":
        r = _NAME_CHAR
    elif lower == "d":
        r = _category("Nd")
    else:  # w
        r = _complement(_norm(list(_category("P")) + list(_category("Z")) + list(_category("C"))))
    return _complement(r) if letter.isupper() else r


def _class_text(r: Ranges) -> str:
    if not r:
        return "[^\\U00000000-\\U0010ffff]"  # matches nothing
    parts = []
    for lo, hi in r:
        parts.append(f"\\U{lo:08x}" if lo == hi else f"\\U{lo:08x}-\\U{hi:08x}")
    return "[" + "".join(parts) + "]"


# --- The parser ---------------------------------------------------------------------------------

_SINGLE_ESCAPES = {"n": 0xA, "r": 0xD, "t": 0x9}
_SINGLE_ESCAPED = set("\\|.?*+(){}-[]^$")  # SingleCharEsc, with XF 5.6.1.1's "\$"
_META = set(".\\?*+{}()|[]^$")


class _Translator:
    def __init__(self, pattern: str) -> None:
        self.p = pattern
        self.i = 0
        self.groups_opened = 0
        self.groups_closed: set[int] = set()

    def error(self, what: str) -> RegexInvalid:
        return RegexInvalid(f"{what} at position {self.i} of {self.p!r}")

    def peek(self, k: int = 0) -> str:
        j = self.i + k
        return self.p[j] if j < len(self.p) else ""

    def translate(self) -> str:
        out = self.reg_exp()
        if self.i != len(self.p):
            raise self.error("unexpected character")
        return out

    def reg_exp(self) -> str:
        branches = [self.branch()]
        while self.peek() == "|":
            self.i += 1
            branches.append(self.branch())
        return "|".join(branches)

    def branch(self) -> str:
        out = []
        while self.peek() and self.peek() not in "|)":
            out.append(self.piece())
        return "".join(out)

    def piece(self) -> str:
        atom = self.atom()
        quant = self.quantifier()
        if quant and atom in ("^", "$"):
            raise self.error("a quantifier after an anchor")
        return atom + quant

    def quantifier(self) -> str:
        c = self.peek()
        if c in ("?", "*", "+"):
            self.i += 1
            q = c
        elif c == "{":
            m = re.compile(r"\{([0-9]+)(?:(,)([0-9]*))?\}").match(self.p, self.i)
            if m is None:
                raise self.error("a malformed quantity")
            low, high = int(m[1]), m[3]
            if high and int(high) < low:
                raise self.error("a quantity whose maximum is below its minimum")
            self.i = m.end()
            q = m.group()
        else:
            return ""
        if self.peek() == "?":  # XF 5.6.1.2 reluctant quantifier
            self.i += 1
            q += "?"
        return q

    def atom(self) -> str:
        c = self.peek()
        if c == "(":
            self.i += 1
            if self.p.startswith("?:", self.i):
                self.i += 2
                inner = self.reg_exp()
                self._close()
                return f"(?:{inner})"
            self.groups_opened += 1
            number = self.groups_opened
            inner = self.reg_exp()
            self._close()
            self.groups_closed.add(number)
            return f"({inner})"
        if c == "[":
            return _class_text(self.char_class_expr())
        if c == ".":
            self.i += 1
            return _class_text(_DOT)
        if c == "^":
            self.i += 1
            return "^"
        if c == "$":
            self.i += 1
            return r"\Z"  # the end of the whole string, never before a final newline
        if c == "\\":
            return self.escape_atom()
        if c in _META:
            raise self.error(f"an unescaped {c!r}")
        self.i += 1
        return re.escape(c)

    def _close(self) -> None:
        if self.peek() != ")":
            raise self.error("an unclosed group")
        self.i += 1

    def escape_atom(self) -> str:
        nxt = self.peek(1)
        if nxt.isdigit() and nxt != "0":
            # XF 5.6.1.4: "\" and digits; further digits belong to the number only while the
            # group exists. The group must have closed before the reference.
            j = self.i + 2
            number = int(nxt)
            while j < len(self.p) and self.p[j].isdigit() and int(self.p[self.i + 1: j + 1]) <= self.groups_opened:
                number = int(self.p[self.i + 1: j + 1])
                j += 1
            if number not in self.groups_closed:
                raise self.error(f"a back-reference to group {number}, which is not closed before it")
            self.i = j
            return f"(?:\\{number})"
        return _class_text(self.char_class_escape())

    def char_class_escape(self) -> Ranges:
        """A single-character, multi-character or category escape, as a set of code points."""
        if self.peek() != "\\":
            raise self.error("an escape expected")
        c = self.peek(1)
        if not c:
            raise self.error("a trailing backslash")
        if c in _SINGLE_ESCAPES:
            self.i += 2
            cp = _SINGLE_ESCAPES[c]
            return ((cp, cp),)
        if c in _SINGLE_ESCAPED:
            self.i += 2
            return ((ord(c), ord(c)),)
        if c in "sSiIcCdDwW":
            self.i += 2
            return _multi(c)
        if c in "pP":
            m = re.compile(r"\{([A-Za-z0-9-]*)\}").match(self.p, self.i + 2)
            if m is None:
                raise self.error("a malformed category escape")
            name = m[1]
            self.i = m.end()
            if name.startswith("Is"):
                r = _block(name[2:])
                if r is None:
                    # XF 5.6.1.5: a block name the processor's Unicode does not define.
                    raise self.error(f"an unknown Unicode block {name[2:]!r}")
                return _complement(r) if c == "P" else r
            if name not in _CATEGORY_NAMES:
                raise self.error(f"an unknown character category {name!r}")
            r = _category(name)
            return _complement(r) if c == "P" else r
        raise self.error(f"an unknown escape \\{c}")

    # charClassExpr ::= '[' charGroup ']'; charGroup ::= (posCharGroup | negCharGroup)
    # ('-' charClassExpr)?
    def char_class_expr(self) -> Ranges:
        self.i += 1  # '['
        negative = False
        if self.peek() == "^":
            negative = True
            self.i += 1
        items: list[tuple[int, int]] = []
        first = True
        while True:
            c = self.peek()
            if not c:
                raise self.error("an unclosed character class")
            if c == "]":
                if first:
                    raise self.error("an empty character class")
                self.i += 1
                break
            if c == "-" and self.peek(1) == "[":
                if first:
                    raise self.error("a subtraction with nothing to subtract from")
                self.i += 1
                subtracted = self.char_class_expr()
                if self.peek() != "]":
                    raise self.error("a subtraction that is not last in its class")
                self.i += 1
                group = _norm(items)
                group = _complement(group) if negative else group
                return _minus(group, subtracted)
            if c == "[":
                raise self.error("an unescaped '[' in a character class")
            if c == "\\" and self.peek(1) in "sSiIcCdDwWpP":
                items.extend(self.char_class_escape())
                first = False
                continue
            escaped = c == "\\"
            lo = self.single_char()
            if self.peek() == "-" and self.peek(1) not in ("]", "[", ""):
                self.i += 1
                hi = self.single_char()
                if hi < lo:
                    raise self.error("a range whose end is before its start")
                items.append((lo, hi))
            else:
                # XSD: an unescaped "-" stands for itself only first or last in its group.
                if lo == ord("-") and not escaped and not first and self.peek() != "]" \
                        and not (self.peek() == "-" and self.peek(1) == "["):
                    raise self.error("an unescaped '-' inside a character class")
                items.append((lo, lo))
            first = False
        group = _norm(items)
        return _complement(group) if negative else group

    def single_char(self) -> int:
        c = self.peek()
        if c == "\\":
            r = self.char_class_escape()
            if len(r) != 1 or r[0][0] != r[0][1]:
                raise self.error("a multi-character escape as the end of a range")
            return r[0][0]
        if c in ("[", "]"):
            raise self.error(f"an unescaped {c!r}")
        self.i += 1
        return ord(c)


@lru_cache(maxsize=256)
def compile_pattern(pattern: str) -> re.Pattern:
    """The compiled translation of an XF 3.1 regular expression, or ``RegexInvalid``."""
    translated = _Translator(pattern).translate()
    try:
        return re.compile(translated)
    except (re.error, OverflowError, RecursionError) as exc:
        raise RegexInvalid(str(exc)) from None


def matches(text: str, pattern: str) -> bool:
    """fn:matches($input, $pattern) with no flags: true if the input, or some substring of it,
    matches the pattern."""
    return compile_pattern(pattern).search(text) is not None


__all__ = ["RegexInvalid", "matches"]
