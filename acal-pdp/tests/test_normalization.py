"""Section 8.1.1: every normalization-sensitive operation behaves as if it normalized its input
strings to NFC. Each test gives the same text decomposed (e + U+0301) and precomposed (U+00E9),
in-process and, through the command, in all three hub representations."""
from __future__ import annotations

import json

import pytest

from acal_pdp.errors import Indeterminate
from helpers import SYNTAX, apply, ev, val
from test_cli import decision_of, run, write

E_DECOMPOSED = "e\u0301"   # e, COMBINING ACUTE ACCENT
E_PRECOMPOSED = "\u00e9"   # LATIN SMALL LETTER E WITH ACUTE


def result(expr: dict):
    return ev(expr).v


def first_character(text: str) -> dict:
    return apply("string-substring", val(text), val(0), val(1))


# --- Operations that are normalization-sensitive ------------------------------------------------

def test_substring_counts_positions_in_nfc():
    # The reported case: the first character of e + U+0301 + x is U+00E9.
    assert result(first_character(E_DECOMPOSED + "x")) == E_PRECOMPOSED
    assert result(apply("string-equal", first_character(E_DECOMPOSED + "x"), val(E_PRECOMPOSED))) is True
    assert result(apply("string-substring", val(E_DECOMPOSED + "x"), val(1), val(-1))) == "x"
    # The length is the NFC length: 2 here, so position 3 is out of bounds.
    with pytest.raises(Indeterminate):
        ev(apply("string-substring", val(E_DECOMPOSED + "x"), val(3), val(-1)))
    out = ev(apply("anyURI-substring", val("urn:caf" + E_DECOMPOSED, "anyURI"), val(7), val(-1)))
    assert out.v == E_PRECOMPOSED


@pytest.mark.parametrize("name,a,b", [
    ("string-equal", E_DECOMPOSED, E_PRECOMPOSED),
    ("string-equal-ignore-case", "E\u0301", E_PRECOMPOSED),
    ("string-equal-ignore-case", E_DECOMPOSED.upper(), "\u00c9"),
    ("string-starts-with", "caf" + E_PRECOMPOSED + "s", "caf" + E_DECOMPOSED),
    ("string-ends-with", "caf" + E_DECOMPOSED, E_PRECOMPOSED),
    ("string-contains", "un caf" + E_DECOMPOSED + " noir", E_PRECOMPOSED + " n"),
    ("string-greater-than-or-equal", E_DECOMPOSED, E_PRECOMPOSED),
    ("string-less-than-or-equal", E_DECOMPOSED, E_PRECOMPOSED),
    ("string-regexp-match", E_DECOMPOSED, "^" + E_PRECOMPOSED + "$"),
    ("string-regexp-match", E_PRECOMPOSED, "^" + E_DECOMPOSED + "$"),
    ("string-regexp-match", E_DECOMPOSED, "^[" + E_PRECOMPOSED + "]$"),
])
def test_boolean_string_functions_compare_in_nfc(name, a, b):
    assert result(apply(name, val(a), val(b))) is True


def test_ordering_is_by_the_nfc_form():
    # Decomposed, the text starts with "e", before "f"; in NFC it starts with U+00E9, after "f".
    assert result(apply("string-less-than", val(E_DECOMPOSED), val("f"))) is False
    assert result(apply("string-greater-than", val(E_DECOMPOSED), val("f"))) is True


def test_regular_expressions_match_the_nfc_of_other_types():
    uri = val("urn:example:caf" + E_DECOMPOSED, "anyURI")
    assert result(apply("anyURI-regexp-match", uri, val(E_PRECOMPOSED + "$"))) is True
    assert result(apply("anyURI-equal", uri, val("urn:example:caf" + E_PRECOMPOSED, "anyURI"))) is True
    assert result(apply("anyURI-starts-with", uri, val("urn:example:caf" + E_PRECOMPOSED))) is True


def test_bag_and_set_functions_use_nfc_equality():
    bag = apply("string-bag", val(E_DECOMPOSED), val(E_PRECOMPOSED), val("x"))
    assert result(apply("string-is-in", val(E_PRECOMPOSED), apply("string-bag", val(E_DECOMPOSED)))) is True
    assert len(ev(apply("string-union", bag, apply("string-bag"))).items) == 2  # one is a duplicate
    assert result(apply("string-set-equals", apply("string-bag", val(E_DECOMPOSED)),
                        apply("string-bag", val(E_PRECOMPOSED)))) is True


def test_string_minimum_orders_by_the_nfc_form():
    out = ev(apply("string-minimum", apply("string-bag", val(E_DECOMPOSED), val("f"))))
    assert out.v == "f"


def test_lower_case_of_nfc():
    assert result(apply("string-normalize-to-lower-case", val("E\u0301"))) == E_PRECOMPOSED


