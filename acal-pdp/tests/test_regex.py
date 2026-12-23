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


# --- Block escapes (XSD 1.0 Appendix F.1.1, XSD 1.1 Part 2, XF 3.1 5.6.1.5) ---------------------

@pytest.mark.parametrize("text,pattern,expected", [
    # \p{IsX} is the block named X (white space removed); \P{IsX} its complement.
    ("abc", "^\\p{IsBasicLatin}+$", True),
    ("ab\u00e9", "^\\p{IsBasicLatin}+$", False),
    ("\u00e9", "^\\P{IsBasicLatin}$", True),
    ("a", "^\\P{IsBasicLatin}$", False),
    # The block's edges: U+007F is the last of Basic Latin, U+0080 the first of Latin-1 Supplement.
    ("\u007f", "^\\p{IsBasicLatin}$", True),
    ("\u0080", "^\\p{IsBasicLatin}$", False),
    # Hyphens are kept in the name.
    ("\u00e9", "^\\p{IsLatin-1Supplement}$", True),
    ("\u0101", "^\\p{IsLatinExtended-A}$", True),
    # A block holds its unassigned code points too: U+0378 is unassigned, in Greek and Coptic.
    ("\u0378", "^\\p{IsGreekandCoptic}$", True),
    # Inside a character class, and in a subtraction.
    ("a\u03b1", "^[\\p{IsBasicLatin}\\p{IsGreekandCoptic}]+$", True),
    ("a\u0400", "^[\\p{IsBasicLatin}\\p{IsGreekandCoptic}]+$", False),
    ("bcd", "^[\\p{IsBasicLatin}-[aeiou]]+$", True),
    ("bad", "^[\\p{IsBasicLatin}-[aeiou]]+$", False),
    ("\u00e9", "^[^\\p{IsBasicLatin}]$", True),
    ("x", "^[\\P{IsBasicLatin}]$", False),
    # Beyond the BMP.
    ("\U0001d11e", "^\\p{IsMusicalSymbols}$", True),
    # One of Unicode 17.0's new blocks (reading R26: one Unicode version, 17.0).
    ("\U0001e6c0", "^\\p{IsTaiYo}$", True),
    # A block whose range Unicode changed: Egyptian Hieroglyph Format Controls is 13430..1345F
    # since Unicode 15.0 (13430..1343F before).
    ("\U00013450", "^\\p{IsEgyptianHieroglyphFormatControls}$", True),
    ("\U00013460", "^\\p{IsEgyptianHieroglyphFormatControls}$", False),
    # Specials is the current block, FFF0..FFFF, not XSD 1.0's FEFF and FFF0..FFFD.
    ("\ufffe", "^\\p{IsSpecials}$", True),
    ("\ufeff", "^\\p{IsSpecials}$", False),
    # The private use blocks of current Unicode.
    ("\ue000\U000f0000\U0010fffd", "^[\\p{IsPrivateUseArea}\\p{IsSupplementaryPrivateUseArea-A}"
     "\\p{IsSupplementaryPrivateUseArea-B}]+$", True),
])
def test_block_escapes(text, pattern, expected):
    assert matches(text, pattern) is expected


@pytest.mark.parametrize("pattern", [
    # XF 3.1 5.6.1.5's own example of a name no Unicode version defines.
    "\\p{IsBadBlockName}",
    "\\P{IsBadBlockName}",
    "[\\p{IsBadBlockName}]",
    # The name is matched exactly: case is kept, and white space is not part of the escape.
    "\\p{isBasicLatin}",
    "\\p{IsBasiclatin}",
    "\\p{IsLatin1Supplement}",
    "\\p{Is Basic Latin}",
    "\\p{IsBasic_Latin}",
    # "Is" with no name.
    "\\p{Is}",
    # The surrogate blocks are not nameable (XSD 1.0 Appendix F): surrogates are not characters.
    "\\p{IsHighSurrogates}",
    "\\p{IsHighPrivateUseSurrogates}",
    "\\p{IsLowSurrogates}",
    # An earlier Unicode name (now Cyrillic Supplement), and a name no Unicode version defines.
    "\\p{IsCyrillicSupplementary}",
    "\\p{IsPrivateUseArea-C}",
    # The Unicode 3.1 names Unicode later replaced: the PDP knows one Unicode version, 17.0
    # (the converter writes them in current names; acal-core's _regex_blocks).
    "\\p{IsGreek}",
    "\\p{IsCombiningMarksforSymbols}",
    "\\p{IsPrivateUse}",
    # A block Unicode 18.0 added.
    "\\p{IsSeal}",
])
def test_an_undefined_block_name_is_processing_error(pattern):
    # XF 3.1 5.6.1.5: err:FORX0002; reading R24: processing-error.
    with pytest.raises(Indeterminate) as exc:
        matches("x", pattern)
    assert exc.value.status.code == PROCESSING


