"""Unicode 3.1 block names (XSD 1.1 Part 2 lists them as superseded) in XACML 1.0-3.0 and ALFA
regular expressions are written in current names: IsGreek, IsCombiningMarksforSymbols and
IsPrivateUse are undefined in ACAL's Unicode (XF 3.1 5.6.1.5 makes such a name invalid)."""
from __future__ import annotations

import warnings

import pytest

from acal_core.readers import load, load_with_report
from acal_core.readers._regex_blocks import SupersededBlockError, rewrite_pattern
from acal_core.readers.xacml import XACMLUnsupportedFeatureError

PU = "\\p{IsPrivateUseArea}\U000F0000-\U000FFFFD\U00100000-\U0010FFFD"


@pytest.mark.parametrize("pattern, written", [
    ("^\\p{IsGreek}+$", "^\\p{IsGreekandCoptic}+$"),
    ("\\P{IsGreek}", "\\P{IsGreekandCoptic}"),
    ("[a\\p{IsGreek}]", "[a\\p{IsGreekandCoptic}]"),
    ("\\p{IsCombiningMarksforSymbols}", "\\p{IsCombiningDiacriticalMarksforSymbols}"),
    # IsPrivateUse is three ranges (XSD 1.1); later Unicode's supplementary blocks are wider,
    # so the supplementary parts are written as ranges of literal characters.
    ("^\\p{IsPrivateUse}+$", f"^[{PU}]+$"),
    ("^\\P{IsPrivateUse}$", f"^[^{PU}]$"),
    ("[a\\p{IsPrivateUse}]", f"[a{PU}]"),
    ("[^a\\p{IsPrivateUse}]", f"[^a{PU}]"),
    ("[a-z-[\\p{IsPrivateUse}]]", f"[a-z-[{PU}]]"),
    # An escaped backslash is not the start of an escape; current names are left alone.
    ("\\\\p{IsGreek}", "\\\\p{IsGreek}"),
    ("\\p{IsGreekandCoptic}\\p{IsBasicLatin}\\p{Lu}", "\\p{IsGreekandCoptic}\\p{IsBasicLatin}\\p{Lu}"),
    # A name kept by later Unicode keeps it, even where its range grew (XSD 1.0 left the
    # version open).
    ("\\p{IsSpecials}", "\\p{IsSpecials}"),
])
def test_rewrite_pattern(pattern, written):
    assert rewrite_pattern(pattern) == written


@pytest.mark.parametrize("pattern", ["[a\\P{IsPrivateUse}]", "[^\\P{IsPrivateUse}]"])
def test_a_negated_private_use_escape_inside_a_class_is_refused(pattern):
    with pytest.raises(SupersededBlockError, match="inside a character class"):
        rewrite_pattern(pattern)


def test_the_private_use_rewrite_holds_exactly_the_unicode_31_ranges():
    import re
    # The Unicode 3.1 block (XSD 1.1): E000..F8FF, F0000..FFFFD, 100000..10FFFD.
    inside = ["\ue000", "\uf8ff", "\U000f0000", "\U000ffffd", "\U00100000", "\U0010fffd"]
    outside = ["\uf900", "\U000ffffe", "\U000fffff", "\U0010fffe", "a"]
    # Python's re reads these ranges as XSD does; \p{IsPrivateUseArea} is E000..F8FF.
    py = rewrite_pattern("^\\p{IsPrivateUse}$").replace("\\p{IsPrivateUseArea}", "\ue000-\uf8ff")
    assert all(re.match(py, c) for c in inside)
    assert not any(re.match(py, c) for c in outside)


# --- Through the XACML reader --------------------------------------------------------------------

X3 = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
X1F = "urn:oasis:names:tc:xacml:1.0:function:"
X3F = "urn:oasis:names:tc:xacml:3.0:function:"
STRING = "http://www.w3.org/2001/XMLSchema#string"
SUBJECT = "urn:oasis:names:tc:xacml:1.0:subject-category:access-subject"
DESIGNATOR = (f'<AttributeDesignator Category="{SUBJECT}" AttributeId="urn:example:name" '
              f'DataType="{STRING}" MustBePresent="false"/>')


def _value(text):
    return f'<AttributeValue DataType="{STRING}">{text}</AttributeValue>'


