"""The acal-evaluate interface: inputs in any hub serialization, the printed JSON, exit codes, and
that nothing is written beside the inputs. These tests read the specification files (schemas,
constraint catalog, predefined short identifier sets), so they need the spec checkout."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from acal_core.writers import write_to_string
from acal_pdp.cli import main
from acal_pdp.functions import IMPLEMENTATIONS
from helpers import (
    OK, PROCESSING, SUBJECT, SYNTAX, apply, attr, designator, dt, entity, fn, policy,
    reference, request, rule, val,
)

AGE = "urn:example:age"

ADULT = policy("urn:example:adult", "deny-overrides", rule("r", "Permit", apply(
    "integer-greater-than-or-equal",
    apply("integer-one-and-only", designator(AGE, data_type="integer", must=True)),
    val("18", "integer"))))


def write(tmp: Path, name: str, doc: dict, fmt: str = "jacal") -> Path:
    path = tmp / name
    path.write_text(json.dumps(doc) if fmt == "jacal" else write_to_string(doc, fmt), encoding="utf-8")
    return path


def age_request(age: int) -> dict:
    return {"Request": request(entity(SUBJECT, attr(AGE, {"DataType": dt("integer"), "Value": str(age)},
                                                    data_type="integer")))}


def run(spec_dir: Path, *args: str) -> tuple[int, dict]:
    result = CliRunner().invoke(main, [*args, "--spec-source", str(spec_dir), "--compact"])
    output = result.stdout.strip().splitlines()
    return result.exit_code, (json.loads(output[-1]) if output else {})


def decision_of(out: dict) -> str:
    return out["Response"]["Result"][0]["Decision"]


def test_decision_exit_code_and_output_shape(spec_dir, tmp_path):
    req = write(tmp_path, "req.json", age_request(30))
    pol = write(tmp_path, "pol.json", {"Policy": ADULT})
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 0
    assert set(out) == {"Response", "evaluator"}
    assert decision_of(out) == "Permit"
    assert out["Response"]["Result"][0]["Status"] == {"StatusCode": {"Value": OK}}
    meta = out["evaluator"]
    assert meta["format"] == 1 and meta["tool"] == "acal-evaluate"
    assert meta["gaps"] == [] and meta["refused"] is None
    assert meta["inputs"]["policy"]["format"] == "jacal"
    assert meta["inputs"]["policy"]["validation"]["state"] == "valid"
    assert meta["configuration"]["indeterminate-status"] == "determining"


def test_the_response_is_a_valid_jacal_response(spec_dir, tmp_path):
    from jacal_validator.validator import validate
    req = write(tmp_path, "req.json", {"Request": request(entity(SUBJECT, attr("urn:example:x", "1", include=True)))})
    pol = write(tmp_path, "pol.json", {"Policy": ADULT})
    code, out = run(spec_dir, str(req), str(pol))
    assert decision_of(out) == "Indeterminate"  # the age is missing
    response = tmp_path / "out" / "response.json"
    response.parent.mkdir()
    response.write_text(json.dumps({"Response": out["Response"]}), encoding="utf-8")
    result = validate(response,
                      core_structure_path=spec_dir / "acal-core-json-v1.0-schema.json",
                      core_constraints_path=spec_dir / "acal-core-yaml-v1.0-constraints.yaml",
                      xpath_structure_path=spec_dir / "acal-xpath-json-v1.0-schema.json",
                      jsonpath_structure_path=spec_dir / "acal-jsonpath-json-v1.0-schema.json")
    assert result.valid, [i.message for i in result.issues]


@pytest.mark.parametrize("fmt,suffix", [("jacal", "json"), ("yacal", "yaml"), ("xacml", "xml")])
def test_every_hub_serialization_gives_the_same_decision(spec_dir, tmp_path, fmt, suffix):
    pol = write(tmp_path, f"pol.{suffix}", {"Policy": ADULT}, fmt)
    for age, expected in ((30, "Permit"), (12, "NotApplicable")):
        req = write(tmp_path, f"req{age}.{suffix}", age_request(age), fmt)
        code, out = run(spec_dir, str(req), str(pol))
        assert code == 0, out
        assert decision_of(out) == expected
        assert out["evaluator"]["inputs"]["request"]["format"] == fmt


def test_a_spoke_is_refused(spec_dir, tmp_path):
    xacml3 = tmp_path / "pol.xml"
    xacml3.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
        'Version="1.0" RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:'
        'deny-overrides"><Target/><Rule RuleId="r" Effect="Permit"/></Policy>', encoding="utf-8")
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(xacml3))
    assert code == 1
    assert out["Response"] is None
    assert "XACML 3.0" in out["evaluator"]["refused"]["reason"]


def test_an_invalid_input_is_refused_or_answered_as_section_8_17_2_says(spec_dir, tmp_path):
    broken = dict(ADULT)
    del broken["CombiningAlgId"]
    pol = write(tmp_path, "pol.json", {"Policy": broken})
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 1
    assert out["evaluator"]["refused"]["validation"]["state"] == "invalid"
    code, out = run(spec_dir, str(req), str(pol), "--invalid", "indeterminate")
    assert code == 0
    assert decision_of(out) == "Indeterminate"
    assert out["Response"]["Result"][0]["Status"]["StatusCode"]["Value"] == SYNTAX


def test_a_request_must_be_a_request(spec_dir, tmp_path):
    pol = write(tmp_path, "pol.json", {"Policy": ADULT})
    code, out = run(spec_dir, str(pol), str(pol))
    assert code == 1
    assert "not a Request" in out["evaluator"]["refused"]["reason"]


def test_a_gap_exits_3_and_is_named(spec_dir, tmp_path, monkeypatch):
    # Every mandatory function is implemented; remove one to see how a gap is reported.
    monkeypatch.delitem(IMPLEMENTATIONS, "string-starts-with")
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-starts-with", val("abc"), val("a"))))
    pol = write(tmp_path, "pol.json", {"Policy": p})
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 3
    assert decision_of(out) == "Indeterminate"
    assert out["Response"]["Result"][0]["Status"]["StatusCode"]["Value"] == PROCESSING
    assert out["evaluator"]["gaps"] == [fn("string-starts-with")]


def test_a_tool_error_exits_2(tmp_path):
    pol = write(tmp_path, "pol.json", {"Policy": ADULT})
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(tmp_path / "no-such-spec", str(req), str(pol))
    assert code == 2
    assert out["Response"] is None and out["evaluator"]["error"]


def test_short_identifiers_from_the_predefined_set(spec_dir, tmp_path):
    p = {"PolicyId": "urn:example:p", "Version": "1",
         "ShortIdSetReference": ["urn:oasis:names:tc:acal:1.0:core:identifiers"],
         "CombiningAlgId": "deny-overrides",
         "CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit", "Condition": {"Apply": {
             "FunctionId": "integer-greater-than", "Argument": [
                 {"Apply": {"FunctionId": "integer-one-and-only", "Argument": [
                     {"AttributeDesignator": {"Category": "access-subject", "AttributeId": AGE,
                                              "DataType": "integer"}}]}},
                 {"Value": 17}]}}}}]}
    pol = write(tmp_path, "pol.json", {"Policy": p})
    req = write(tmp_path, "req.json", {"Request": {
        "ShortIdSetReference": ["urn:oasis:names:tc:acal:1.0:core:identifiers"],
        "RequestEntity": [{"Category": "access-subject", "RequestAttribute": [
            {"AttributeId": AGE, "DataType": "integer", "Value": [18]}]}]}})
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 0, out
    assert decision_of(out) == "Permit"


def test_bundle_shared_variable_and_include(spec_dir, tmp_path):
    shared = {"Id": "urn:example:minimum", "Version": "1", "Expression": {"Value": {
        "DataType": dt("integer"), "Value": "21"}}}
    target = policy("urn:example:drinking", "deny-overrides", rule("r", "Permit", apply(
        "integer-greater-than-or-equal",
        apply("integer-one-and-only", designator(AGE, data_type="integer", must=True)),
        {"SharedVariableReference": {"Id": "urn:example:minimum"}})))
    top = policy("urn:example:top", "first-applicable", reference("urn:example:drinking"))
    bundle = {"Bundle": {"SharedVariableDefinition": [shared], "Policy": [top],
                         "PolicyReference": {"Id": "urn:example:top"}}}
    pol = write(tmp_path, "bundle.json", bundle)
    inc = write(tmp_path, "drinking.json", {"Policy": target})
    for age, expected in ((25, "Permit"), (19, "NotApplicable")):
        req = write(tmp_path, f"req{age}.json", age_request(age))
        for flags in ((), ("--no-validate",)):
            code, out = run(spec_dir, str(req), str(pol), "--include", str(inc), *flags)
            assert code == 0, out
            assert decision_of(out) == expected
    # Validated, the included policy's reference to the bundle's shared variable resolves.
    code, out = run(spec_dir, str(req), str(pol), "--include", str(inc))
    states = [out["evaluator"]["inputs"]["policy"]["validation"]["state"],
              out["evaluator"]["inputs"]["include"][0]["validation"]["state"]]
    assert "invalid" not in states, out["evaluator"]["inputs"]


def test_now_pins_the_environment_attributes(spec_dir, tmp_path):
    today = "urn:oasis:names:tc:acal:1.0:environment:current-date"
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "date-equal",
        apply("date-one-and-only", designator(today, "urn:oasis:names:tc:acal:1.0:attribute-category:environment", "date")),
        val("2030-01-01Z", "date"))))
    pol = write(tmp_path, "pol.json", {"Policy": p})
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol), "--now", "2030-01-01T09:00:00Z")
    assert decision_of(out) == "Permit"
    code, out = run(spec_dir, str(req), str(pol), "--now", "2030-01-02T09:00:00Z")
    assert decision_of(out) == "NotApplicable"


def test_nothing_is_written_beside_the_inputs(spec_dir, tmp_path):
    pol = write(tmp_path, "pol.json", {"Policy": ADULT})
    req = write(tmp_path, "req.json", age_request(30))
    before = sorted(p.name for p in tmp_path.rglob("*"))
    run(spec_dir, str(req), str(pol), "--trace")
    assert sorted(p.name for p in tmp_path.rglob("*")) == before


ENTITY_REQUEST = """<?xml version="1.0" encoding="UTF-8"?>
<Request xmlns="urn:oasis:names:tc:xacml:4.0:core:schema">
  <RequestEntity Category="urn:oasis:names:tc:acal:1.0:subject-category:access-subject">
    <RequestAttribute AttributeId="urn:example:manager"
                      DataType="urn:oasis:names:tc:acal:1.0:data-type:entity">
      <Value>
        <Attribute AttributeId="urn:example:title"><Value>CTO</Value></Attribute>
      </Value>
    </RequestAttribute>
  </RequestEntity>
