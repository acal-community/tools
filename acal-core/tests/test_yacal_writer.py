"""The YACAL writer's presentation rules (YACAL 5.1.3, 5.3.3, 5.4.4.3)."""
from __future__ import annotations

import io
import math

from ruamel.yaml import YAML

from acal_core.compare import _canonical_value
from acal_core.writers.yacal import dump

DT = "urn:oasis:names:tc:acal:1.0:data-type:"


def _text(doc: dict) -> str:
    out = io.StringIO()
    dump(doc, out)
    return out.getvalue()


def test_uris_and_versions_are_quoted():
    # 5.1.3: "URIs MUST be quoted"; 5.3.3: VersionType values "MUST be quoted".
    text = _text({"Policy": {"PolicyId": "urn:example:p", "Version": "1.2.3",
                             "CombiningAlgId": "deny-overrides"}})
    assert 'PolicyId: "urn:example:p"' in text
    assert 'Version: "1.2.3"' in text
    assert "CombiningAlgId: deny-overrides" in text  # a short identifier needs no quotes


def test_non_finite_doubles_are_written_as_yaml_floats():
    # 5.4.4.3: a YACAL processor SHALL NOT accept a typed Double whose value is not finite.
    doc = {"Policy": {"VariableDefinition": [
        {"VariableId": v, "Expression": {"Value": {"DataType": DT + "double", "Value": lex}}}
        for v, lex in (("a", "NaN"), ("b", "INF"), ("c", "-INF"), ("d", "1.5"))]}}
    text = _text(doc)
    assert "Value: .nan" in text and "Value: .inf" in text and "Value: -.inf" in text
    back = YAML(typ="safe").load(text)
    exprs = [d["Expression"]["Value"] for d in back["Policy"]["VariableDefinition"]]
    assert math.isnan(exprs[0]) and exprs[1] == math.inf and exprs[2] == -math.inf
    assert exprs[3] == {"DataType": DT + "double", "Value": "1.5"}  # finite: kept typed


def test_non_finite_doubles_compare_equal_however_written():
    assert _canonical_value(math.nan, None) == _canonical_value(
        {"DataType": DT + "double", "Value": "NaN"}, None)
    assert _canonical_value(math.inf, None) == _canonical_value(
        {"DataType": DT + "double", "Value": "+INF"}, None)