def test_the_block_table_is_well_formed():
    from acal_pdp._unicode_blocks import BLOCKS, UNICODE_VERSION
    assert UNICODE_VERSION == "17.0.0"
    assert len(BLOCKS) == 343  # Blocks-17.0.0.txt's 346, less the three surrogate blocks
    spans = sorted(r for rs in BLOCKS.values() for r in rs)
    for (lo, hi), nxt in zip(spans, spans[1:] + [(0x110000, 0x110000)]):
        # Blocks start and end on whole columns of 16 and do not overlap.
        assert lo % 16 == 0 and hi % 16 == 15 and lo <= hi < nxt[0]
    assert all(lo > 0xDFFF or hi < 0xD800 for lo, hi in spans)


def test_the_block_table_is_the_unicode_version_python_carries():
    # Reading R26: one Unicode version for every property (Core 8.1.2).
    import unicodedata
    from acal_pdp._unicode_blocks import UNICODE_VERSION
    from acal_pdp.config import unicode_version_problem
    assert unicodedata.unidata_version == UNICODE_VERSION
    assert unicode_version_problem() is None


def test_every_assigned_character_python_knows_is_in_a_block():
    # An independent check of the table: Unicode assigns no character outside a block, so every
    # character Python's Unicode (the same version) assigns lies in a block.
    import sys
    import unicodedata
    from acal_pdp._unicode_blocks import BLOCKS
    spans = sorted(r for rs in BLOCKS.values() for r in rs)
    outside, i = [], 0
    for cp in range(sys.maxunicode + 1):
        while i < len(spans) and spans[i][1] < cp:
            i += 1
        inside = i < len(spans) and spans[i][0] <= cp
        if not inside and unicodedata.category(chr(cp)) not in ("Cn", "Cs"):
            outside.append(hex(cp))
    assert outside == []


# --- Through the command, in all three representations -----------------------------------------

_BLOCK_CASES = {
    # pattern: (decision, status) for the value "Αθήνα"
    "^\\p{IsGreekandCoptic}+$": ("Permit", None),
    "^\\P{IsBasicLatin}+$": ("Permit", None),
    "^\\p{IsBadBlockName}+$": ("Indeterminate", PROCESSING),
}


@pytest.mark.parametrize("fmt", ["jacal", "yacal", "xacml"])
@pytest.mark.parametrize("pattern", sorted(_BLOCK_CASES))
def test_block_escapes_through_the_command(spec_dir, tmp_path, fmt, pattern):
    from helpers import policy, rule
    from test_cli import age_request, decision_of, run, write
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-regexp-match", val("\u0391\u03b8\u03ae\u03bd\u03b1"), val(pattern))))
    ext = {"jacal": "json", "yacal": "yaml", "xacml": "xml"}[fmt]
    pol = write(tmp_path, f"pol.{ext}", {"Policy": p}, fmt)
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol))
    meta = out["evaluator"]
    assert meta["inputs"]["policy"]["format"] == fmt, meta
    assert meta["inputs"]["policy"]["validation"]["state"] == "valid", meta
    assert code == 0 and meta["gaps"] == [], out
    assert meta["configuration"]["unicode-version"] == "17.0.0"
    expected, expected_status = _BLOCK_CASES[pattern]
    assert decision_of(out) == expected
    if expected_status:
        assert out["Response"]["Result"][0]["Status"]["StatusCode"]["Value"] == expected_status


# --- A converted XACML 3.0 pattern with Unicode 3.1 block names ----------------------------------

@pytest.mark.parametrize("pattern, name, expected", [
    ("^\\p{IsGreek}+$", "\u0391\u03b8\u03ae\u03bd\u03b1", "Permit"),
    ("^\\p{IsGreek}+$", "Athens", "NotApplicable"),
    ("^\\p{IsPrivateUse}+$", "\ue000\U000ffffd", "Permit"),
    ("^\\p{IsPrivateUse}+$", "\U000ffffe", "NotApplicable"),  # not in the Unicode 3.1 block
    ("^\\P{IsPrivateUse}+$", "Athens", "Permit"),
])
def test_a_converted_unicode_31_block_name_decides_as_its_source_meant(tmp_path, pattern, name, expected):
    # The converter writes IsGreek and IsPrivateUse in current names (acal-core's
    # _regex_blocks); evaluated here, the result is what the Unicode 3.1 block held.
    import warnings
    from acal_core.readers import load
    from helpers import SUBJECT, attr, decision, entity, request
    x3, f1, string = ("urn:oasis:names:tc:xacml:3.0:core:schema:wd-17",
                      "urn:oasis:names:tc:xacml:1.0:function:", "http://www.w3.org/2001/XMLSchema#string")
    path = tmp_path / "p.xml"
    path.write_text(
        f'<Policy xmlns="{x3}" PolicyId="urn:example:p" Version="1.0" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">'
        '<Target/><Rule RuleId="r" Effect="Permit"><Condition>'
        f'<Apply FunctionId="{f1}string-regexp-match">'
        f'<AttributeValue DataType="{string}">{pattern}</AttributeValue>'
        f'<Apply FunctionId="{f1}string-one-and-only"><AttributeDesignator '
        'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
        f'AttributeId="urn:example:name" DataType="{string}" MustBePresent="false"/></Apply>'
        "</Apply></Condition></Rule></Policy>", encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(path), "xacml")
    assert decision(request(entity(SUBJECT, attr("urn:example:name", name))), doc["Policy"]) == expected