</Request>
"""


def test_an_entity_value_in_an_xacml_4_request(spec_dir, tmp_path):
    # Only XACML 4.0 gives an entity value a form; the entity attribute designator (a mandatory
    # object type, Section 11.2.1) reads the attributes inside it (Section 7.20).
    req = tmp_path / "req.xml"
    req.write_text(ENTITY_REQUEST, encoding="utf-8")
    manager = apply("entity-one-and-only", designator("urn:example:manager", data_type="entity"))
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "string-is-in", val("CTO"),
        {"EntityAttributeDesignator": {"AttributeId": "urn:example:title", "Expression": manager}})))
    pol = write(tmp_path, "pol.json", {"Policy": p})
    code, out = run(spec_dir, str(req), str(pol))
    assert out["evaluator"]["inputs"]["request"]["validation"]["state"] != "invalid", out["evaluator"]["inputs"]
    assert code == 0, out
    assert decision_of(out) == "Permit"


# --- An invalid lexical form is invalid syntax in every serialization (Section 8.17.2) --------

_XML_POLICY = """<?xml version="1.0" encoding="UTF-8"?>
<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema" PolicyId="urn:example:p" Version="1"
        CombiningAlgId="urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides">
  <Rule Id="r" Effect="Permit">
    <Condition>
      <Apply FunctionId="urn:oasis:names:tc:acal:1.0:function:{fn}">
        <Value DataType="urn:oasis:names:tc:acal:1.0:data-type:{dt}">{bad}</Value>
        <Value DataType="urn:oasis:names:tc:acal:1.0:data-type:{dt}">{good}</Value>
      </Apply>
    </Condition>
  </Rule>
