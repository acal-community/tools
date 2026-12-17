"""ALFA and Cedar write the swapped functions in XACML's order; the converted ACAL must test the
same thing. Checked by evaluating the converted call with ACAL's own definitions (ACAL Core,
Annex C: the candidate first, the pattern second), not by comparing argument positions."""
from __future__ import annotations

import re
import warnings

import pytest

from acal_core.readers import load

FN = "urn:oasis:names:tc:acal:1.0:function:"

# ACAL Core Annex C, as written there: "true if the first string ends with the second string";
# for regexp-match, "the first argument SHALL be a general string and the second argument SHALL
# be a regular expression".
ACAL = {
    FN + "string-starts-with": lambda a, b: a.startswith(b),
    FN + "string-ends-with": lambda a, b: a.endswith(b),
    FN + "string-contains": lambda a, b: b in a,
    FN + "string-regexp-match": lambda a, b: re.search(b, a) is not None,
}


def _evaluate(expr, role):
    """Evaluate a converted condition for a subject whose role is *role*."""
    if "Value" in expr:
        return expr["Value"]
    if "AttributeDesignator" in expr:
        return [role]
    if "VariableReference" in expr:
        raise AssertionError("not used here")
    apply_ = expr["Apply"]
    fn, args = apply_["FunctionId"], apply_["Argument"]
    if fn.endswith("-one-and-only"):
        (bag,) = [_evaluate(a, role) for a in args]
        return bag[0]
    if fn == FN + "any-of-any":
        f = ACAL[args[0]["Function"]["Id"]]
        a, b = (_evaluate(x, role) for x in args[1:])
        a, b = (x if isinstance(x, list) else [x] for x in (a, b))
        return any(f(x, y) for x in a for y in b)
    a, b = (_evaluate(x, role) for x in args)
    return ACAL[fn](a, b)


def _condition(doc):
    """The first rule's Condition, wherever the reader nests it (a Bundle carries its sets)."""
    def find(x):
        if isinstance(x, dict):
            if "Rule" in x and isinstance(x["Rule"], dict) and "Condition" in x["Rule"]:
                return x["Rule"]["Condition"]
            for v in x.values():
                r = find(v)
                if r is not None:
                    return r
        elif isinstance(x, list):
            for v in x:
                r = find(v)
                if r is not None:
                    return r
        return None
    found = find(doc)
    assert found is not None, doc
    return found


def _alfa(tmp_path, condition):
    path = tmp_path / "p.alfa"
    path.write_text("namespace com.example {\n  policy P {\n    apply firstApplicable\n"
                    f"    rule R {{ permit condition {condition} }}\n  }}\n}}\n", encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(path), "alfa")
    return _condition(doc)


@pytest.mark.parametrize("call, role, holds", [
    # ALFA, as system.alfa declares: the pattern, prefix or suffix first, the value second.
    ('stringStartsWith("adm", Attributes.subject.role)', "admin", True),
    ('stringStartsWith("adm", Attributes.subject.role)', "ad", False),
    ('stringEndsWith("min", Attributes.subject.role)', "admin", True),
    ('stringEndsWith("min", Attributes.subject.role)', "mi", False),
    ('stringContains("dmi", Attributes.subject.role)', "admin", True),
    ('stringContains("dmi", Attributes.subject.role)', "dm", False),
    ('stringRegexpMatch("^adm", Attributes.subject.role)', "admin", True),
    ('stringRegexpMatch("^adm", Attributes.subject.role)', "^adm", False),
])
def test_alfa_swapped_function_decides_as_written(tmp_path, call, role, holds):
    assert _evaluate(_alfa(tmp_path, call), role) is holds


@pytest.mark.parametrize("pattern, role, holds", [
    ("adm*", "admin", True),
    ("adm*", "user", False),
    ("*min", "admin", True),
])
def test_cedar_like_decides_as_written(tmp_path, pattern, role, holds):
    """Cedar `principal.role like "adm*"`: the attribute is the string, the pattern the regex."""
    path = tmp_path / "p.cedar"
    path.write_text(f'permit (principal, action, resource) when {{ principal.role like "{pattern}" }};',
                    encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(path), "cedar")
    condition = _condition(doc)
    found = []

    def find(x):
        if isinstance(x, dict):
            if x.get("Apply", {}).get("FunctionId") in (FN + "string-regexp-match", FN + "any-of-any") \
                    and "regexp" in str(x):
                found.append(x)
                return
            for v in x.values():
                find(v)
        elif isinstance(x, list):
            for v in x:
                find(v)
    find(condition)
    assert found, condition
    assert _evaluate(found[0], role) is holds
