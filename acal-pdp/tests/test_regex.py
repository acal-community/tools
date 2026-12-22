"""Annex C.3.13 regular-expression-based functions: fn:matches of XPath and XQuery Functions and
Operators 3.1 (Section 5.6.3) with no flags, in the regular expression syntax of 5.6.1. The value
comes first and the expression second (swapped from XACML)."""
from __future__ import annotations

import pytest

from acal_pdp.errors import Indeterminate
from helpers import PROCESSING, apply, ev, val


def matches(text: str, pattern: str) -> bool:
    return ev(apply("string-regexp-match", val(text), val(pattern))).v


# The examples of XF 3.1 5.6.3 that use no flags.
@pytest.mark.parametrize("pattern,expected", [("bra", True), ("^a.*a$", True), ("^bra", False)])
def test_the_xf_examples(pattern, expected):
    assert matches("abracadabra", pattern) is expected


@pytest.mark.parametrize("text,pattern,expected", [
    # A substring may match: fn:matches is not anchored, unlike an XML Schema pattern.
    ("xyz123", "[0-9]+", True),
    # With no flags, $ is the end of the whole string, not before a final newline (5.6.1.1).
    ("abc\n", "abc$", False),
    ("abc", "abc$", True),
    # With no flags, . matches neither #x0A nor #x0D (5.6.2).
    ("a\nc", "a.c", False),
    ("a\rc", "a.c", False),
    ("a\tc", "a.c", True),
    # Matching is case-sensitive and by code points.
    ("ABC", "abc", False),
    # \s is the four XML white space characters only.
    ("\u00a0", "\\s", False),
    (" \t\r\n", "^\\s+$", True),
    # \w excludes punctuation, separators and other characters (\p{P}, \p{Z}, \p{C}).
    ("_", "^\\w$", False),
    ("\u00e9", "^\\w$", True),
    ("-", "^\\W$", True),
    # \d is \p{Nd}, in any script.
    ("\u0661", "^\\d$", True),
    # \i and \c, the XML name characters.
    ("x-1.y", "^\\i\\c*$", True),
    ("1x", "^\\i", False),
    # Categories and their complements.
    ("Ab", "^\\p{Lu}\\p{Ll}$", True),
    ("ab", "^\\P{Lu}+$", True),
    # Character class subtraction.
    ("bcd", "^[a-z-[aeiou]]+$", True),
    ("bad", "^[a-z-[aeiou]]+$", False),
    # A hyphen first or last in a class stands for itself.
    ("a-", "^[-a]+$", True),
    ("a-", "^[a-]+$", True),
    # Groups, non-capturing groups, back-references, alternation, reluctant quantifiers.
    ("abab", "^(?:ab){2}$", True),
    ("aa", "^(a)\\1$", True),
    ("ab", "^(a)\\1$", False),
    ("b", "^a|b$", True),
    ("aaa", "^a{2,3}?$", True),
    # Escapes: the metacharacters and XF's \$.
    ("a.b", "^a\\.b$", True),
    ("axb", "^a\\.b$", False),
    ("$5", "^\\$5$", True),
])
def test_semantics(text, pattern, expected):
    assert matches(text, pattern) is expected


@pytest.mark.parametrize("pattern", [
    "(", "a{2,1}", "\\b", "(?=a)", "a**", "[]", "[z-a]", "\\1(a)", "{", "a]", "\\p{Xx}",
    "[a-b-c]", "a{", "\\", "[a",
])
def test_an_invalid_expression_is_processing_error(pattern):
    # Reading R24: XF err:FORX0002 is an operational error of the function.
    with pytest.raises(Indeterminate) as exc:
        matches("x", pattern)
    assert exc.value.status.code == PROCESSING


@pytest.mark.parametrize("data_type,value,pattern", [
    ("anyURI", "http://example.com/x", "^http://"),
    ("ipAddress", "10.0.0.1:80", "^10\\."),
    ("dnsName", "WWW.Example.com", "^WWW\\."),  # the original case is kept (C.2.4)
    ("rfc822Name", "Anne@Example.com", "@Example\\.com$"),
    ("x500Name", "cn=John Smith,o=Medico Corp", "^cn=John"),  # the string as written
])
def test_other_types_match_their_string_form(data_type, value, pattern):
    assert ev(apply(f"{data_type}-regexp-match", val(value, data_type), val(pattern))).v is True


def test_the_value_comes_first():
    assert matches("abc", "b") is True
    assert matches("b", "abc") is False