def test_from_string_reads_the_nfc_of_its_input():
    # U+037E GREEK QUESTION MARK is ";" in NFC, which RFC 4514 requires escaped in a value.
    with pytest.raises(Indeterminate) as exc:
        ev(apply("x500Name-from-string", val("cn=a\u037eb")))
    assert exc.value.status.code == SYNTAX
    # U+1FEF GREEK VARIA is "`" in NFC, which an RFC 5321 Atom may hold.
    out = ev(apply("rfc822Name-from-string", val("a\u1fefb@example.com")))
    assert out.v == ("a`b", "example.com")
    out = ev(apply("anyURI-from-string", val("urn:caf" + E_DECOMPOSED)))
    assert out.v == "urn:caf" + E_PRECOMPOSED


def test_a_literal_is_read_as_written():
    # Reading R40: a document's literal is not an operation of Annex C; read as written, it is a
    # valid x500Name (U+037E is a non-ASCII character in a value), as the validators read it.
    assert ev(val("cn=a\u037eb", "x500Name")).dt == "x500Name"


def test_rfc822_name_match_takes_its_pattern_in_nfc():
    # U+212A KELVIN SIGN is "K" in NFC.
    name = val("Anderson@KELVIN.example", "rfc822Name")
    assert result(apply("rfc822Name-match", name, val("\u212aELVIN.example"))) is True


# --- Operations that are not: the output is the same modulo NFC ----------------------------------

def test_concatenation_keeps_the_written_forms():
    out = result(apply("string-concatenate", val("e"), val("\u0301")))
    assert out == E_DECOMPOSED  # NFC(e) + NFC(U+0301) normalizes to the same as NFC(e + U+0301)
    assert result(apply("string-equal", apply("string-concatenate", val("e"), val("\u0301")),
                        val(E_PRECOMPOSED))) is True


# --- Through the command, in all three representations -----------------------------------------

_DT = "urn:oasis:names:tc:acal:1.0:data-type:"
_FN = "urn:oasis:names:tc:acal:1.0:function:"

CASES = {
    # (outer function, its arguments as (function or None, literal) pairs) -> Permit
    "substring": ("string-equal", [("string-substring", "e\u0301x"), (None, "\u00e9")]),
    "regexp": ("string-regexp-match", [(None, "caf\u00e9"), (None, "^cafe\u0301$")]),
    "ignore-case": ("string-equal-ignore-case", [(None, "CAFE\u0301"), (None, "caf\u00e9")]),
}


def _jacal(case: str) -> dict:
    outer, args = CASES[case]
    arguments = []
    for function, literal in args:
        if function == "string-substring":
            arguments.append({"Apply": {"FunctionId": _FN + function, "Argument": [
                {"Value": literal}, {"Value": 0}, {"Value": 1}]}})
        else:
            arguments.append({"Value": literal})
    return {"Policy": {"PolicyId": "urn:example:p", "Version": "1",
                       "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides",
                       "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit", "Condition": {
                           "Apply": {"FunctionId": _FN + outer, "Argument": arguments}}}}]}}


def _xml_text(text: str) -> str:
    """Non-ASCII characters as character references, so the file's bytes hold them decomposed
    or precomposed exactly as the test writes them."""
    return "".join(c if ord(c) < 128 else f"&#x{ord(c):X};" for c in text)


def _xacml(case: str) -> str:
    outer, args = CASES[case]
    parts = []
    for function, literal in args:
        if function == "string-substring":
            parts.append(f'<Apply FunctionId="{_FN}{function}"><Value>{_xml_text(literal)}</Value>'
                         f'<Value DataType="{_DT}integer">0</Value>'
                         f'<Value DataType="{_DT}integer">1</Value></Apply>')
        else:
            parts.append(f"<Value>{_xml_text(literal)}</Value>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema" PolicyId="urn:example:p" '
            'Version="1" CombiningAlgId="urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides">'
            f'<Rule Id="r" Effect="Permit"><Condition><Apply FunctionId="{_FN}{outer}">'
            + "".join(parts) + "</Apply></Condition></Rule></Policy>\n")


_REQUEST = {"Request": {"RequestEntity": [{
    "Category": "urn:oasis:names:tc:acal:1.0:subject-category:access-subject",
    "RequestAttribute": [{"AttributeId": "urn:example:unused", "Value": ["x"]}]}]}}


@pytest.mark.parametrize("fmt", ["jacal", "yacal", "xacml"])
@pytest.mark.parametrize("case", sorted(CASES))
def test_decomposed_input_decides_as_its_nfc_does(spec_dir, tmp_path, fmt, case):
    if fmt == "xacml":
        pol = tmp_path / "pol.xml"
        pol.write_text(_xacml(case), encoding="utf-8")
    else:
        pol = write(tmp_path, f"pol.{'json' if fmt == 'jacal' else 'yaml'}", _jacal(case), fmt)
    # The file really holds the decomposed text: no reader or writer normalized it.
    raw = pol.read_text(encoding="utf-8")
    assert "\u0301" in raw or "&#x301;" in raw or "\\u0301" in raw
    req = write(tmp_path, "req.json", _REQUEST)
    code, out = run(spec_dir, str(req), str(pol))
    assert out["evaluator"]["inputs"]["policy"]["format"] == fmt, out["evaluator"]
    assert code == 0, out
    assert decision_of(out) == "Permit", json.dumps(out)[:400]