</Policy>
"""

_YAML_POLICY = """Policy:
  PolicyId: "urn:example:p"
  Version: "1"
  CombiningAlgId: "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"
  CombinerInput:
  - Rule:
      Id: r
      Effect: Permit
      Condition:
        Apply:
          FunctionId: "urn:oasis:names:tc:acal:1.0:function:{fn}"
          Argument:
          - Value:
              DataType: "urn:oasis:names:tc:acal:1.0:data-type:{dt}"
              Value: "{bad}"
          - Value:
              DataType: "urn:oasis:names:tc:acal:1.0:data-type:{dt}"
              Value: "{good}"
"""

BAD_LITERALS = [
    # (function, data type, a form outside the lexical space (Annex C.2.6), a valid form)
    ("double-equal", "double", "Infinity", "1.5"),
    ("double-equal", "double", "1.5.0", "1.5"),
    ("integer-equal", "integer", "1.5", "2"),
    ("integer-equal", "integer", "12a", "2"),
    ("boolean-equal", "boolean", "yes", "true"),
    ("time-equal", "time", "25:00:00", "10:00:00Z"),  # parsed lazily by every reader: a control
]


def _bad_policy(tmp: Path, fmt: str, fn: str, dt_name: str, bad: str, good: str) -> Path:
    if fmt == "xacml":
        path = tmp / "pol.xml"
        path.write_text(_XML_POLICY.format(fn=fn, dt=dt_name, bad=bad, good=good), encoding="utf-8")
    elif fmt == "yacal":
        path = tmp / "pol.yaml"
        path.write_text(_YAML_POLICY.format(fn=fn, dt=dt_name, bad=bad, good=good), encoding="utf-8")
    else:
        p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
            fn, {"Value": {"DataType": dt(dt_name), "Value": bad}},
            {"Value": {"DataType": dt(dt_name), "Value": good}})))
        path = write(tmp, "pol.json", {"Policy": p})
    return path


@pytest.mark.parametrize("fmt", ["jacal", "yacal", "xacml"])
@pytest.mark.parametrize("fn,data_type,bad,good", BAD_LITERALS)
def test_an_invalid_lexical_form_is_invalid_syntax(spec_dir, tmp_path, fmt, fn, data_type, bad, good):
    pol = _bad_policy(tmp_path, fmt, fn, data_type, bad, good)
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol), "--invalid", "indeterminate")
    assert code == 0, out["evaluator"]
    assert decision_of(out) == "Indeterminate"
    assert out["Response"]["Result"][0]["Status"]["StatusCode"]["Value"] == SYNTAX
    assert out["evaluator"]["inputs"]["policy"]["validation"]["state"] == "invalid"
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 1
    assert out["evaluator"]["refused"]["validation"]["state"] == "invalid"


def test_an_invalid_xml_literal_is_invalid_syntax_without_validation(spec_dir, tmp_path):
    # The XML reader finds it even when validation is skipped.
    pol = _bad_policy(tmp_path, "xacml", "double-equal", "double", "Infinity", "1.5")
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol), "--invalid", "indeterminate", "--no-validate")
    assert code == 0
    assert out["Response"]["Result"][0]["Status"]["StatusCode"]["Value"] == SYNTAX


# --- A static data type error is processing-error; a value's wrong form is syntax-error ---------
# Section 8.17.2. A DataType stated on a literal that differs from the type its position expects
# is a disagreement of data types (Section 7.15 rule 3): processing-error. A value written in a
# form its data type does not have (a lexical form outside the type's lexical space, or a JSON or
# YAML form JACAL 5.2.2.1 and YACAL 5.4.4 do not allow there) is invalid syntax: syntax-error.

def _integer_add_policy(tmp: Path, fmt: str, literal_json, literal_xml: str) -> Path:
    if fmt == "xacml":
        path = tmp / "pol.xml"
        path.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema" PolicyId="urn:example:p" '
            'Version="1" CombiningAlgId="urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides">'
            '<Rule Id="r" Effect="Permit"><Condition>'
            '<Apply FunctionId="urn:oasis:names:tc:acal:1.0:function:integer-equal">'
            '<Apply FunctionId="urn:oasis:names:tc:acal:1.0:function:integer-add">'
            f'{literal_xml}<Value>3</Value></Apply><Value>5</Value></Apply>'
            '</Condition></Rule></Policy>\n', encoding="utf-8")
        return path
    p = policy("urn:example:p", "deny-overrides", rule("r", "Permit", apply(
        "integer-equal", apply("integer-add", {"Value": literal_json}, val(3)), val(5))))
    return write(tmp, f"pol.{'json' if fmt == 'jacal' else 'yaml'}", {"Policy": p}, fmt)


STATED_TYPE_DISAGREES = [
    # (JACAL/YACAL literal, XACML 4.0 literal)
    ({"DataType": dt("date"), "Value": "2020-01-01"},
     f'<Value DataType="{dt("date")}">2020-01-01</Value>'),
    ({"DataType": dt("double"), "Value": "2.5"},
     f'<Value DataType="{dt("double")}">2.5</Value>'),
]
XML_ONLY_STATED_TYPE_DISAGREES = [
    f'<Value DataType="{dt("string")}">2</Value>',
    f'<Value DataType="{dt("boolean")}">true</Value>',
]
WRONG_FORM = [
    # (format, JACAL/YACAL literal or XACML 4.0 literal)
    ("jacal", "2"),        # a JSON string where an integer is inherited (JACAL 5.2.2.1 item 5)
    ("yacal", "2"),        # a YAML string there (YACAL 5.4.4)
    ("jacal", {"DataType": dt("integer"), "Value": "2.5"}),  # not an xs:integer lexical form
    ("xacml", f'<Value DataType="{dt("integer")}">2.5</Value>'),
    ("xacml", "<Value>abc</Value>"),
]


def _status(spec_dir, tmp_path, pol: Path) -> tuple[str, list]:
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol), "--invalid", "indeterminate")
    assert code == 0, out["evaluator"]
    assert decision_of(out) == "Indeterminate"
    issues = out["evaluator"]["inputs"]["policy"]["validation"]["issues"]
    return out["Response"]["Result"][0]["Status"]["StatusCode"]["Value"], issues


@pytest.mark.parametrize("fmt", ["jacal", "yacal", "xacml"])
@pytest.mark.parametrize("literal_json,literal_xml", STATED_TYPE_DISAGREES)
def test_a_stated_data_type_that_disagrees_is_processing_error(spec_dir, tmp_path, fmt,
                                                                literal_json, literal_xml):
    pol = _integer_add_policy(tmp_path, fmt, literal_json, literal_xml)
    code, issues = _status(spec_dir, tmp_path, pol)
    assert code == PROCESSING, issues


@pytest.mark.parametrize("literal_xml", XML_ONLY_STATED_TYPE_DISAGREES)
def test_a_stated_string_or_boolean_that_disagrees_is_processing_error_in_xml(spec_dir, tmp_path,
                                                                               literal_xml):
    pol = _integer_add_policy(tmp_path, "xacml", None, literal_xml)
    code, issues = _status(spec_dir, tmp_path, pol)
    assert code == PROCESSING, issues


@pytest.mark.parametrize("fmt,literal", WRONG_FORM)
def test_a_value_in_the_wrong_form_is_syntax_error(spec_dir, tmp_path, fmt, literal):
    pol = (_integer_add_policy(tmp_path, fmt, None, literal) if fmt == "xacml"
           else _integer_add_policy(tmp_path, fmt, literal, ""))
    code, issues = _status(spec_dir, tmp_path, pol)
    assert code == SYNTAX, issues


def test_another_unicode_version_is_a_tool_error(spec_dir, tmp_path, monkeypatch):
    # Reading R26: every Unicode property comes from one version (Core 8.1.2); a Python whose
    # unicodedata differs from the block table's version cannot evaluate.
    import acal_pdp.config
    monkeypatch.setattr(acal_pdp.config, "UNICODE_VERSION", "16.0.0")
    pol = write(tmp_path, "pol.json", {"Policy": ADULT})
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 2
    assert out["Response"] is None
    assert "Unicode block table is version 16.0.0" in out["evaluator"]["error"]


def test_evaluate_refuses_another_unicode_version(monkeypatch):
    import acal_pdp.config
    from acal_pdp.config import Config
    from acal_pdp.expressions import Bundle
    from acal_pdp.pdp import evaluate
    monkeypatch.setattr(acal_pdp.config, "UNICODE_VERSION", "16.0.0")
    with pytest.raises(RuntimeError, match="one Unicode version"):
        evaluate(request(), Bundle(policies=[ADULT]), Config())


def test_nesting_beyond_what_the_evaluator_can_follow_refuses_the_input(spec_dir, tmp_path):
    # Annex C.2.6: an input acceptance limit, exit 1. Python 3.15's JSON parser reads this depth,
    # where earlier versions stopped; either way the input is refused, never a traceback.
    body = "[" * 20000 + "]" * 20000
    req = tmp_path / "req.json"
    req.write_text('{"Request": {"RequestEntity": [{"Category": "urn:example:c", '
                   '"Content": {"MediaType": "application/json", "Body": ' + body + '}}]}}',
                   encoding="utf-8")
    pol = write(tmp_path, "pol.json", {"Policy": ADULT})
    code, out = run(spec_dir, str(req), str(pol))
    assert code == 1, out
    assert out["Response"] is None
    assert out["evaluator"]["refused"]["file"].endswith("req.json")


@pytest.mark.parametrize("validate", [True, False], ids=["validating", "no-validate"])
def test_a_repeated_name_refuses_the_input_even_without_validation(spec_dir, tmp_path, validate):
    # JACAL 5.2: a JSON processor SHALL reject an object that repeats a name. Without it, the
    # last member would decide: here a rule that says Permit, then Deny.
    pol = tmp_path / "pol.json"
    pol.write_text(
        '{"Policy": {"PolicyId": "urn:example:p", "Version": "1", "CombiningAlgId": '
        '"urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides", "CombinerInput": '
        '[{"Rule": {"Id": "r", "Effect": "Permit", "Effect": "Deny"}}]}}', encoding="utf-8")
    req = write(tmp_path, "req.json", age_request(30))
    code, out = run(spec_dir, str(req), str(pol), *([] if validate else ["--no-validate"]))
    assert code == 1, out
    assert out["Response"] is None
    assert out["evaluator"]["refused"]["file"].endswith("pol.json")
    if not validate:
        assert "repeats the name 'Effect'" in out["evaluator"]["refused"]["reason"]