def _policy(tmp_path, target="", condition=""):
    cond = f"<Condition>{condition}</Condition>" if condition else ""
    path = tmp_path / "p.xml"
    path.write_text(
        f'<Policy xmlns="{X3}" PolicyId="urn:example:p" Version="1.0" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">'
        f'<Target>{target}</Target><Rule RuleId="r" Effect="Permit">{cond}</Rule></Policy>',
        encoding="utf-8")
    return path


def _patterns(doc):
    """Every string literal in the converted policy."""
    found = []

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("Value"), str):
                found.append(x["Value"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(doc)
    return found


GREEK, PRIVATE = _value("^\\p{IsGreek}+$"), _value("\\p{IsPrivateUse}")
GREEK_BARE, MARKS = _value("\\p{IsGreek}"), _value("\\p{IsCombiningMarksforSymbols}")
ONE = f'<Apply FunctionId="{X1F}string-one-and-only">{DESIGNATOR}</Apply>'
CONDITION = f'<Apply FunctionId="{X1F}string-regexp-match">{GREEK}{ONE}</Apply>'
TARGET = (f'<AnyOf><AllOf><Match MatchId="{X1F}string-regexp-match">{PRIVATE}{DESIGNATOR}</Match>'
          '</AllOf></AnyOf>')
ANY_OF = (f'<Apply FunctionId="{X3F}any-of"><Function FunctionId="{X1F}string-regexp-match"/>'
          f'{GREEK_BARE}{DESIGNATOR}</Apply>')
BAG = (f'<Apply FunctionId="{X3F}any-of-any"><Function FunctionId="{X1F}string-regexp-match"/>'
       f'<Apply FunctionId="{X1F}string-bag">{GREEK_BARE}{MARKS}</Apply>{DESIGNATOR}</Apply>')


@pytest.mark.parametrize("where, xml, old, new", [
    ("condition", CONDITION, "^\\p{IsGreek}+$", "^\\p{IsGreekandCoptic}+$"),
    ("target", TARGET, "\\p{IsPrivateUse}", f"[{PU}]"),
    ("condition", ANY_OF, "\\p{IsGreek}", "\\p{IsGreekandCoptic}"),
    ("condition", BAG, "\\p{IsCombiningMarksforSymbols}", "\\p{IsCombiningDiacriticalMarksforSymbols}"),
])
def test_a_converted_xacml_pattern_is_written_in_current_names(tmp_path, where, xml, old, new):
    path = _policy(tmp_path, **{where: xml})
    doc, report = load_with_report(str(path), "xacml")
    assert new in _patterns(doc) and old not in _patterns(doc)
    assert ("regular expression", old, new) in report.content_changes()
    with pytest.raises(XACMLUnsupportedFeatureError, match="Refused under --strict"):
        load(str(path), "xacml", strict=True)


def test_the_value_tested_is_not_rewritten(tmp_path):
    # Only the pattern is a regular expression: a literal subject is data, kept as written.
    xml = f'<Apply FunctionId="{X1F}string-regexp-match">{_value("x")}{GREEK_BARE}</Apply>'
    doc, report = load_with_report(str(_policy(tmp_path, condition=xml)), "xacml")
    assert sorted(_patterns(doc)) == ["\\p{IsGreek}", "x"]
    assert report.content_changes() == []


def test_a_pattern_in_current_names_converts_without_a_note(tmp_path):
    xml = CONDITION.replace("IsGreek", "IsGreekandCoptic")
    doc, report = load_with_report(str(_policy(tmp_path, condition=xml)), "xacml")
    assert "^\\p{IsGreekandCoptic}+$" in _patterns(doc)
    assert report.content_changes() == []


def test_an_unwritable_pattern_is_refused(tmp_path):
    xml = CONDITION.replace("^\\p{IsGreek}+$", "[a\\P{IsPrivateUse}]")
    with pytest.raises(XACMLUnsupportedFeatureError, match="inside a character class"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            load(str(_policy(tmp_path, condition=xml)), "xacml")


# --- Through the ALFA reader ---------------------------------------------------------------------

def test_a_converted_alfa_pattern_is_written_in_current_names(tmp_path):
    pytest.importorskip("lark")
    path = tmp_path / "p.alfa"
    path.write_text(
        "namespace com.example {\n  policy P {\n    apply firstApplicable\n"
        '    rule R { permit condition stringRegexpMatch("^\\p{IsGreek}+$", '
        "Attributes.subject.role) }\n  }\n}\n", encoding="utf-8")
    doc, report = load_with_report(str(path), "alfa")
    assert "^\\p{IsGreekandCoptic}+$" in _patterns(doc)
    assert ("regular expression", "^\\p{IsGreek}+$", "^\\p{IsGreekandCoptic}+$") in report.content_changes()


# --- A pattern held in a variable, and strings whose use is not known ---------------------------

def _with_variable(tmp_path, definition, use_as_pattern=True):
    pattern = '<VariableReference VariableId="pat"/>' if use_as_pattern else _value("x")
    path = tmp_path / "p.xml"
    path.write_text(
        f'<Policy xmlns="{X3}" PolicyId="urn:example:p" Version="1.0" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">'
        f'<Target/><VariableDefinition VariableId="pat">{definition}</VariableDefinition>'
        # XACML's order: the pattern first, then the value.
        f'<Rule RuleId="r" Effect="Permit"><Condition><Apply FunctionId="{X1F}string-regexp-match">'
        f'{pattern}{ONE}</Apply></Condition></Rule></Policy>',
        encoding="utf-8")
    return path


def test_a_pattern_a_variable_holds_is_rewritten_in_its_definition(tmp_path):
    doc, report = load_with_report(str(_with_variable(tmp_path, GREEK)), "xacml")
    definition = doc["Policy"]["VariableDefinition"][0]["Expression"]
    assert definition == {"Value": "^\\p{IsGreekandCoptic}+$"}
    assert ("regular expression", "^\\p{IsGreek}+$", "^\\p{IsGreekandCoptic}+$") in report.content_changes()
    assert not any("kept as written" in n.message for n in report.notes)


def test_a_string_whose_use_is_not_known_is_kept_with_a_note(tmp_path):
    # The variable is never where a regexp-match takes its pattern: its use cannot be known.
    path = _with_variable(tmp_path, GREEK, use_as_pattern=False)
    doc, report = load_with_report(str(path), "xacml")
    assert doc["Policy"]["VariableDefinition"][0]["Expression"] == {"Value": "^\\p{IsGreek}+$"}
    assert report.content_changes() == []
    assert any("kept as written" in n.message and "IsGreek" in n.message for n in report.notes)
    with pytest.raises(XACMLUnsupportedFeatureError, match="Refused under --strict"):
        load(str(path), "xacml", strict=True)


# --- Hub input is read as written ---------------------------------------------------------------

def test_hub_input_is_never_rewritten(tmp_path):
    # XACML 4.0 is the hub: an old block name there is the document's own error, and conversion
    # between hub serializations is lossless.
    x4, fn = "urn:oasis:names:tc:xacml:4.0:core:schema", "urn:oasis:names:tc:acal:1.0:function:"
    path = tmp_path / "p.xml"
    path.write_text(
        f'<Policy xmlns="{x4}" PolicyId="urn:example:p" Version="1" '
        'CombiningAlgId="urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides">'
        f'<Rule Id="r" Effect="Permit"><Condition><Apply FunctionId="{fn}string-regexp-match">'
        '<Value>abc</Value><Value>^\\p{IsGreek}+$</Value></Apply></Condition></Rule></Policy>',
        encoding="utf-8")
    doc, report = load_with_report(str(path), "xacml")
    assert "^\\p{IsGreek}+$" in _patterns(doc)
    assert report.content_changes() == []
    assert not report.notes


# --- Written in every hub serialization and validated -------------------------------------------

@pytest.mark.parametrize("to", ["jacal", "yacal", "xacml"])
@pytest.mark.parametrize("xml, new", [
    (CONDITION, "^\\p{IsGreekandCoptic}+$"),
    (TARGET, f"[{PU}]"),
])
def test_rewritten_patterns_are_written_validated_and_read_back(tmp_path, to, xml, new):
    # Literal supplementary private-use characters must survive every writer and validator.
    pytest.importorskip("acal_converter")
    from click.testing import CliRunner
    from acal_converter.cli import main
    where = "target" if xml is TARGET else "condition"
    src = _policy(tmp_path, **{where: xml})
    out = tmp_path / f"out.{ {'jacal': 'json', 'yacal': 'yaml', 'xacml': 'xml'}[to] }"
    result = CliRunner().invoke(main, [str(src), "--to", to, "-o", str(out), "--validate"])
    assert result.exit_code == 0, result.output
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        back = load(str(out), {"jacal": "jacal", "yacal": "yacal", "xacml": "xacml"}[to])
    assert new in _patterns(back)
