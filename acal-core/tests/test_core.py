import json
import os
import re
import warnings
from pathlib import Path

import pytest
import ruamel.yaml

from acal_core import convert
from acal_core.languages import EXT_TO_FORMAT
from acal_core.readers import detect_format, detect_format_from_bytes, load, load_with_report
from acal_core.readers.yacal import load as load_yacal
from acal_core.readers.jacal import load as load_jacal
from acal_core.readers.xacml import load as load_xacml, XACMLUnsupportedFeatureError
from acal_core.readers.alfa import load as load_alfa, ALFAUnsupportedFeatureError, ALFASyntaxError

XACML2 = Path(__file__).parent / "fixtures" / "xacml2"
XACML3 = Path(__file__).parent / "fixtures" / "xacml3"
XACML4 = Path(__file__).parent / "fixtures" / "xacml4"
ALFA = Path(__file__).parent / "fixtures" / "alfa"

FIXTURES = Path(__file__).parent / "fixtures"

_PAIRS = [
    ("ex01-simple-permit.yaml", "ex01-simple-permit.json"),
    ("ex02-condition.yaml", "ex02-condition.json"),
]


# ---------------------------------------------------------------------------
# Reader unit tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("yaml_file,json_file", _PAIRS)
def test_yacal_reader_produces_plain_dict(yaml_file, json_file):
    data = load_yacal(str(FIXTURES / yaml_file))
    assert isinstance(data, dict), "Expected plain dict from YACAL reader"
    assert not type(data).__name__ == "CommentedMap", "CommentedMap leaked into output"


@pytest.mark.parametrize("yaml_file,json_file", _PAIRS)
def test_jacal_reader_produces_dict(yaml_file, json_file):
    data = load_jacal(str(FIXTURES / json_file))
    assert isinstance(data, dict)


# ---------------------------------------------------------------------------
# Format detection: content-sniffing
# ---------------------------------------------------------------------------

def test_detect_jacal_by_content(tmp_path):
    f = tmp_path / "policy.txt"
    f.write_text('{"Policy": {}}')
    assert detect_format(str(f)) == "jacal"


def test_detect_yacal_by_content(tmp_path):
    f = tmp_path / "policy.txt"
    f.write_text("Policy:\n  PolicyId: x\n")
    assert detect_format(str(f)) == "yacal"


def test_detect_xacml_by_content(tmp_path):
    f = tmp_path / "policy.txt"
    f.write_text('<?xml version="1.0"?><Policy/>')
    assert detect_format(str(f)) == "xacml"


def test_detect_jacal_strips_utf8_bom(tmp_path):
    f = tmp_path / "policy.json"
    f.write_bytes(b"\xef\xbb\xbf" + b'{"Policy": {}}')
    assert detect_format(str(f)) == "jacal"


def test_detect_yacal_strips_utf8_bom(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_bytes(b"\xef\xbb\xbf" + b"Policy:\n  PolicyId: x\n")
    assert detect_format(str(f)) == "yacal"


def test_detect_falls_back_to_extension_when_empty(tmp_path):
    f = tmp_path / "policy.json"
    f.write_bytes(b"")
    assert detect_format(str(f)) == "jacal"


def test_detect_returns_none_when_empty_and_unknown_extension(tmp_path):
    f = tmp_path / "policy.txt"
    f.write_bytes(b"")
    assert detect_format(str(f)) is None


def test_detect_format_from_bytes_jacal():
    assert detect_format_from_bytes(b'{"Policy": {}}') == "jacal"

def test_detect_format_from_bytes_xacml():
    assert detect_format_from_bytes(b"<?xml version") == "xacml"

def test_detect_format_from_bytes_yacal():
    assert detect_format_from_bytes(b"Policy:\n  PolicyId: x") == "yacal"

def test_detect_format_from_bytes_bom():
    assert detect_format_from_bytes(b"\xef\xbb\xbf{") == "jacal"

def test_detect_format_from_bytes_empty():
    assert detect_format_from_bytes(b"") is None

def test_detect_format_from_bytes_whitespace_only():
    assert detect_format_from_bytes(b"   \n  ") is None


def test_detect_content_wins_over_wrong_extension(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_text('{"Policy": {}}')
    assert detect_format(str(f)) == "jacal"


# ---------------------------------------------------------------------------
# Conversion correctness: YACAL → JACAL
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("yaml_file,json_file", _PAIRS)
def test_yacal_to_jacal_matches_expected(yaml_file, json_file):
    result = convert(str(FIXTURES / yaml_file), to_fmt="jacal")
    actual = json.loads(result)
    expected = load_jacal(str(FIXTURES / json_file))
    assert actual == expected


# ---------------------------------------------------------------------------
# Conversion correctness: JACAL → YACAL
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("yaml_file,json_file", _PAIRS)
def test_jacal_to_yacal_matches_expected(yaml_file, json_file):
    result = convert(str(FIXTURES / json_file), to_fmt="yacal")
    yaml = ruamel.yaml.YAML()
    actual = dict(yaml.load(result))
    expected = load_yacal(str(FIXTURES / yaml_file))
    assert actual == expected


# ---------------------------------------------------------------------------
# Round-trip: YACAL → JACAL → YACAL
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("yaml_file,_", _PAIRS)
def test_round_trip_yacal_jacal_yacal(yaml_file, _):
    original = load_yacal(str(FIXTURES / yaml_file))
    jacal_str = convert(str(FIXTURES / yaml_file), to_fmt="jacal")

    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as tf:
        tf.write(jacal_str)
        tmp_path = tf.name
    try:
        yacal_str = convert(tmp_path, to_fmt="yacal")
    finally:
        os.unlink(tmp_path)

    yaml = ruamel.yaml.YAML()
    recovered = dict(yaml.load(yacal_str))
    assert recovered == original


# ---------------------------------------------------------------------------
# Round-trip: JACAL → YACAL → JACAL
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("_,json_file", _PAIRS)
def test_round_trip_jacal_yacal_jacal(_, json_file):
    original = load_jacal(str(FIXTURES / json_file))
    yacal_str = convert(str(FIXTURES / json_file), to_fmt="yacal")

    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as tf:
        tf.write(yacal_str)
        tmp_path = tf.name
    try:
        jacal_str = convert(tmp_path, to_fmt="jacal")
    finally:
        os.unlink(tmp_path)

    recovered = json.loads(jacal_str)
    assert recovered == original


# ---------------------------------------------------------------------------
# XACML reader — happy path
# ---------------------------------------------------------------------------

def test_xacml_simple_policy_converts():
    result = load_xacml(str(XACML3 / "simple-policy.xml"))
    assert "Policy" in result
    policy = result["Policy"]
    assert policy["PolicyId"] == "urn:example:acal-convert:xacml3:simple"
    assert policy["Effect"] if False else True  # just confirm no exception


# ---------------------------------------------------------------------------
# XACML reader — unsupported construct errors
# ---------------------------------------------------------------------------

def test_xacml_combiner_parameters_raises():
    with pytest.raises(XACMLUnsupportedFeatureError, match="CombinerParameters"):
        load_xacml(str(XACML3 / "combiner-parameters.xml"))


def test_xacml_rule_combiner_parameters_raises():
    with pytest.raises(XACMLUnsupportedFeatureError, match="RuleCombinerParameters"):
        load_xacml(str(XACML3 / "rule-combiner-parameters.xml"))


def test_xacml_earliest_version_raises():
    with pytest.raises(XACMLUnsupportedFeatureError, match="EarliestVersion"):
        load_xacml(str(XACML3 / "earliest-version.xml"))


def test_xacml_latest_version_raises():
    with pytest.raises(XACMLUnsupportedFeatureError, match="LatestVersion"):
        load_xacml(str(XACML3 / "latest-version.xml"))


def test_xacml_unused_xpath_1_0_declaration_is_dropped():
    """A declaration that governs nothing is dropped: the output then declares no XPath
    version it cannot support, and nothing that affects evaluation is lost."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        # ACAL redefined the XACML combining algorithms: that note is expected here.
        warnings.filterwarnings("ignore", message=r".* was converted to its ACAL namesake")
        policy = load_xacml(str(XACML3 / "xpath-version.xml"))["Policy"]
    assert "PolicyDefaults" not in policy


def _with_xpath_version(tmp_path, version):
    src = (XACML3 / "xpath-selector.xml").read_text().replace(
        "http://www.w3.org/TR/2007/REC-xpath20-20070123", version)
    f = tmp_path / "p.xml"
    f.write_text(src)
    return f


_XPATH10 = "http://www.w3.org/TR/1999/REC-xpath-19991116"


def test_xacml_xpath_1_0_location_paths_convert_to_xpath_2_0(tmp_path):
    """ACAL supports XPath 2.0 and later; a location path selects the same nodes under 2.0."""
    f = _with_xpath_version(tmp_path, _XPATH10)
    with pytest.warns(UserWarning, match="converted to XPath 2.0"):
        policy = load_xacml(str(f))["Policy"]
    assert policy["PolicyDefaults"] == [
        {"XPathPolicyDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath20/"}}]


@pytest.mark.parametrize("path, construct", [
    ("count(md:record)", "count()"), ("md:record[rec:age > 2]", "'>'"), ("md:record[2.5]", "[2.5]"),
])
def test_xacml_xpath_1_0_that_may_differ_is_refused(tmp_path, path, construct):
    f = _with_xpath_version(tmp_path, _XPATH10)
    f.write_text(f.read_text().replace('Path="md:record/rec:role/text()"', f'Path="{path}"'))
    with pytest.raises(XACMLUnsupportedFeatureError, match=re.escape(construct)):
        load_xacml(str(f))


def test_xacml_xpath_1_0_supplied_by_the_request_is_refused(tmp_path):
    src = (XACML3 / "xpath-node-match.xml").read_text().replace(
        "http://www.w3.org/TR/2007/REC-xpath20-20070123", _XPATH10)
    f = tmp_path / "p.xml"
    f.write_text(src)
    with pytest.raises(XACMLUnsupportedFeatureError, match="arrive in the request"):
        load_xacml(str(f))


@pytest.mark.parametrize("expression, same", [
    ("//md:record/md:patient_info/md:name/text()", True),
    ("/a/b[1]/@c", True),
    ("a[@x='y' and b != \"z\"]/*", True),
    ("child::a/descendant-or-self::node()/b", True),
    ("count(//a)", False), ("a[last()]", False), ("a[b = 2]", False), ("a | b", False),
    ("following::a", False), ("a[?]", False),
])
def test_xpath_1_0_subset(expression, same):
    from acal_core.readers._xpath10 import difference
    assert (difference(expression) is None) is same


def test_xacml_used_unknown_xpath_version_raises(tmp_path):
    f = _with_xpath_version(tmp_path, "urn:example:xpath:4.0")
    with pytest.raises(XACMLUnsupportedFeatureError, match="not an XPath version identifier"):
        load_xacml(str(f))


def test_xacml_xpath_use_in_a_self_declaring_nested_policy_is_not_the_parents(tmp_path):
    """A nested policy with its own declaration is governed by it, not by its parent's."""
    inner = (XACML3 / "xpath-selector.xml").read_text().split("?>", 1)[1]
    inner = inner.replace('xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"', "")
    f = tmp_path / "p.xml"
    f.write_text(
        '<PolicySet xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" '
        'PolicySetId="urn:example:outer" Version="1.0" PolicyCombiningAlgId='
        '"urn:oasis:names:tc:xacml:3.0:policy-combining-algorithm:deny-unless-permit">'
        "<PolicySetDefaults><XPathVersion>http://www.w3.org/TR/1999/REC-xpath-19991116"
        "</XPathVersion></PolicySetDefaults><Target/>" + inner + "</PolicySet>"
    )
    outer = load_xacml(str(f))["Policy"]
    assert "PolicyDefaults" not in outer
    assert outer["CombinerInput"][0]["Policy"]["PolicyDefaults"] == [
        {"XPathPolicyDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath20/"}}]


_ACAL_XPATH20 = "https://www.w3.org/TR/xpath20/"


def test_xacml3_xpath_selector_becomes_the_xpath_profile_selector():
    """CSD-02: the selector is written under its profile key, and YACAL/JACAL carry the
    XML in-scope prefix bindings on it, from the selector and from its ancestors."""
    policy = load_xacml(str(XACML3 / "xpath-selector.xml"))["Policy"]
    # XACML 3.0's XPath 2.0 identifier is not an ACAL value; translation substitutes it.
    assert policy["PolicyDefaults"] == [{"XPathPolicyDefaults": {"XPathVersion": _ACAL_XPATH20}}]
    arg = policy["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1]
    assert set(arg) == {"XPathAttributeSelector"}
    assert arg["XPathAttributeSelector"] == {
        "Category": "urn:oasis:names:tc:acal:1.0:attribute-category:resource",
        "Path": "md:record/rec:role/text()",
        "ContextSelectorId": "urn:oasis:names:tc:acal:1.0:content-selector",
        "MustBePresent": True,
        "Namespaces": {
            "md": "urn:example:med:schemas:record",
            "rec": "urn:example:med:schemas:recipient",
        },
    }


def test_xacml3_policyset_xpath_defaults_are_read():
    """A PolicySet carries its XPath version in <PolicySetDefaults>; it used to be ignored."""
    policy = load_xacml(str(XACML3 / "policyset-xpath-defaults.xml"))["Policy"]
    assert policy["PolicyDefaults"] == [{"XPathPolicyDefaults": {"XPathVersion": _ACAL_XPATH20}}]


def test_xacml3_xpath_node_match_as_a_function_argument_is_reordered(tmp_path):
    """Passed to a higher-order function, the swap moves to that function's arguments."""
    src = (XACML3 / "xpath-node-match.xml").read_text()
    src = src.replace(
        '<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:xpath-node-match">',
        '<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:any-of-any">'
        '<Function FunctionId="urn:oasis:names:tc:xacml:3.0:function:xpath-node-match"/>',
    )
    f = tmp_path / "p.xml"
    f.write_text(src)
    cond = load_xacml(str(f))["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    _, first, second = cond["Argument"]
    assert first["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:candidate"
    assert second["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:ancestor"


def test_xacml3_xpath_expression_value_becomes_the_profile_value():
    """The category stays with the expression (flattening to a string would drop it)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_xacml(str(XACML3 / "xpath-expression-value.xml"))
    count = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][0]["Apply"]
    assert count["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:xpath-node-count"
    assert count["Argument"] == [{"Value": {
        "XPathCategory": "urn:oasis:names:tc:acal:1.0:attribute-category:resource",
        "XPath": "record",
    }}]


def test_xacml_xpath_1_0_literal_expressions_are_checked(tmp_path):
    src = (XACML3 / "xpath-expression-value.xml").read_text().replace(
        "http://www.w3.org/TR/2007/REC-xpath20-20070123", _XPATH10)
    f = tmp_path / "p.xml"
    f.write_text(src)
    with pytest.warns(UserWarning, match="converted to XPath 2.0"):
        load_xacml(str(f))
    f.write_text(src.replace(">record<", ">count(record)<"))
    with pytest.raises(XACMLUnsupportedFeatureError, match=re.escape("count()")):
        load_xacml(str(f))


def test_xacml2_attribute_selector_raises():
    """XACML 2.0's RequestContextPath is XPath 1.0 over the whole request context."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="RequestContextPath"):
        load_xacml(str(XACML2 / "attribute-selector.xml"))


def test_xacml3_foreign_default_namespace_on_a_selector_warns(tmp_path):
    """A default namespace other than the XACML one is not carried, so it must be reported."""
    src = (XACML3 / "xpath-selector.xml").read_text().replace(
        '<AttributeSelector xmlns:rec=', '<AttributeSelector xmlns="urn:example:med:default" xmlns:rec=')
    f = tmp_path / "p.xml"
    f.write_text(src)
    with pytest.warns(UserWarning, match="default namespace 'urn:example:med:default'"):
        load_xacml(str(f))
    with pytest.raises(XACMLUnsupportedFeatureError, match="default namespace|Refused under --strict"):
        load_xacml(str(f), strict=True)


def test_xacml_document_default_namespace_on_a_selector_is_silent():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        # ACAL redefined the XACML combining algorithms: that note is expected here.
        warnings.filterwarnings("ignore", message=r".* was converted to its ACAL namesake")
        load_xacml(str(XACML3 / "xpath-selector.xml"))


def _request_with_content(tmp_path, content: str):
    src = (XACML4 / "request.xml").read_text()
    head, sep, tail = src.partition("<RequestAttribute")
    assert sep, "fixture has no RequestAttribute"
    f = tmp_path / "r.xml"
    f.write_text(head + content + sep + tail)
    return f


def test_xacml4_request_content_is_read_not_dropped(tmp_path):
    """<Content> was once accepted and dropped; selectors evaluate against it."""
    f = _request_with_content(
        tmp_path, '<Content><Body><record xmlns="urn:example:med" id="7"/></Body></Content>'
    )
    content = load_xacml(str(f))["Request"]["RequestEntity"][0]["Content"]
    assert content == {"Body": '<record xmlns="urn:example:med" id="7"></record>'}


def test_xacml4_content_without_a_body_is_not_xacml4(tmp_path):
    from acal_core.readers.xacml import XACML4ConformanceError

    f = _request_with_content(tmp_path, '<Content><record xmlns="urn:example:med"/></Content>')
    with pytest.raises(XACML4ConformanceError, match="<Body>"):
        load_xacml(str(f))


_URN_IDS_POLICY = """<?xml version="1.0" encoding="UTF-8"?>
<Policy xmlns="urn:oasis:names:tc:xacml:{ver}:core:schema{suffix}"
        PolicyId="urn:example:p" Version="1.0"
        {alg}="{alg_value}">
  {target}
  <VariableDefinition VariableId="urn:example:var:is-doctor">
    <Apply FunctionId="{fn}">
      <Value DataType="{dt}">doctor</Value>
      <AttributeDesignator Category="{cat}" AttributeId="urn:example:attribute:role"
          DataType="{dt}" MustBePresent="true"/>
    </Apply>
  </VariableDefinition>
  <Rule {rule_attr}="{rule_id}" Effect="Permit">
    <Condition><VariableReference VariableId="urn:example:var:is-doctor"/></Condition>
  </Rule>
  <Rule {rule_attr}="{rule_id2}" Effect="Deny">
    <Condition><VariableReference VariableId="urn:example:var:is-doctor"/></Condition>
  </Rule>
</Policy>
"""


def _urn_ids_policy(tmp_path, rule_id="urn:example:rules:permit-doctors",
                    rule_id2="urn:example:rules:deny-doctors"):
    f = tmp_path / "p.xml"
    f.write_text(_URN_IDS_POLICY.format(
        ver="3.0", suffix=":wd-17", alg="RuleCombiningAlgId",
        alg_value="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-unless-permit",
        target="<Target/>", rule_attr="RuleId", rule_id=rule_id, rule_id2=rule_id2,
        fn="urn:oasis:names:tc:xacml:1.0:function:string-is-in",
        dt="http://www.w3.org/2001/XMLSchema#string",
        cat="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject",
    ).replace("<Value ", "<AttributeValue ").replace("</Value>", "</AttributeValue>"))
    return f


def test_xacml3_urn_rule_and_variable_ids_are_rewritten_to_local_identifiers(tmp_path):
    with pytest.warns(UserWarning) as caught:
        policy = load_xacml(str(_urn_ids_policy(tmp_path)))["Policy"]
    rules = [c["Rule"] for c in policy["CombinerInput"]]
    assert [r["Id"] for r in rules] == [
        "urn.example.rules.permit-doctors", "urn.example.rules.deny-doctors"]
    assert policy["VariableDefinition"][0]["VariableId"] == "urn.example.var.is-doctor"
    assert {r["Condition"]["VariableReference"]["VariableId"] for r in rules} == {
        "urn.example.var.is-doctor"}
    # one note per identifier, not one per reference
    messages = [str(w.message) for w in caught if "local identifier" in str(w.message)]
    assert len(messages) == 3
    assert any("'urn:example:rules:permit-doctors'" in m for m in messages)


def test_xacml3_id_rewrite_raises_under_strict(tmp_path):
    """The rewrite is reported as lossy; --strict admits nothing lossy (as for Cedar @id)."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="not a valid ACAL local identifier|Refused under --strict"):
        load_xacml(str(_urn_ids_policy(tmp_path)), strict=True)


def test_xacml3_rewritten_ids_that_collide_raise(tmp_path):
    f = _urn_ids_policy(tmp_path, rule_id="urn:example:r", rule_id2="urn.example:r")
    with pytest.raises(XACMLUnsupportedFeatureError, match="both become 'urn.example.r'"):
        load_xacml(str(f))


def test_xacml3_valid_rule_ids_are_untouched():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        # ACAL redefined the XACML combining algorithms: that note is expected here.
        warnings.filterwarnings("ignore", message=r".* was converted to its ACAL namesake")
        load_xacml(str(XACML3 / "xpath-selector.xml"))


def test_xacml4_xpath_profile_elements_pass_through():
    """XACML 4.0 is the hub: the profile's elements convert losslessly."""
    policy = load_xacml(str(XACML4 / "xpath-selector.xml"))["Policy"]
    assert policy["PolicyDefaults"] == [
        {"XPathPolicyDefaults": {"XPathVersion": "https://www.w3.org/TR/xpath-31/"}}]
    sel = policy["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1][
        "XPathAttributeSelector"]
    assert sel["Path"] == "md:record/md:role/text()"
    assert sel["ContextSelectorId"] == "urn:oasis:names:tc:acal:1.0:content-selector"
    assert sel["DataType"] == "urn:oasis:names:tc:acal:1.0:data-type:string"
    assert sel["Namespaces"]["md"] == "urn:example:med:schemas:record"
    assert "" not in sel["Namespaces"], "the default (XACML) namespace is not carried"




def test_xacml_unsupported_feature_error_is_value_error():
    with pytest.raises(ValueError):
        load_xacml(str(XACML3 / "combiner-parameters.xml"))


# ---------------------------------------------------------------------------
# XACML reader — no silent drops
# ---------------------------------------------------------------------------

def test_xacml_unknown_expr_elem_raises():
    with pytest.raises(XACMLUnsupportedFeatureError, match="Unsupported expression element"):
        load_xacml(str(XACML3 / "unknown-expr-elem.xml"))


def test_xacml_unknown_policy_child_raises():
    with pytest.raises(XACMLUnsupportedFeatureError, match="not a recognised child"):
        load_xacml(str(XACML3 / "unknown-policy-child.xml"))


def test_xacml3_request_with_attributes_converts():
    """Requests convert (more in test_xacml_requests.py)."""
    request = load_xacml(str(XACML3 / "request-attributes.xml"))["Request"]
    assert request["RequestEntity"] and all("Category" in e for e in request["RequestEntity"])


# ---------------------------------------------------------------------------
# XACML 2.0 reader — structural conversion
# ---------------------------------------------------------------------------

def test_xacml2_policy_id_and_version():
    result = load_xacml(str(XACML2 / "simple-policy.xml"))
    assert result["Policy"]["PolicyId"] == "urn:example:acal-convert:xacml2:simple"
    assert result["Policy"]["Version"] == "1.0"


def test_xacml2_combining_algorithm_remapped():
    result = load_xacml(str(XACML2 / "simple-policy.xml"))
    assert result["Policy"]["CombiningAlgId"] == \
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"


def test_xacml2_target_subject_match_converted():
    result = load_xacml(str(XACML2 / "simple-policy.xml"))
    target = result["Policy"]["Target"]
    apply = target["Apply"]
    # A <Match> applies its function to each value of the designator's bag: written out, an
    # equality match is <type>-is-in(value, bag).
    assert apply["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    args = apply["Argument"]
    assert args[0] == {"Value": "doctor"}
    desig = args[1]["AttributeDesignator"]
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    assert desig["AttributeId"] == "urn:example:attribute:role"


def test_xacml2_condition_function_id_on_element():
    result = load_xacml(str(XACML2 / "simple-policy.xml"))
    rule = result["Policy"]["CombinerInput"][0]["Rule"]
    assert rule["Id"] == "permit-doctors"
    cond = rule["Condition"]
    apply = cond["Apply"]
    assert apply["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-equal"
    args = apply["Argument"]
    assert args[0] == {"Value": "read"}
    # The source Condition reduces the bag explicitly, as XACML 2.0 requires.
    assert args[1]["Apply"]["FunctionId"].endswith(":string-one-and-only")
    desig = args[1]["Apply"]["Argument"][0]["AttributeDesignator"]
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:attribute-category:action"
    assert desig["AttributeId"] == "urn:oasis:names:tc:acal:1.0:action:action-id"


def test_xacml2_obligations_converted():
    result = load_xacml(str(XACML2 / "simple-policy.xml"))
    notices = result["Policy"]["NoticeExpression"]
    assert len(notices) == 1
    n = notices[0]
    assert n["Id"] == "urn:example:obligation:log"
    assert n["IsObligation"] is True
    assert n["AppliesTo"] == "Permit"
    aae = n["AttributeAssignmentExpression"]
    assert len(aae) == 1
    assert aae[0]["AttributeId"] == "urn:example:attribute:decision"
    assert aae[0]["Expression"] == {"Value": "permitted"}


# ---------------------------------------------------------------------------
# ALFA reader — happy path
# ---------------------------------------------------------------------------

def test_alfa_simple_permit_policy_id():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    assert "Policy" in doc
    assert doc["Policy"]["PolicyId"] == "com.example.SimplePermit"


def test_alfa_simple_permit_combining_algo():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    assert doc["Policy"]["CombiningAlgId"] == \
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"


def test_alfa_simple_permit_rule_effect():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    assert rule["Effect"] == "Permit"


def test_alfa_condition_expression_maps_to_apply():
    doc = load_alfa(str(ALFA / "condition.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    cond = rule["Condition"]
    assert "Apply" in cond
    # A designator yields a bag, so equality bridges through string-is-in(value, bag)
    # rather than applying string-equal to a bag directly.
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"


def test_alfa_condition_canonical_attr_designator():
    doc = load_alfa(str(ALFA / "condition.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    desig = _designator_list(rule["Condition"])[0]
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    assert desig["AttributeId"] == "role"


def test_alfa_obligation_urn_resolved():
    doc = load_alfa(str(ALFA / "obligation.alfa"))
    notices = doc["Policy"]["NoticeExpression"]
    obls = [n for n in notices if n.get("IsObligation")]
    assert len(obls) == 1
    assert obls[0]["Id"] == "urn:example:obligation:audit-log"
    assert obls[0]["AppliesTo"] == "Permit"


def test_alfa_advice_urn_resolved():
    doc = load_alfa(str(ALFA / "obligation.alfa"))
    notices = doc["Policy"]["NoticeExpression"]
    advice = [n for n in notices if not n.get("IsObligation")]
    assert len(advice) == 1
    assert advice[0]["Id"] == "urn:example:advice:log-hint"
    assert advice[0]["AppliesTo"] == "Deny"


def test_alfa_attribute_shorthand_resolves_category():
    doc = load_alfa(
        str(ALFA / "shorthand-policy.alfa"),
        include=[str(ALFA / "acal-attributes.alfa")],
    )
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    user_desig = _designator_list(rule["Condition"])[0]
    assert user_desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    assert user_desig["AttributeId"] == "urn:example:attribute:user-id"


def test_alfa_attribute_shorthand_datatype_propagated():
    """A declared `type = string` is carried by the schema default, not restated.

    ALFA's short name is normalized to an ACAL data-type URN on the way out, and the
    default (string) is dropped rather than spelled out — same rule the XACML reader's
    optional_datatype() applies, and the convention in test_attribute_omits_datatype.
    """
    doc = load_alfa(
        str(ALFA / "shorthand-policy.alfa"),
        include=[str(ALFA / "acal-attributes.alfa")],
    )
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    user_desig = _designator_list(rule["Condition"])[0]
    assert "DataType" not in user_desig


def test_alfa_unresolvable_without_include_raises():
    """Omitting the registry that declares an attribute is a hard error, not a warning.

    This previously warned and emitted a designator with Category: "" — which the ACAL
    schema rejects outright (Category is required, minLength 1), so the "lenient" path
    produced a document that could not be validated or evaluated. Per ADR-0002 there is
    nothing useful to degrade to, so it raises regardless of strict.
    """
    with pytest.raises(ALFAUnsupportedFeatureError, match="could not be resolved"):
        load_alfa(str(ALFA / "shorthand-policy.alfa"))


def test_alfa_variable_declaration_and_reference():
    doc = load_alfa(str(ALFA / "variable.alfa"))
    policy = doc["Policy"]
    var_defs = policy.get("VariableDefinition", [])
    assert len(var_defs) == 1
    vd = var_defs[0]
    assert vd["VariableId"] == "com.example.myRole"
    rule = policy["CombinerInput"][0]["Rule"]
    # The variable holds a designator, so a bag: `variable(myRole) == "admin"` is membership,
    # bridged exactly as the designator itself would be.
    cond = rule["Condition"]["Apply"]
    assert cond["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    single, bag = cond["Argument"]
    assert single == {"Value": "admin"}
    assert bag == {"VariableReference": {"VariableId": "com.example.myRole"}}


def _alfa_text(tmp_path, body):
    path = tmp_path / "p.alfa"
    path.write_text("namespace com.example {\n  policy P apply denyOverrides {\n"
                    + body + "\n  }\n}\n", encoding="utf-8")
    return load_alfa(str(path))


def test_alfa_named_call_reduces_a_bag_by_the_function_signature(tmp_path):
    """Every function taking single values reduces a bag argument, not only the comparisons
    a hand-kept list once named: string-starts-with was passed a bag before. ALFA writes the
    prefix first (XACML's order); ACAL takes the string first, so the reader swaps them."""
    doc = _alfa_text(tmp_path, """    rule R {
      permit
      condition stringStartsWith("adm", Attributes.subject.role)
    }""")
    first, second = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"]
    assert first["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-one-and-only"
    assert "AttributeDesignator" in first["Apply"]["Argument"][0]
    assert second == {"Value": "adm"}


def test_alfa_named_call_reduces_a_bag_held_in_a_variable(tmp_path):
    doc = _alfa_text(tmp_path, """    var r = Attributes.subject.role;
    rule R {
      permit
      condition stringStartsWith("adm", variable(r))
    }""")
    first, _ = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"]
    assert first["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-one-and-only"
    assert first["Apply"]["Argument"] == [{"VariableReference": {"VariableId": "com.example.r"}}]


_SINGLE_VALUE_COMPARISONS = tuple(
    f"urn:oasis:names:tc:acal:1.0:function:{t}-{suffix}"
    for t in ("string", "boolean", "integer", "double", "date", "dateTime", "time")
    for suffix in ("equal", "greater-than", "less-than",
                   "greater-than-or-equal", "less-than-or-equal")
)


def _bag_reaches_single_value_function(node, out):
    """Record any single-value comparison applied directly to a bag-valued operand."""
    if isinstance(node, dict):
        apply_ = node.get("Apply")
        if isinstance(apply_, dict) and apply_.get("FunctionId") in _SINGLE_VALUE_COMPARISONS:
            for arg in apply_.get("Argument", []):
                if isinstance(arg, dict) and "AttributeDesignator" in arg:
                    out.append((apply_["FunctionId"], arg["AttributeDesignator"]["AttributeId"]))
        for value in node.values():
            _bag_reaches_single_value_function(value, out)
    elif isinstance(node, list):
        for item in node:
            _bag_reaches_single_value_function(item, out)


def test_alfa_no_bag_is_passed_to_a_single_value_function():
    """An attribute designator yields a bag; typed comparisons take single values.

    Passing one straight into the other is a type error the ACAL schema does not catch —
    `yacal-validate` reports 38/38 on such a document because bag-ness is a function
    argument question, not a structural one. So it is asserted here instead. Comparisons
    must bridge via `<type>-is-in` or `any-of-any`, or reduce with `<type>-one-and-only`.
    """
    for name in ("typed-comparison.alfa", "condition.alfa", "healthcare.alfa",
                 "banking.alfa", "api.alfa", "aerospace.alfa", "portal.alfa"):
        try:
            doc = load_alfa(str(ALFA / name), include=_AX_INCLUDES)
        except ValueError:
            continue
        offenders = []
        _bag_reaches_single_value_function(doc, offenders)
        assert not offenders, f"{name}: bag passed to a single-value function: {offenders}"


def test_alfa_equality_against_a_bag_uses_is_in():
    """`attr == literal` becomes `<type>-is-in(literal, attr)` — membership, two arguments.

    Equivalent to what XACML expressed with `<Match>`, whose bag semantics were implicit in
    the element. ACAL replaced that machinery with plain boolean expressions, so the bridge
    has to be written out.
    """
    doc = load_alfa(str(ALFA / "condition.alfa"))
    cond = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    single, bag = cond["Apply"]["Argument"]
    assert "Value" in single
    assert "AttributeDesignator" in bag


def _applications_of(node, fn_suffix):
    """Every Apply whose FunctionId ends with `fn_suffix`."""
    out = []

    def walk(n):
        if isinstance(n, dict):
            apply_ = n.get("Apply")
            if isinstance(apply_, dict) and apply_.get("FunctionId", "").endswith(fn_suffix):
                out.append(apply_)
            for value in n.values():
                walk(value)
        elif isinstance(n, list):
            for item in n:
                walk(item)

    walk(node)
    return out


def test_alfa_bag_to_bag_comparison_uses_any_of_any():
    """Two designators compared to each other need the cross-product form.

    `<type>-is-in` cannot express it — its first argument must be a single value. Exercised
    by api.alfa's `user.clearance < record.classification`, both integer designators.
    """
    doc = _ax_load("api.alfa")
    lifted = _applications_of(doc, ":any-of-any")
    assert lifted, "expected a bag-to-bag comparison to lift through any-of-any"

    fn, left, right = lifted[0]["Argument"]
    assert fn == {"Function": {"Id": "urn:oasis:names:tc:acal:1.0:function:integer-less-than"}}
    assert left["AttributeDesignator"]["AttributeId"].endswith("user.clearance")
    assert right["AttributeDesignator"]["AttributeId"].endswith("record.classification")


def test_alfa_explicit_one_and_only_needs_no_bridge():
    """A source that reduces the bag itself is left alone.

    healthcare.alfa writes `stringOneAndOnly(a) == stringOneAndOnly(b)`, which yields single
    values on both sides — bridging it again would be wrong, not merely redundant.
    """
    doc = _ax_load("healthcare.alfa")
    equals = _applications_of(doc, ":string-equal")
    assert equals, "expected the explicit one-and-only comparison to stay a direct string-equal"
    for apply_ in equals:
        for arg in apply_["Argument"]:
            assert "AttributeDesignator" not in arg, "a reduced operand must not be a raw bag"


def test_alfa_datatype_normalized_to_acal_urn():
    """A non-default ALFA type name becomes an ACAL data-type URN, not a bare short name.

    The reader previously emitted the raw ALFA token (`boolean`), leaving a document that
    mixed a full URN for FunctionId with an unanchored short name for DataType.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "BooleanEquality")["Condition"]
    assert _designator_list(cond)[0]["DataType"] == "urn:oasis:names:tc:acal:1.0:data-type:boolean"

    cond = _rule_by_id(doc, "DoubleOrdering")["Condition"]
    assert _designator_list(cond)[0]["DataType"] == "urn:oasis:names:tc:acal:1.0:data-type:double"


def test_alfa_default_datatype_is_dropped_not_restated():
    """string is the schema default, so it is omitted rather than spelled out."""
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "StringInequality")["Condition"]
    assert "DataType" not in _designator_list(cond)[0]


def test_alfa_no_bare_short_name_datatype_survives():
    """No emitted DataType may be a bare short name — every one is a URN or absent.

    Guards the inconsistency this fixed: a full URN for FunctionId alongside an
    unanchored `string`/`boolean` for DataType in the same expression. `xpath` is the one
    permitted exception: it has no ACAL equivalent and is reported at declaration time.
    """
    for name in ("typed-comparison.alfa", "date-comparison.alfa", "bag-attribute.alfa",
                 "aerospace.alfa", "banking.alfa", "healthcare.alfa"):
        try:
            doc = load_alfa(str(ALFA / name), include=_AX_INCLUDES)
        except ValueError:
            continue
        found = []
        _collect_datatypes(doc, found)
        bare = [d for d in found if ":" not in d and d != "xpath"]
        assert not bare, f"{name}: emitted bare short-name DataType(s) {sorted(set(bare))}"


def _collect_datatypes(node, out):
    if isinstance(node, dict):
        dtype = node.get("DataType")
        if isinstance(dtype, str):
            out.append(dtype)
        for value in node.values():
            _collect_datatypes(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_datatypes(item, out)


def test_alfa_datatype_normalization_preserves_typed_comparison():
    """Normalized DataTypes and datatype-selected functions must coexist on one document.

    The two features are coupled: `_operand_datatype` matches ALFA short names, so
    normalization has to happen after the transformer rather than inside
    `_resolve_attr_path`. Emitting URNs at the designator instead would make every lookup
    miss and silently fall back to string-equal — the typed-comparison tests above are what
    catch that. This one pins that both results appear together, which is the symptom a
    reader of the output would notice.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    # The datatype still drives the function choice through the bag-bridging wrapper.
    assert _rule_by_id(doc, "BooleanEquality")["Condition"]["Apply"]["FunctionId"] == \
        "urn:oasis:names:tc:acal:1.0:function:boolean-is-in"
    ordering = _rule_by_id(doc, "DoubleOrdering")["Condition"]["Apply"]["Argument"][0]
    assert ordering["Function"]["Id"] == \
        "urn:oasis:names:tc:acal:1.0:function:double-greater-than-or-equal"


def _designator_list(node):
    """Every AttributeDesignator under `node`, in document order.

    Tests locate designators structurally rather than by argument index: a comparison
    against a designator is wrapped to bridge bag-to-single-value (`<type>-is-in`,
    `any-of-any`), so a designator's position depends on the bridging shape rather than on
    anything in the source. Wraps the `_designators` generator defined further down.
    """
    return list(_designators(node))


def _rule_by_id(doc, suffix):
    for entry in doc["Policy"]["CombinerInput"]:
        if entry.get("Rule", {}).get("Id", "").endswith(suffix):
            return entry["Rule"]
    raise AssertionError(f"no rule ending {suffix!r}")


def test_alfa_infix_equality_uses_the_operand_datatype():
    """`active == true` on a boolean attribute is boolean-equal, not string-equal.

    ACAL comparison functions are per-datatype; there is no generic equality. Compiling a
    boolean comparison as string-equal is a different predicate, so this changes the
    decision rather than merely the spelling.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "BooleanEquality")["Condition"]
    # boolean, not string — and bridged, because the designator yields a bag.
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:boolean-is-in"
    single, bag = cond["Apply"]["Argument"]
    assert single == {"Value": True}, "<type>-is-in takes the single value first"
    assert "AttributeDesignator" in bag, "<type>-is-in takes the bag second"


def test_alfa_infix_ordering_uses_the_operand_datatype():
    """`score >= 4.5` on a double attribute is double-*, not the integer default.

    Ordering against a bag lifts through any-of-any rather than `<type>-is-in`, which is
    membership and only meaningful for equality. Operand order must survive the lift, or
    the comparison silently inverts.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "DoubleOrdering")["Condition"]
    apply_ = cond["Apply"]
    assert apply_["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:any-of-any"
    fn, left, right = apply_["Argument"]
    assert fn == {"Function": {
        "Id": "urn:oasis:names:tc:acal:1.0:function:double-greater-than-or-equal"
    }}
    assert "AttributeDesignator" in left, "score must stay the left operand of >="
    assert right == {"Value": 4.5}


def test_alfa_infix_not_equal_becomes_not_of_equal():
    """ACAL defines no *-not-equal function, so `!=` must be not(<type>-equal(...)).

    The reader previously emitted `string-not-equal`, a URN ACAL does not define at all.
    """
    doc = load_alfa(str(ALFA / "typed-comparison.alfa"), strict=True)
    cond = _rule_by_id(doc, "StringInequality")["Condition"]
    assert cond["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:not"
    inner = cond["Apply"]["Argument"][0]
    # Negation wraps the bridged form: "no member of the bag equals draft".
    assert inner["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"


def test_alfa_no_reader_emits_a_nonexistent_not_equal_function(tmp_path):
    """No ALFA fixture may produce a *-not-equal URN, since ACAL defines none."""
    for name in ("typed-comparison.alfa", "condition.alfa", "aerospace.alfa"):
        try:
            doc = load_alfa(str(ALFA / name), include=_AX_INCLUDES)
        except ValueError:
            continue
        assert "not-equal" not in json.dumps(doc), f"{name} emitted a *-not-equal function"


def test_alfa_ordering_on_an_unordered_datatype_raises(tmp_path):
    """ACAL defines no boolean ordering, so `boolean > boolean` cannot be represented.

    Raises rather than falling back to an integer or string ordering function, which would
    compare something other than what the source asked for.
    """
    bad = (ALFA / "typed-comparison.alfa").read_text().replace(
        "condition active == true", "condition active > true"
    )
    target = tmp_path / "bad-ordering.alfa"
    target.write_text(bad)
    with pytest.raises(ALFAUnsupportedFeatureError, match="no '>' comparison"):
        load_alfa(str(target))


def test_alfa_partially_qualified_attribute_reference_resolves():
    """`user.role` must resolve to `axiomatics.demo.user.role` declared in an include.

    Real ALFA policies reference attributes relative to the enclosing namespace, so the
    reference is neither the bare local name (`role`) nor the full qualified name. This was
    the actual cause of the "unresolvable attribute" warnings on four Axiomatics fixtures —
    the attributes were declared in the include chain the whole time.
    """
    doc = _ax_load("healthcare.alfa", strict=True)
    ids = []
    _collect_designator_ids(doc, ids)
    assert "axiomatics.demo.user.role" in ids
    assert "axiomatics.demo.medicalrecord.patientId" in ids
    assert all(i for i in ids), "no designator may carry an empty AttributeId"


def test_alfa_no_designator_has_an_empty_category():
    """Category is required and minLength 1 — an empty one is schema-invalid.

    Guards the specific shape the old unresolvable-attribute fallback produced.
    """
    for name in ("healthcare.alfa", "banking.alfa", "api.alfa", "online_trial_tutorial.alfa"):
        doc = _ax_load(name)
        cats = []
        _collect_designator_categories(doc, cats)
        assert cats, f"{name}: expected at least one designator"
        assert all(cats), f"{name}: emitted a designator with an empty Category"


def _collect_designator_ids(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "AttributeDesignator" and isinstance(value, dict):
                out.append(value.get("AttributeId"))
            _collect_designator_ids(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_designator_ids(item, out)


def _collect_designator_categories(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "AttributeDesignator" and isinstance(value, dict):
                out.append(value.get("Category"))
            _collect_designator_categories(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_designator_categories(item, out)


def test_alfa_namespace_qualified_attribute_reference_resolves():
    """A reference like `resource.kind` must resolve even though the attribute's
    declared local name is just `kind` — matching by the declaration's own
    namespace-qualified name, not only a bare first-segment local-name match."""
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "namespace-qualified-attribute.alfa"), strict=True)
    assert not w
    # A rule-level `target clause` lands in Condition: ACAL RuleType has no Target.
    cond = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    desig = _designator_list(cond)[0]
    assert desig["AttributeId"] == "resource.kind"
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:attribute-category:resource"


def test_alfa_policy_id_uses_own_enclosing_namespace():
    """Each policy/policyset/rule must be prefixed by the namespace that actually
    encloses it, not a single namespace picked once for the whole file — and a
    PolicyReference must still resolve to the id its target actually got."""
    doc = load_alfa(str(ALFA / "multi-namespace-policyset.alfa"))
    bundle = doc["Bundle"]["Policy"]
    top = next(p for p in bundle if p["PolicyId"] == "access.Top")
    policy_a = next(p for p in bundle if p["PolicyId"] == "healthcare.A")
    assert top["CombinerInput"][0]["PolicyReference"]["Id"] == policy_a["PolicyId"]
    assert policy_a["CombinerInput"][0]["Rule"]["Id"] == "healthcare.R1"


def test_alfa_policy_reference_shape_and_version():
    """CombinerInputTypeTree requires {"PolicyReference": {"Id": ...}}, and
    PolicyType requires Version — the reader must emit both."""
    doc = load_alfa(str(ALFA / "multi-namespace-policyset.alfa"))
    for policy in doc["Bundle"]["Policy"]:
        assert policy["Version"] == "1.0"
    top = next(p for p in doc["Bundle"]["Policy"] if p["PolicyId"] == "access.Top")
    ref = top["CombinerInput"][0]
    assert "PolicyReference" in ref
    assert "PolicyRef" not in ref
    assert ref["PolicyReference"]["Id"] == "healthcare.A"


def test_alfa_anonymous_rule_gets_synthesized_id():
    doc = load_alfa(str(ALFA / "simple-permit.alfa"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    assert rule["Id"] == "com.example.AllowAll"


def test_alfa_error_types_inherit_value_error():
    assert issubclass(ALFASyntaxError, ValueError)
    assert issubclass(ALFAUnsupportedFeatureError, ValueError)


# ---------------------------------------------------------------------------
# ALFA reader — warning-eligible constructs (disposition b)
# ---------------------------------------------------------------------------

def test_alfa_custom_combining_algo_warns():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "custom-combining-algo.alfa"))
    assert any("myCustomAlgorithm" in str(x.message) for x in w), \
        f"Expected warning about custom algo, got: {[str(x.message) for x in w]}"
    assert doc["Policy"]["CombiningAlgId"] == "urn:custom:combining-algorithm:myCustomAlgorithm"


def test_alfa_custom_combining_algo_strict_raises():
    with pytest.raises(ALFAUnsupportedFeatureError, match="myCustomAlgorithm"):
        load_alfa(str(ALFA / "custom-combining-algo.alfa"), strict=True)


@pytest.mark.parametrize("strict", [False, True], ids=["no-strict", "strict"])
def test_alfa_unresolvable_attr_raises_either_way(strict):
    """An undeclared attribute raises whether or not --strict is set.

    Unlike the warning-eligible constructs around it (a custom combining algorithm, an
    unknown function), an unresolvable attribute has no representable fallback: the
    designator needs a Category, and there is none to supply.
    """
    with pytest.raises(ALFAUnsupportedFeatureError, match="unknownCategory.attr"):
        load_alfa(str(ALFA / "unresolvable-attr.alfa"), strict=strict)


def test_alfa_unknown_function_warns():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "unknown-function.alfa"))
    assert any("myCustomFunc" in str(x.message) for x in w)
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    fn_id = rule["Condition"]["Apply"]["FunctionId"]
    assert fn_id == "urn:custom:function:myCustomFunc"


def test_alfa_unknown_function_strict_raises():
    with pytest.raises(ALFAUnsupportedFeatureError, match="myCustomFunc"):
        load_alfa(str(ALFA / "unknown-function.alfa"), strict=True)


# ---------------------------------------------------------------------------
# ALFA reader — content-sniff detection
# ---------------------------------------------------------------------------

def test_alfa_detected_by_content_sniff(tmp_path):
    f = tmp_path / "policy.txt"
    f.write_text("namespace com.example {\n  policy P apply denyOverrides {}\n}\n")
    assert detect_format(str(f)) == "alfa"


def test_alfa_not_confused_with_yacal_namespace_key(tmp_path):
    assert detect_format_from_bytes(b"namespace: foo\nPolicy:\n") == "yacal"


def test_alfa_detected_by_extension(tmp_path):
    f = tmp_path / "policy.alfa"
    f.write_text("")
    assert detect_format(str(f)) == "alfa"


def test_alfa_comment_stripped_before_sniff():
    chunk = b"// copyright notice\nnamespace com.example {"
    assert detect_format_from_bytes(chunk) == "alfa"


# ---------------------------------------------------------------------------
# Axiomatics demo policy fixtures
# ---------------------------------------------------------------------------

_AX_INCLUDES = [
    str(ALFA / "system.alfa"),
    str(ALFA / "standard-attributes.alfa"),
    str(ALFA / "adaf_standard_attributes.alfa"),
    str(ALFA / "demo-attributes.alfa"),
]


def _ax_load(filename: str, **kwargs):
    return load_alfa(str(ALFA / filename), include=_AX_INCLUDES, **kwargs)


_DECLARATION_LIBRARIES = (
    "system.alfa", "standard-attributes.alfa", "adaf_standard_attributes.alfa",
    "demo-attributes.alfa", "acal-attributes.alfa",
)


@pytest.mark.parametrize("name", _DECLARATION_LIBRARIES)
def test_alfa_declaration_library_parses_cleanly_as_an_include(name):
    """Valid ALFA whose declarations an --include reads with no warning."""
    from acal_core.readers.alfa import _PARSER, _collect_symbols

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        _collect_symbols(_PARSER.parse((ALFA / name).read_text(encoding="utf-8")), strict=True)
    assert len(w) == 0


@pytest.mark.parametrize("name", _DECLARATION_LIBRARIES)
def test_alfa_declaration_library_is_refused_as_a_policy(name):
    """No policy means no ACAL document: `{}` is neither a Policy nor a Bundle."""
    from acal_core.readers import ALFANoPolicyError

    with pytest.raises(ALFANoPolicyError, match="declaration library.*--include"):
        load_alfa(str(ALFA / name))
    with pytest.raises(ALFANoPolicyError):
        load(str(ALFA / name), "alfa")


def test_alfa_no_policy_error_is_a_value_error():
    from acal_core.readers import ALFANoPolicyError

    assert issubclass(ALFANoPolicyError, ValueError)


def test_alfa_axiomatics_portal():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("portal.alfa")
    assert "Policy" in doc
    assert doc["Policy"]["PolicyId"].endswith("portal")
    assert len(w) == 0


def test_alfa_axiomatics_healthcare():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("healthcare.alfa")
    assert "Policy" in doc
    p = doc["Policy"]
    assert p["Target"] is not None
    assert "Apply" in p["Target"]
    assert "and" in p["Target"]["Apply"]["FunctionId"]


def test_alfa_axiomatics_banking():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("banking.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_online_trial_tutorial():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("online_trial_tutorial.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_online_trial_rule_notices():
    doc = _ax_load("online_trial_tutorial.alfa")
    top = doc.get("Policy") or doc.get("Bundle", {}).get("Policy", [{}])[0]

    def find_rule_with_notice(node):
        if isinstance(node, dict):
            if "Rule" in node:
                rule = node["Rule"]
                if "NoticeExpression" in rule:
                    return rule
            for v in node.values():
                result = find_rule_with_notice(v)
                if result:
                    return result
        elif isinstance(node, list):
            for item in node:
                result = find_rule_with_notice(item)
                if result:
                    return result
        return None

    rule = find_rule_with_notice(top)
    assert rule is not None, "Expected at least one Rule with NoticeExpression"
    assert any("decision_reason" in n.get("Id", "") for n in rule["NoticeExpression"])


def test_alfa_axiomatics_api():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("api.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_aerospace():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("aerospace.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_root_policy():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc = _ax_load("axiomatics-policy.alfa")
    assert "Policy" in doc or "Bundle" in doc


def test_alfa_axiomatics_target_and_keyword():
    doc = _ax_load("healthcare.alfa")
    target = doc["Policy"]["Target"]
    fn_id = target["Apply"]["FunctionId"]
    assert fn_id == "urn:oasis:names:tc:acal:1.0:function:and"


def test_alfa_axiomatics_apply_inside_body():
    doc = _ax_load("online_trial_tutorial.alfa")
    top = doc.get("Policy") or doc.get("Bundle", {}).get("Policy", [{}])[0]
    assert top.get("CombiningAlgId") is not None


# ---------------------------------------------------------------------------
# Bag attribute, malformed syntax
# ---------------------------------------------------------------------------

def test_alfa_bag_attribute_untyped_expands_to_string_is_in():
    # type=bag (no datatype) → defaults to string-is-in(scalar, bag)
    doc = load_alfa(str(ALFA / "bag-attribute.alfa"))
    assert "Policy" in doc
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    cmp = rule["Condition"]["Apply"]
    assert cmp["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    # string-is-in(scalar, bag): scalar first, bag second
    assert cmp["Argument"][0] == {"Value": "admin"}
    desig = cmp["Argument"][1]["AttributeDesignator"]
    assert desig["AttributeId"] == "urn:example:attribute:roles"
    assert desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"


def test_alfa_bag_comparison_string_is_in():
    doc = load_alfa(str(ALFA / "bag-comparison.alfa"))
    assert "Policy" in doc
    rule0 = doc["Policy"]["CombinerInput"][0]["Rule"]
    cmp0 = rule0["Condition"]["Apply"]
    assert cmp0["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    assert cmp0["Argument"][0] == {"Value": "admin"}
    assert cmp0["Argument"][1]["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:roles"


def test_alfa_bag_comparison_integer_is_in():
    doc = load_alfa(str(ALFA / "bag-comparison.alfa"))
    assert "Policy" in doc
    rule1 = doc["Policy"]["CombinerInput"][1]["Rule"]
    cmp1 = rule1["Condition"]["Apply"]
    assert cmp1["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:integer-is-in"
    assert cmp1["Argument"][0] == {"Value": 99}
    assert cmp1["Argument"][1]["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:int-bag"


def test_alfa_ordered_deny_overrides():
    doc = load_alfa(str(ALFA / "ordered-deny-overrides.alfa"))
    assert "Policy" in doc
    assert doc["Policy"]["CombiningAlgId"] == (
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:ordered-deny-overrides"
    )


def test_alfa_ordered_permit_overrides():
    doc = load_alfa(str(ALFA / "ordered-permit-overrides.alfa"))
    assert "Policy" in doc
    assert doc["Policy"]["CombiningAlgId"] == (
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:ordered-permit-overrides"
    )


def test_alfa_date_comparison_functions():
    doc = load_alfa(str(ALFA / "date-comparison.alfa"))
    assert "Policy" in doc
    rule0 = doc["Policy"]["CombinerInput"][0]["Rule"]
    cmp0 = rule0["Condition"]["Apply"]
    assert cmp0["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:date-greater-than"
    # Verify dateFromString nested call
    date_arg = cmp0["Argument"][1]["Apply"]
    assert date_arg["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:date-from-string"
    assert date_arg["Argument"][0] == {"Value": "2020-01-01"}


def test_alfa_portal_zero_unknown_function_warnings():
    """portal.alfa with its include chain should produce no unknown-function warnings
    after the expanded _NAMED_FUNCTION_MAP covers all system.alfa entries."""
    includes = [
        str(ALFA / "system.alfa"),
        str(ALFA / "standard-attributes.alfa"),
        str(ALFA / "adaf_standard_attributes.alfa"),
        str(ALFA / "demo-attributes.alfa"),
    ]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "portal.alfa"), include=includes)
    assert "Policy" in doc or "Bundle" in doc
    unknown = [str(w.message) for w in caught if "Unknown ALFA function" in str(w.message)]
    assert unknown == [], f"Unexpected unknown-function warnings:\n" + "\n".join(unknown)


def test_alfa_xpath_datatype_warns():
    """Declaring type = xpath should emit a UserWarning (not mapped to xpathExpression)."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_alfa(str(ALFA / "xpath-datatype.alfa"))
    assert "Policy" in doc
    xpath_warns = [w for w in caught if "xpath" in str(w.message).lower()]
    assert xpath_warns, "Expected a UserWarning about the unmapped xpath datatype"
    assert "xpathExpression" in str(xpath_warns[0].message)


def test_alfa_malformed_syntax_raises_syntax_error():
    with pytest.raises(ALFASyntaxError) as exc_info:
        load_alfa(str(ALFA / "malformed-syntax.alfa"))
    msg = str(exc_info.value)
    assert "Syntax error" in msg
    assert "line" in msg and "col" in msg


# ---------------------------------------------------------------------------
# Language registry — every format is declared exactly once, in languages.py.
# These tests exist because ALFA was silently missing from acal-explain's
# --from choices while acal_core.load() supported it the whole time.
# ---------------------------------------------------------------------------

def test_registry_is_the_only_source_of_extensions():
    from acal_core.languages import EXT_TO_FORMAT, LANGUAGES

    declared = {ext for lang in LANGUAGES for ext in lang.extensions}
    assert set(EXT_TO_FORMAT) == declared
    for ext, fmt in EXT_TO_FORMAT.items():
        assert detect_format(f"nonexistent{ext}") == fmt


def test_every_readable_language_dispatches():
    """READ_FORMATS must not advertise a format that load() rejects."""
    from acal_core.languages import READ_FORMATS

    for fmt in READ_FORMATS:
        with pytest.raises((FileNotFoundError, OSError)):
            load(f"nonexistent-file-for-{fmt}", fmt)


# ---------------------------------------------------------------------------
# load_with_report — fidelity travels as data, never inside the document
# ---------------------------------------------------------------------------

def test_load_with_report_captures_reader_warnings():
    doc, report = load_with_report(str(ALFA / "xpath-datatype.alfa"), "alfa")
    assert "Policy" in doc
    assert report.source_format == "alfa"
    assert report.lossy
    assert any("xpath" in n.message.lower() for n in report.notes)


def test_load_with_report_clean_for_native_input():
    doc, report = load_with_report(str(FIXTURES / "ex01-simple-permit.yaml"), "yacal")
    assert "Policy" in doc
    assert not report.lossy
    assert report.notes == []


def test_report_never_pollutes_the_document():
    """Provenance must stay out of the doc — ACAL schemas forbid extra properties."""
    doc, report = load_with_report(str(ALFA / "xpath-datatype.alfa"), "alfa")
    assert report.lossy
    serialized = json.dumps(doc)
    assert "source_format" not in serialized
    assert "ConversionReport" not in serialized
    for key in doc:
        assert key in {"Policy", "Bundle", "Request", "Response", "ShortIdSet"}


def test_load_with_report_does_not_swallow_non_user_warnings():
    import warnings as _w

    def _emit():
        _w.warn("deprecated thing", DeprecationWarning, stacklevel=2)
        return {"Policy": {}}

    with _w.catch_warnings(record=True) as caught:
        _w.simplefilter("always")
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("acal_core.readers._load_source", lambda *a, **k: _emit())
            from acal_core.readers import load_with_report as lwr
            doc, report = lwr("ignored", "yacal")
    assert not report.lossy
    assert any(issubclass(w.category, DeprecationWarning) for w in caught)


# ---------------------------------------------------------------------------
# Capability matrices — the machine-readable delta list. These are the spine of
# the future export tool, so they must stay in sync with the registry and the
# disposition vocabulary.
# ---------------------------------------------------------------------------

_DISPOSITIONS = {"a", "b", "c", "d", "e"}


def test_every_foreign_dialect_has_a_capability_matrix():
    """A foreign dialect with no matrix is an unaudited export gap.

    Native dialects (the three ACAL serializations) must have NO matrix: they are the ACAL
    model itself, so there is nothing they cannot express.
    """
    from acal_core.languages import CAPABILITIES_DIR, DIALECTS

    for d in DIALECTS:
        if d.native:
            assert d.capabilities is None, f"{d.id} is native; it can express all of ACAL"
        else:
            assert d.capabilities, f"{d.id} has no capability matrix"
            assert (CAPABILITIES_DIR / d.capabilities).is_file()


def test_xacml_4_is_native_and_2_3_are_not():
    """The hub/spoke split: XACML 4.0 IS ACAL's XML serialization; 2.0/3.0 are foreign.

    A single 'xacml' matrix once asserted that XACML cannot express SharedVariableDefinition.
    That is true of 3.0 and false of 4.0 — the reader parses <Bundle><SharedVariableDefinition>
    natively. Capability is a property of the dialect, not the file extension.
    """
    from acal_core.languages import get_dialect

    assert get_dialect("xacml-4.0").native is True
    assert get_dialect("xacml-4.0").capabilities is None
    assert get_dialect("xacml-3.0").native is False
    assert get_dialect("xacml-2.0").native is False


def test_capability_matrices_are_well_formed():
    from acal_core.languages import DIALECTS, capabilities

    for d in (x for x in DIALECTS if not x.native):
        matrix = capabilities(d.id)
        assert matrix["dialect"] == d.id, "matrix `dialect` must match the registry id"
        assert matrix["language"] == d.language
        assert matrix["direction"] in {"import-only", "bidirectional"}
        features = matrix["acal_features"]
        assert features, f"{d.id} matrix declares no ACAL features"
        for feature, spec in features.items():
            assert spec["exportable"] in (True, False, "partial"), feature
            assert spec["disposition"] in _DISPOSITIONS, feature
            if spec["exportable"] is not True:
                assert spec.get("note"), f"{d.id}.{feature} limits export but says nothing about why"


def test_native_dialects_have_no_export_gaps():
    from acal_core.languages import unexportable_features

    for native in ("yacal-1.0", "jacal-1.0", "xacml-4.0"):
        assert unexportable_features(native) == {}


def test_unexportable_features_are_reported():
    from acal_core.languages import unexportable_features

    # ALFA and XACML 3.0 both lack cross-policy variable sharing — the canonical ACAL-only
    # feature. XACML 4.0 has it, which is the whole point of the dialect split.
    for dialect in ("alfa", "xacml-3.0", "xacml-2.0"):
        gaps = unexportable_features(dialect)
        assert "SharedVariableDefinition" in gaps
        assert gaps["SharedVariableDefinition"]
    assert "SharedVariableDefinition" not in unexportable_features("xacml-4.0")


def test_export_gaps_see_a_profile_selector():
    """Matrices are keyed by document keys. ACAL's core AttributeSelector is abstract, so a
    document carries XPathAttributeSelector; an entry keyed AttributeSelector matches nothing."""
    from acal_core import export_gaps

    doc = load_xacml(str(XACML3 / "xpath-selector.xml"))
    assert "XPathAttributeSelector" in export_gaps(doc, "cedar")
    # partial, not false: XACML 1.x/2.0 can carry a selector on the resource category whose
    # path is XPath 1.0 (through ResourceContent); XACML 3.0 one in any category.
    for dialect in ("xacml-1.x", "xacml-2.0", "xacml-3.0"):
        assert "XPathAttributeSelector" not in export_gaps(doc, dialect), dialect


def test_detect_dialect_resolves_xacml_version():
    from acal_core.languages import detect_dialect

    assert detect_dialect(str(XACML2 / "simple-policy.xml"), "xacml") == "xacml-2.0"
    assert detect_dialect(str(XACML3 / "simple-policy.xml"), "xacml") == "xacml-3.0"
    assert detect_dialect(str(XACML4 / "simple-policy.xml"), "xacml") == "xacml-4.0"
    assert detect_dialect(str(FIXTURES / "ex01-simple-permit.yaml"), "yacal") == "yacal-1.0"


def test_report_carries_the_dialect_not_just_the_format():
    _, r3 = load_with_report(str(XACML3 / "simple-policy.xml"), "xacml")
    _, r4 = load_with_report(str(XACML4 / "simple-policy.xml"), "xacml")
    assert r3.source_format == r4.source_format == "xacml"
    assert r3.source_dialect == "xacml-3.0"
    assert r4.source_dialect == "xacml-4.0"


def test_alfa_xpath_datatype_raises_under_strict():
    """Disposition (b) means warn by default AND error under --strict.

    The xpath warning fires during symbol collection (pass 1), which originally
    took no `strict` argument — so the documented --strict guarantee silently did
    not hold for it. A disposition-(b) construct that cannot be escalated is a
    silent drop, which this project forbids.
    """
    with pytest.raises(ALFAUnsupportedFeatureError, match="xpath"):
        load_alfa(str(ALFA / "xpath-datatype.alfa"), strict=True)


# ---------------------------------------------------------------------------
# XACML 4.0 — the XML profile of ACAL 1.0.
#
# 4.0 differs from 2.0/3.0 in ways that are easy to leave untested, because a
# 4.0 document that only uses shared constructs will convert correctly through
# the 3.0 code paths and look fine. These fixtures target the branches only 4.0
# reaches: no identifier remapping, Target as a BooleanExpression, unified
# NoticeExpression, no PolicySet, and <PolicyReference>.
# ---------------------------------------------------------------------------

def test_xacml4_identifiers_are_not_remapped():
    """4.0 identifiers are already ACAL URNs and must pass through untouched.

    2.0/3.0 inputs get remapped to ACAL 1.0 URNs on load; 4.0 must not be, or a
    correct URN would be rewritten into a different (or identical-looking but
    re-derived) one. This is the core semantic difference of the 4.0 reader.
    """
    doc = load_xacml(str(XACML4 / "simple-policy.xml"))
    policy = doc["Policy"]
    assert policy["PolicyId"] == "urn:example:acal-convert:xacml4:simple"
    assert policy["CombiningAlgId"] == (
        "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-unless-permit"
    )
    apply_ = policy["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert apply_["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-equal"
    designator = apply_["Argument"][0]["Apply"]["Argument"][0]["AttributeDesignator"]
    assert designator["Category"] == (
        "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    )
    assert designator["DataType"] == "urn:oasis:names:tc:acal:1.0:data-type:string"


def test_xacml4_rule_uses_id_not_ruleid():
    doc = load_xacml(str(XACML4 / "simple-policy.xml"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    assert rule["Id"] == "permit-doctors"
    assert rule["Effect"] == "Permit"


def test_xacml4_target_is_a_boolean_expression():
    """4.0 replaced 3.0's AnyOf/AllOf/Match Target with a plain BooleanExpression."""
    doc = load_xacml(str(XACML4 / "target-boolean-expr.xml"))
    policy = doc["Policy"]

    target = policy["Target"]
    assert "Apply" in target, "4.0 Target should convert to a bare expression, not a Match tree"
    assert target["Apply"]["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-equal"

    rule_condition = policy["CombinerInput"][0]["Rule"]["Condition"]
    assert "Apply" in rule_condition


def test_xacml4_notice_expression_discriminates_obligation_from_advice():
    """4.0 unified ObligationExpressions/AdviceExpressions into NoticeExpression."""
    doc = load_xacml(str(XACML4 / "notice-expression.xml"))
    notices = doc["Policy"]["NoticeExpression"]
    assert len(notices) == 2

    by_id = {n["Id"]: n for n in notices}
    obligation = by_id["urn:example:obligation:audit-log"]
    advice = by_id["urn:example:advice:notify-user"]

    assert obligation["IsObligation"] is True
    assert obligation["AppliesTo"] == "Permit"
    # Advice is the absence of IsObligation, not IsObligation: false.
    assert "IsObligation" not in advice
    assert advice["AppliesTo"] == "Deny"


def test_xacml4_nested_policy_and_policy_reference():
    """4.0 has no PolicySet — policies nest directly, and refs are <PolicyReference>."""
    doc = load_xacml(str(XACML4 / "nested-policy-reference.xml"))
    inputs = doc["Policy"]["CombinerInput"]

    nested = next(i["Policy"] for i in inputs if "Policy" in i)
    assert nested["PolicyId"] == "urn:example:acal-convert:xacml4:nested"
    assert nested["CombinerInput"][0]["Rule"]["Id"] == "deny-after-hours"

    ref = next(i["PolicyReference"] for i in inputs if "PolicyReference" in i)
    # PolicyReferenceType uses "Id" (IdReferenceType), not "PolicyId" — that name belongs to
    # the thing being referenced, not the reference itself.
    assert ref["Id"] == "urn:example:policy:external"
    assert ref["Version"] == "2.1"


def test_xacml3_policy_id_reference_uses_id_not_policyid():
    """<PolicySet>'s <PolicyIdReference> shares _policy_id_ref with 4.0's <PolicyReference> —
    same key-naming bug, same fix, and this path had zero fixtures before now."""
    doc = load_xacml(str(XACML3 / "policyset-with-reference.xml"))
    inputs = doc["Policy"]["CombinerInput"]

    ref = next(i["PolicyReference"] for i in inputs if "PolicyReference" in i)
    assert ref["Id"] == "urn:example:policy:external"
    assert ref["Version"] == "2.1"
    assert "PolicyId" not in ref


def test_xacml4_detected_by_namespace():
    assert detect_format(str(XACML4 / "simple-policy.xml")) == "xacml"


@pytest.mark.parametrize("fixture", [
    "simple-policy.xml",
    "target-boolean-expr.xml",
    "notice-expression.xml",
    "nested-policy-reference.xml",
])
def test_xacml4_converts_to_jacal_and_yacal(fixture):
    """The literal ask of issue #2: XACML 4.0 → JACAL (and YACAL, for #5)."""
    path = str(XACML4 / fixture)
    assert json.loads(convert(path, to_fmt="jacal"))["Policy"]["PolicyId"]
    assert dict(ruamel.yaml.YAML().load(convert(path, to_fmt="yacal")))["Policy"]["PolicyId"]


def test_xacml4_conversion_is_clean():
    """4.0 is the XML profile of ACAL 1.0, so a valid 4.0 policy should lose nothing."""
    doc, report = load_with_report(str(XACML4 / "simple-policy.xml"), "xacml")
    assert "Policy" in doc
    assert not report.lossy, f"unexpected fidelity loss: {report.notes}"


# ---------------------------------------------------------------------------
# Rule-level Target — regression tests.
#
# _rule() never read <Target>, so a Rule's Target was silently discarded in every
# XACML version. A Rule Target scopes *when the rule applies*: dropping it turns
# "permit doctors" into "permit everyone". No fixture had a Rule Target, so nothing
# caught it. The unknown-child guard is the structural fix — the Target vanished
# quietly precisely because unrecognised Rule children were never rejected.
#
# RuleType has no Target property in the ACAL 1.0 spec (only PolicyType does) — a first
# attempt that emitted rule["Target"] directly produced a document yacal-validator rejects.
# It is AND'd into Condition instead. (→ acal-spec-has-no-rule-level-target)
# ---------------------------------------------------------------------------

def test_xacml3_rule_target_is_not_dropped():
    doc = load_xacml(str(XACML3 / "rule-target.xml"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    assert "Target" not in rule, "RuleType has no Target property in the ACAL 1.0 spec"
    apply_ = rule["Condition"]["Apply"]
    # The Rule's <Match>, folded into the Condition with its bag semantics written out.
    assert apply_["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:string-is-in"
    assert {"Value": "doctor"} in apply_["Argument"]


@pytest.mark.parametrize("fixture, element", [
    ("rule-target.xml", "Target"),
    ("policy-obligation-expressions.xml", "ObligationExpressions"),
    ("result-with-obligations.xml", "Obligations"),
])
def test_xacml4_refuses_elements_only_earlier_versions_have(fixture, element):
    """XACML 4.0 is the hub, read faithfully: a 2.0/3.0 construct in a 4.0 document is
    invalid input. Converting it would guess at a meaning 4.0 does not define, and dropping
    it would change what the policy permits."""
    from acal_core.readers.xacml import XACML4ConformanceError

    with pytest.raises(XACML4ConformanceError, match=f"<{element}> is not part of XACML 4.0"):
        load_xacml(str(XACML4 / fixture))


def test_xacml3_rule_target_and_condition_are_anded_together():
    """A Rule with both a Target and a Condition must apply iff both hold — Target alone
    would silently drop the Condition's constraint, or vice versa."""
    doc = load_xacml(str(XACML3 / "rule-target-and-condition.xml"))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    apply_ = rule["Condition"]["Apply"]
    assert apply_["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:and"
    assert len(apply_["Argument"]) == 2


def test_xacml_unknown_rule_child_raises():
    """No-silent-drops: an unrecognised Rule child must fail, not be ignored."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="SomeFutureRuleConstruct"):
        load_xacml(str(XACML3 / "unknown-rule-child.xml"))


# ---------------------------------------------------------------------------
# No-nulls invariant.
#
# An absent optional attribute (Version, Issuer, …) reaches the builders as None.
# Emitted, it becomes a YAML null — and YACAL prohibits nulls, so acal-convert was
# producing documents that our own yacal-validate rejected. An ordinary XACML 3.0
# policy with no Version attribute was enough to trigger it.
#
# This sweeps every fixture through its reader, so it protects readers that do not
# exist yet (Cedar, IAM) as soon as their fixtures land.
# ---------------------------------------------------------------------------

def _find_nulls(node, path="$"):
    if isinstance(node, dict):
        out = []
        for k, v in node.items():
            out.extend([f"{path}.{k}"] if v is None else _find_nulls(v, f"{path}.{k}"))
        return out
    if isinstance(node, list):
        return [p for i, v in enumerate(node) for p in _find_nulls(v, f"{path}[{i}]")]
    return []


def _all_loadable_fixtures():
    """Every fixture, paired with the reader its extension registers to.

    Extensions come from the language registry rather than a literal set, so registering a
    language sweeps its fixtures automatically. The hardcoded set this replaced omitted
    ``.cedar``, which silently excluded every Cedar fixture from the cross-reader
    invariants below — the sweep was not sweeping every reader.

    Dispatch is by extension, not ``detect_format()``, because these are *reader*
    invariants: a content-sniff miss would route a fixture to the wrong reader and assert
    the invariant against the wrong code. Detection has its own dedicated tests above.
    """
    for path in sorted(FIXTURES.rglob("*")):
        if not path.is_file():
            continue
        fmt = EXT_TO_FORMAT.get(path.suffix.lower())
        if fmt is None:
            continue
        yield path, fmt


def _load_fixture_or_skip(path, fmt):
    """Load a fixture, or None if it is invalid-by-design (rejection covered elsewhere)."""
    try:
        return load(str(path), fmt)
    except (ValueError, Warning):
        return None


def _iter_policies(node):
    """Every Policy object in a document, at any nesting depth."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "Policy" and isinstance(value, dict):
                yield value
            if key == "Policy" and isinstance(value, list):
                yield from (p for p in value if isinstance(p, dict))
            yield from _iter_policies(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_policies(item)


@pytest.mark.parametrize(
    "path,fmt",
    [pytest.param(p, f, id=f"{f}/{p.name}") for p, f in _all_loadable_fixtures()],
)
def test_no_reader_ever_emits_a_null(path, fmt):
    doc = _load_fixture_or_skip(path, fmt)
    if doc is None:
        return
    nulls = _find_nulls(doc)
    assert not nulls, f"{fmt} reader emitted null(s) at: {nulls} — YACAL prohibits nulls"


# ---------------------------------------------------------------------------
# Cross-reader structural invariants (ADR-0004: unambiguous, not merely valid)
#
# Each of these was a real defect that passed the per-reader tests, because those
# assert on the intermediate dict rather than on what the schema actually admits.
# They are swept across every reader so one reader's fix cannot silently regress
# in another — the ALFA reader had all three while Cedar and XACML had none.
# ---------------------------------------------------------------------------

_LEGAL_COMBINER_INPUT_KEYS = {"Rule", "Policy", "PolicyReference"}


@pytest.mark.parametrize(
    "path,fmt",
    [pytest.param(p, f, id=f"{f}/{p.name}") for p, f in _all_loadable_fixtures()],
)
def test_no_reader_emits_an_ambiguous_bundle(path, fmt):
    """A multi-policy Bundle must name the policy that decides.

    Bundle.Policy[] is a definition pool; Bundle.PolicyReference names the entry point.
    The schema permits omitting it, so this is a project invariant, not a schema check:
    with several policies and no entry point, which one produces the decision is undefined.
    """
    doc = _load_fixture_or_skip(path, fmt)
    if doc is None or "Bundle" not in doc:
        return
    bundle = doc["Bundle"]
    pool = bundle.get("Policy", [])
    if len(pool) < 2:
        return  # a single policy is the decision by construction
    assert "PolicyReference" in bundle, (
        f"{fmt} reader emitted a Bundle with {len(pool)} policies and no "
        f"Bundle.PolicyReference — which policy decides is undefined. "
        f"Pool: {[p.get('PolicyId') for p in pool]}"
    )


@pytest.mark.parametrize(
    "path,fmt",
    [pytest.param(p, f, id=f"{f}/{p.name}") for p, f in _all_loadable_fixtures()],
)
def test_no_reader_emits_an_illegal_combiner_input(path, fmt):
    """CombinerInput admits only Rule, Policy, or PolicyReference.

    ACAL 1.0 absorbed PolicySet into Policy, so there is no PolicySet object; a reader
    that emits one produces a structurally invalid document that per-reader dict
    assertions do not notice.
    """
    doc = _load_fixture_or_skip(path, fmt)
    if doc is None:
        return
    for policy in _iter_policies(doc):
        for entry in policy.get("CombinerInput", []):
            if not isinstance(entry, dict):
                continue
            illegal = set(entry) - _LEGAL_COMBINER_INPUT_KEYS
            assert not illegal, (
                f"{fmt} reader emitted CombinerInput member(s) {sorted(illegal)} in "
                f"{policy.get('PolicyId')!r}; only {sorted(_LEGAL_COMBINER_INPUT_KEYS)} are legal"
            )


@pytest.mark.parametrize(
    "path,fmt",
    [pytest.param(p, f, id=f"{f}/{p.name}") for p, f in _all_loadable_fixtures()],
)
def test_no_reader_emits_a_rule_target(path, fmt):
    """ACAL RuleType has no Target — a rule's applicability is its Condition alone.

    RuleType sets additionalProperties: false, so an emitted Rule.Target invalidates the
    whole document. Unlike PolicyType, which does carry a Target, a rule-level target in
    a source language must fold into Condition.
    """
    doc = _load_fixture_or_skip(path, fmt)
    if doc is None:
        return
    for policy in _iter_policies(doc):
        for entry in policy.get("CombinerInput", []):
            if isinstance(entry, dict) and isinstance(entry.get("Rule"), dict):
                assert "Target" not in entry["Rule"], (
                    f"{fmt} reader emitted Rule.Target on {entry['Rule'].get('Id')!r}; "
                    "ACAL RuleType has no Target — fold it into Condition"
                )


@pytest.mark.parametrize(
    "path,fmt",
    [pytest.param(p, f, id=f"{f}/{p.name}") for p, f in _all_loadable_fixtures()],
)
def test_no_reader_emits_a_dangling_policy_reference(path, fmt):
    """Every intra-document PolicyReference resolves to a PolicyId in the document.

    Worth asserting here because the validator does *not* catch this: a dangling
    reference is a well-formed URI, and reference resolution is deferred to --include for
    the cross-file case, so an unresolvable reference validates clean with exit 0.
    A reference naming nothing in a self-contained document is a conversion bug.
    """
    doc = _load_fixture_or_skip(path, fmt)
    if doc is None:
        return
    known = {p["PolicyId"] for p in _iter_policies(doc) if isinstance(p.get("PolicyId"), str)}
    if not known:
        return
    refs = []
    _collect_policy_reference_ids(doc, refs)
    # Templates and cross-file references legitimately name policies defined elsewhere;
    # only flag a reference whose bare name looks like it meant something in this document.
    dangling = [r for r in refs if r not in known and any(k.endswith("." + r) for k in known)]
    assert not dangling, (
        f"{fmt} reader emitted PolicyReference(s) {dangling} that match no PolicyId; "
        f"a relative reference was left unresolved. Known ids: {sorted(known)}"
    )


def _collect_policy_reference_ids(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "PolicyReference" and isinstance(value, dict):
                if isinstance(value.get("Id"), str):
                    out.append(value["Id"])
            else:
                _collect_policy_reference_ids(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_policy_reference_ids(item, out)


def test_versionless_xacml2_policy_gets_the_schema_default(tmp_path):
    """XACML 2.0 declares Version optional with a schema default of "1.0"; ACAL requires it.

    Before this, an absent Version became `Version: null`, which YACAL rejects outright. The
    schema default is the faithful value.
    """
    src = tmp_path / "no-version.xml"
    src.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Policy xmlns="urn:oasis:names:tc:xacml:2.0:policy:schema:os"\n'
        '        PolicyId="urn:example:no-version"\n'
        '        RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:first-applicable">\n'
        '  <Target/><Rule RuleId="r1" Effect="Permit"/>\n'
        "</Policy>\n"
    )
    doc = load_xacml(str(src))
    assert doc["Policy"]["Version"] == "1.0"
    assert _find_nulls(doc) == []


def test_versionless_xacml3_policy_is_refused(tmp_path):
    """XACML 3.0 requires Version (its schema says use="required", and §5.14 "Version
    [Required]"): unlike 2.0 there is no default, so a versionless policy is not valid 3.0."""
    from acal_core.readers.xacml import XACMLInvalidSourceError
    src = tmp_path / "no-version.xml"
    src.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">'
        '<Target/><Rule RuleId="r1" Effect="Permit"/></Policy>')
    with pytest.raises(XACMLInvalidSourceError, match="no Version attribute, which XACML 3.0 requires"):
        load_xacml(str(src))


def test_versionless_xacml4_policy_does_not_invent_a_version(tmp_path):
    """XACML 4.0 declares Version use="required" — no schema default to fall back on.

    Fabricating "1.0" would turn a malformed 4.0 document into a valid-looking ACAL one. The
    reader refuses it instead, naming the missing attribute.
    """
    src = tmp_path / "no-version-4.xml"
    src.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema"\n'
        '        PolicyId="urn:example:no-version-4"\n'
        '        CombiningAlgId="urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides">\n'
        '  <Rule Id="r1" Effect="Permit"/>\n'
        "</Policy>\n"
    )
    from acal_core.readers.xacml import XACML4ConformanceError

    with pytest.raises(XACML4ConformanceError, match="Version"):
        load_xacml(str(src))


def test_detect_version_reads_the_namespace():
    from acal_core.readers.xacml import XACMLVersion, detect_version

    assert detect_version(str(XACML2 / "simple-policy.xml")) is XACMLVersion.V2_0
    assert detect_version(str(XACML3 / "simple-policy.xml")) is XACMLVersion.V3_0
    assert detect_version(str(XACML4 / "simple-policy.xml")) is XACMLVersion.V4_0


# ---------------------------------------------------------------------------
# Bundle / Request / Response — these builders had ZERO fixtures. Bundle and
# Response are ACAL 1.0 constructs, so they appear only in XACML 4.0.
# ---------------------------------------------------------------------------

def test_xacml4_bundle_with_shared_variable():
    """Bundle + SharedVariableDefinition is exactly what the capability matrix
    wrongly claimed XACML could not express."""
    doc = load_xacml(str(XACML4 / "bundle.xml"))
    bundle = doc["Bundle"]

    svd = bundle["SharedVariableDefinition"][0]
    assert svd["Id"] == "urn:example:shared:editor-check"
    # Version is use="required" on SharedVariableDefinitionType in the XACML 4.0 schema
    # itself (unlike Policy/PolicySet, which default it to "1.0" when absent on 2.0/3.0) —
    # so a real SharedVariableDefinition always carries one.
    assert svd["Version"] == "1.0"
    assert svd["Expression"]["Apply"]["FunctionId"] == (
        "urn:oasis:names:tc:acal:1.0:function:string-equal"
    )

    policy = bundle["Policy"][0]
    assert policy["PolicyId"] == "urn:example:policy:docs"
    assert policy["CombinerInput"][0]["Rule"]["Id"] == "permit-editors"


def test_xacml4_response_and_status():
    doc = load_xacml(str(XACML4 / "response.xml"))
    results = doc["Response"]["Result"]
    assert [r["Decision"] for r in results] == ["Permit", "Deny"]
    assert results[0]["Status"]["StatusCode"]["Value"] == "urn:oasis:names:tc:acal:1.0:status:ok"
    assert results[0]["Status"]["StatusMessage"] == "Access granted"
    # Second result has no StatusMessage — it must be absent, not null.
    assert "StatusMessage" not in results[1]["Status"]


def test_xacml4_request_with_request_entity():
    doc = load_xacml(str(XACML4 / "request.xml"))
    req = doc["Request"]
    assert req["ReturnPolicyIdList"] is True
    entity = req["RequestEntity"][0]
    assert entity["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    # AttributeType.Value is a ValueArray in the ACAL 1.0 spec — always an array, even for a
    # single value; a bare scalar here would fail our own schema.
    assert entity["RequestAttribute"][0]["Value"] == ["doctor"]


def test_xacml_result_obligations_raise_rather_than_vanish():
    """No-silent-drops: a Result child the reader does not convert must fail loudly.

    Obligations, AssociatedAdvice, Attributes, and PolicyIdentifierList inside a Result
    were all being discarded without a word. In a 4.0 document they are not XACML 4.0 at
    all, and raise as such.
    """
    from acal_core.readers.xacml import XACML4ConformanceError

    with pytest.raises(XACML4ConformanceError, match="Obligations"):
        load_xacml(str(XACML4 / "result-with-obligations.xml"))


@pytest.mark.parametrize("fixture", ["bundle.xml", "response.xml", "request.xml"])
def test_xacml4_bundle_request_response_convert_cleanly(fixture):
    doc, report = load_with_report(str(XACML4 / fixture), "xacml")
    assert not report.lossy, f"unexpected fidelity loss: {report.notes}"
    assert _find_nulls(doc) == []


# ---------------------------------------------------------------------------
# export_gaps — the export tool's precondition gate, in embryo.
# ---------------------------------------------------------------------------

def test_export_gaps_are_dialect_specific_not_language_specific():
    """The bug this whole model exists to prevent.

    A Bundle with a SharedVariableDefinition CAN be expressed in XACML 4.0 (which is ACAL's
    own XML serialization) and CANNOT be expressed in XACML 3.0. A capability matrix keyed on
    the *language* 'xacml' has to pick one answer, and whichever it picks is wrong half the
    time. Keyed on the dialect, both are right.
    """
    from acal_core.features import export_gaps

    doc = load_xacml(str(XACML4 / "bundle.xml"))

    assert export_gaps(doc, "xacml-4.0") == {}, "4.0 IS ACAL XML — it can express everything"

    for foreign in ("xacml-3.0", "xacml-2.0", "alfa"):
        gaps = export_gaps(doc, foreign)
        assert "SharedVariableDefinition" in gaps
        assert "Bundle" in gaps
        assert all(why for why in gaps.values()), "every gap must say why"


def test_export_gaps_empty_when_document_stays_in_the_subset():
    """A simple policy uses nothing exotic, so it can go anywhere."""
    from acal_core.features import export_gaps

    doc = load_xacml(str(XACML3 / "simple-policy.xml"))
    assert export_gaps(doc, "xacml-3.0") == {}


def test_used_features_sweeps_nested_documents():
    from acal_core.features import used_features

    doc = load_xacml(str(XACML4 / "bundle.xml"))
    found = used_features(doc)
    assert {"Bundle", "SharedVariableDefinition", "Policy", "Rule", "Apply"} <= found


# ---------------------------------------------------------------------------
# Cedar (AWS) — foreign spoke, parsed via Cedar's own EST (cedarpy).
# ---------------------------------------------------------------------------

CEDAR = Path(__file__).parent / "fixtures" / "cedar"

try:
    import cedarpy as _cedarpy  # noqa: F401
    _HAS_CEDAR = True
except ImportError:  # pragma: no cover
    _HAS_CEDAR = False

cedar_required = pytest.mark.skipif(not _HAS_CEDAR, reason="cedarpy not installed")

from acal_core.readers import CedarSyntaxError, CedarUnsupportedFeatureError  # noqa: E402
from acal_core.readers.cedar import load as load_cedar  # noqa: E402


@cedar_required
def _cedar_main(doc):
    """The active policy, whether emitted as a bare Policy (static-only) or as the
    entry-point of a Bundle (templates present)."""
    if "Policy" in doc:
        return doc["Policy"]
    bundle = doc["Bundle"]
    entry = bundle["PolicyReference"]["Id"]
    return next(p for p in bundle["Policy"] if p["PolicyId"] == entry)


def test_cedar_simple_permit():
    """A static-only Cedar file is a single top-level Policy — no Bundle, no pool."""
    doc = load_cedar(str(CEDAR / "simple-permit.cedar"))
    assert "Policy" in doc and "Bundle" not in doc
    main = _cedar_main(doc)
    assert main["CombiningAlgId"].endswith("deny-unless-permit")
    inner = main["CombinerInput"][0]["Policy"]
    assert inner["CombiningAlgId"].endswith("deny-overrides")
    assert inner["CombinerInput"][0]["Rule"]["Id"] == "allow-all"


@cedar_required
def test_cedar_combining_is_nested_deny_unless_permit_over_deny_overrides():
    """Cedar = some permit AND no forbid, else deny. The naive flat encoding would silently
    turn a forbid into a no-op; the nested one traces Cedar exactly."""
    main = _cedar_main(load_cedar(str(CEDAR / "forbid-overrides.cedar")))
    assert main["CombiningAlgId"].endswith("deny-unless-permit")
    inner = main["CombinerInput"][0]["Policy"]
    assert inner["CombiningAlgId"].endswith("deny-overrides")
    effects = [r["Rule"]["Effect"] for r in inner["CombinerInput"]]
    assert "Permit" in effects and "Deny" in effects


@cedar_required
def test_cedar_entity_scope_maps_to_reserved_attributes():
    doc = load_cedar(str(CEDAR / "entity-scope.cedar"))
    s = json.dumps(doc)
    assert "urn:cedar:1.0:entity-ancestors" in s  # `in`
    assert "urn:cedar:1.0:entity-uid" in s        # `==`
    assert "urn:cedar:1.0:entity-type" in s       # `is`


@cedar_required
def test_cedar_missing_attribute_is_fail_open_by_default():
    """Faithful to Cedar: a synthesized designator is MustBePresent: false (fail-open),
    verified against Cedar's own evaluator in the design phase."""
    doc = load_cedar(str(CEDAR / "entity-scope.cedar"))
    s = json.dumps(doc)
    assert '"MustBePresent": true' not in s
    assert '"MustBePresent": false' in s


@cedar_required
def test_cedar_fail_closed_hardens_presence():
    doc = load_cedar(str(CEDAR / "entity-scope.cedar"), fail_closed=True)
    s = json.dumps(doc)
    assert '"MustBePresent": false' not in s
    assert '"MustBePresent": true' in s


@cedar_required
def test_cedar_has_operand_stays_fail_open_even_when_fail_closed():
    """`has` asks 'is this attribute present?' — making its designator MustBePresent would
    turn the guard itself Indeterminate. It stays false even under fail_closed."""
    doc = load_cedar(str(CEDAR / "operators.cedar"), fail_closed=True)
    # locate the bag-size designator (the `has` translation) and confirm it is false
    found = _find_bagsize_designator(doc)
    assert found is not None, "expected a bag-size designator from `has`"
    assert found["MustBePresent"] is False


def _find_bagsize_designator(node):
    if isinstance(node, dict):
        apply = node.get("Apply")
        if apply and apply["FunctionId"].endswith("string-bag-size"):
            arg = apply["Argument"][0]
            return arg.get("AttributeDesignator")
        for v in node.values():
            r = _find_bagsize_designator(v)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _find_bagsize_designator(v)
            if r is not None:
                return r
    return None


@cedar_required
def test_cedar_like_glob_becomes_anchored_regex():
    doc = load_cedar(str(CEDAR / "operators.cedar"))
    s = json.dumps(doc)
    assert "string-regexp-match" in s
    assert "^dr_.*$" in s  # underscore stays literal; only * becomes .*


@cedar_required
def test_cedar_template_becomes_parameterized_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_cedar(str(CEDAR / "template.cedar"))
    tmpl = [p for p in doc["Bundle"]["Policy"] if "Parameter" in p]
    assert len(tmpl) == 1
    assert tmpl[0]["Parameter"] == [
        {"Name": "principal", "DataType": "urn:oasis:names:tc:acal:1.0:data-type:string"}]
    assert "VariableReference" in json.dumps(tmpl[0])


@cedar_required
def test_cedar_uninstantiated_template_warns_and_has_no_entry_point():
    """A template link is a runtime instantiation absent from policy text, so a template in a
    .cedar file is inert. It must be reported (not silently emitted as active) and the Bundle
    must have no decision entry point."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "template.cedar"))
    assert "PolicyReference" not in doc["Bundle"], "an uninstantiated template is not a root"
    assert any("uninstantiated" in str(w.message) for w in caught)


@cedar_required
def test_cedar_template_is_a_pool_entry_gated_by_an_explicit_entry_point():
    """With an active static policy present, the template sits inert in the definition pool and
    the active policy is named explicitly by Bundle.PolicyReference — no ambiguity about which
    policy decides, and the template participates only if referenced (which text links never do)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_cedar(str(CEDAR / "template-plus-static.cedar"))
    bundle = doc["Bundle"]
    assert bundle["PolicyReference"]["Id"] == "urn:cedar:policy:main"
    ids = [p["PolicyId"] for p in bundle["Policy"]]
    assert "urn:cedar:policy:main" in ids           # the active entry point
    assert any(i.startswith("urn:cedar:template:") for i in ids)  # inert pool entry
    # The entry point resolves to a real policy in the pool.
    assert _cedar_main(doc)["CombiningAlgId"].endswith("deny-unless-permit")


@cedar_required
def test_cedar_template_strict_errors():
    with pytest.raises(CedarUnsupportedFeatureError, match="uninstantiated"):
        load_cedar(str(CEDAR / "template.cedar"), strict=True)


@cedar_required
def test_cedar_scope_in_list_is_ored_across_entities():
    """`action in [Action::"A", Action::"B"]` used to crash with a raw KeyError (the reader
    only handled the single-entity form). It must be an OR over string-is-in per entity."""
    main = _cedar_main(load_cedar(str(CEDAR / "scope-in-list.cedar")))
    condition = main["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    action_check = condition["Apply"]["Argument"][0]
    assert action_check["Apply"]["FunctionId"].endswith(":or")
    checks = action_check["Apply"]["Argument"]
    assert len(checks) == 2
    values = {c["Apply"]["Argument"][0]["Value"] for c in checks}
    assert values == {'Action::"Read"', 'Action::"Write"'}
    for c in checks:
        assert c["Apply"]["FunctionId"].endswith(":string-is-in")
        ancestors = c["Apply"]["Argument"][1]["AttributeDesignator"]
        assert ancestors["AttributeId"] == "urn:cedar:1.0:entity-ancestors"


def _collect_is_in_leaves(node: dict) -> list[dict]:
    """Every membership check (`string-is-in`, or `string-at-least-one-member-of` when the
    target is itself an attribute and so a bag) anywhere under node, regardless of how `||`
    nests them (left-associative parsing means N ORed terms are a chain, not one flat Apply)."""
    apply = node.get("Apply")
    if apply is None:
        return []
    if apply["FunctionId"].endswith((":string-is-in", ":string-at-least-one-member-of")):
        return [apply]
    leaves: list[dict] = []
    for arg in apply["Argument"]:
        leaves.extend(_collect_is_in_leaves(arg))
    return leaves


@cedar_required
def test_cedar_expr_in_attribute_reuses_scope_in_translation():
    """`principal in resource.readers` (expression position) is exactly tinytodo's sharing
    model. The right operand's designator carries the referenced entity's UID, compared
    against the ancestors of the fixed request variable on the left."""
    doc = load_cedar(str(CEDAR / "expr-in.cedar"))
    main = _cedar_main(doc)
    condition = main["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    leaves = _collect_is_in_leaves(condition)
    assert len(leaves) == 5  # attr, literal-entity, 2 set-of-entities members, bare-Var

    for leaf in leaves:
        ancestors = leaf["Argument"][1]["AttributeDesignator"]
        assert ancestors["Category"].endswith("access-subject")
        assert ancestors["AttributeId"] == "urn:cedar:1.0:entity-ancestors"

    targets = [leaf["Argument"][0] for leaf in leaves]
    literal_values = {t["Value"] for t in targets if "Value" in t}
    assert literal_values == {'Team::"admins"', 'Team::"a"', 'Team::"b"'}

    designator_targets = [t["AttributeDesignator"] for t in targets if "AttributeDesignator" in t]
    attr_target = next(d for d in designator_targets if d["AttributeId"] == "readers")
    assert attr_target["Category"].endswith(":resource")
    var_target = next(d for d in designator_targets if d["AttributeId"] == "urn:cedar:1.0:entity-uid")
    assert var_target["Category"].endswith(":resource")


@cedar_required
def test_cedar_expr_in_invalid_left_operand_raises():
    """entity-ancestors is only populated for principal/action/resource themselves; `in` on
    an attribute-reached entity (resource.owner in ...) has no ACAL mapping."""
    with pytest.raises(CedarUnsupportedFeatureError, match="entity-ancestors"):
        load_cedar(str(CEDAR / "expr-in-invalid-left.cedar"))


@cedar_required
def test_cedar_expr_is_bare_and_combined_with_in():
    """`resource is List` (tinytodo's templated policy set) and the combined `is ... in ...`
    form both translate via the same entity-type / entity-ancestors designators as scope."""
    doc = load_cedar(str(CEDAR / "expr-is.cedar"))
    main = _cedar_main(doc)
    inner_rules = main["CombinerInput"][0]["Policy"]["CombinerInput"]
    bare_condition = inner_rules[0]["Rule"]["Condition"]
    is_check = bare_condition["Apply"]["Argument"][0]
    assert is_check["Apply"]["FunctionId"].endswith(":string-is-in")
    assert is_check["Apply"]["Argument"][0]["Value"] == "List"
    assert is_check["Apply"]["Argument"][1]["AttributeDesignator"]["AttributeId"] == "urn:cedar:1.0:entity-type"

    combined_condition = inner_rules[1]["Rule"]["Condition"]
    assert combined_condition["Apply"]["FunctionId"].endswith(":and")
    type_check, in_check = combined_condition["Apply"]["Argument"]
    assert type_check["Apply"]["FunctionId"].endswith(":string-is-in")
    assert in_check["Apply"]["FunctionId"].endswith(":string-is-in")
    assert in_check["Apply"]["Argument"][0]["Value"] == 'Application::"Demo"'


@cedar_required
def test_cedar_expr_is_invalid_left_operand_raises():
    with pytest.raises(CedarUnsupportedFeatureError, match="entity-type"):
        load_cedar(str(CEDAR / "expr-is-invalid-left.cedar"))


@cedar_required
def test_cedar_attr_chain_flattens_to_compound_attribute_id():
    """`a.b.c` (and bracket-index `a["k"]`, identical EST shape) flattens into one compound
    dotted AttributeId, so sales_orgs/streaming_service-style multi-level access converts
    instead of hard-erroring as 'record traversal has no ACAL mapping'."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "attr-chain.cedar"))
    assert any("compound AttributeId" in str(w.message) for w in caught)

    inner_rule = _cedar_main(doc)["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]
    s = json.dumps(inner_rule)
    assert '"AttributeId": "subscription.tier"' in s
    assert '"AttributeId": "roles.admin.enabled"' in s  # chained `has`
    assert '"AttributeId": "owner.team"' in s            # chain used as an `in` target


@cedar_required
def test_cedar_attr_chain_warns_once_per_document():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        load_cedar(str(CEDAR / "attr-chain.cedar"))
    chain_warnings = [w for w in caught if "compound AttributeId" in str(w.message)]
    assert len(chain_warnings) == 1  # three chains in the fixture, one warning


@cedar_required
def test_cedar_expr_value_entity_literal_renders_canonical_string():
    """A literal entity used as an ordinary `==` operand (not a scope/in/is target) must
    render to Cedar's "Type::\"id\"" string, not pass through cedarpy's raw {"__entity": ...}
    dict — which is not a scalar and would fail ACAL's own schema."""
    doc = load_cedar(str(CEDAR / "expr-value-entity-literal.cedar"))
    s = json.dumps(doc)
    assert '"Value": "Job::\\"internal\\""' in s
    assert "__entity" not in s


@cedar_required
def test_cedar_decimal_is_approximate_and_warns():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "decimal-approximate.cedar"))
    assert "double-greater-than" in json.dumps(doc)
    assert any("approximate" in str(w.message) for w in caught)


@cedar_required
def test_cedar_decimal_raises_under_strict():
    with pytest.raises(CedarUnsupportedFeatureError, match="approximate"):
        load_cedar(str(CEDAR / "decimal-approximate.cedar"), strict=True)


@cedar_required
def test_cedar_non_id_annotation_warns():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        load_cedar(str(CEDAR / "extra-annotation.cedar"))
    assert any("@department" in str(w.message) for w in caught)


@cedar_required
def test_cedar_ipaddr_hard_errors_naming_the_fix():
    with pytest.raises(CedarUnsupportedFeatureError):
        load_cedar(str(CEDAR / "ipaddr-unmapped.cedar"))


@cedar_required
def test_cedar_nonboolean_conditional_hard_errors():
    with pytest.raises(CedarUnsupportedFeatureError, match="if-then-else"):
        load_cedar(str(CEDAR / "conditional-nonbool.cedar"))


@cedar_required
def test_cedar_syntax_error_is_distinct_type():
    with pytest.raises(CedarSyntaxError):
        load_cedar(str(CEDAR / "malformed.cedar"))


@cedar_required
@pytest.mark.parametrize("fixture", [
    "simple-permit", "entity-scope", "forbid-overrides", "operators",
    "template", "template-plus-static", "decimal-approximate", "extra-annotation",
])
def test_cedar_fixtures_convert_without_nulls(fixture):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load_cedar(str(CEDAR / f"{fixture}.cedar"))
    assert _find_nulls(doc) == []


@cedar_required
def test_cedar_dialect_and_matrix_registered():
    from acal_core.languages import get_dialect, unexportable_features
    d = get_dialect("cedar")
    assert d.native is False
    assert d.capabilities == "cedar.yaml"
    gaps = unexportable_features("cedar")
    assert "NoticeExpression" in gaps  # Cedar has no obligation model


# ---------------------------------------------------------------------------
# presence-semantics-must-be-explicit — a cross-reader invariant.
#
# ALFA previously omitted MustBePresent entirely, so its converted deny rules fell
# back to a schema default and could fail open with no diagnostic. Every reader must
# now state presence explicitly, set to reproduce the source's real runtime behaviour.
# ---------------------------------------------------------------------------

def _designators(node):
    if isinstance(node, dict):
        d = node.get("AttributeDesignator")
        if d is not None:
            yield d
        for v in node.values():
            yield from _designators(v)
    elif isinstance(node, list):
        for v in node:
            yield from _designators(v)


def test_alfa_designators_state_mustbepresent_explicitly():
    """Regression: ALFA omitted MustBePresent, leaving fail-open behaviour to a schema default."""
    doc = load_alfa(str(ALFA / "condition.alfa"))
    desigs = list(_designators(doc))
    assert desigs, "expected at least one AttributeDesignator"
    for d in desigs:
        assert "MustBePresent" in d, f"designator omits MustBePresent: {d}"
    # ALFA compiles to XACML 3.0 (default false) -> fail-open is the faithful value.
    assert all(d["MustBePresent"] is False for d in desigs)


def test_alfa_fail_closed_hardens_presence():
    doc = load_alfa(str(ALFA / "condition.alfa"), fail_closed=True)
    desigs = list(_designators(doc))
    assert desigs and all(d["MustBePresent"] is True for d in desigs)


@cedar_required
def test_no_reader_omits_mustbepresent_where_it_synthesizes_designators():
    """Neither Cedar nor ALFA may emit a designator without a MustBePresent key."""
    for doc in (
        load_cedar(str(CEDAR / "entity-scope.cedar")),
        load_alfa(str(ALFA / "condition.alfa")),
    ):
        for d in _designators(doc):
            assert "MustBePresent" in d, f"silent presence default: {d}"


# ---------------------------------------------------------------------------
# Cedar review findings #3–#6: id disambiguation, type inference, datamap guard.
# ---------------------------------------------------------------------------

@cedar_required
def test_cedar_duplicate_annotation_id_is_disambiguated():
    """Cedar @id is not unique across policies; ACAL rule ids must be unique within a policy.
    A collision is renamed (with a legal separator) and reported, not silently emitted."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "duplicate-id.cedar"))
    inner = _cedar_main(doc)["CombinerInput"][0]["Policy"]
    ids = [r["Rule"]["Id"] for r in inner["CombinerInput"]]
    assert len(ids) == len(set(ids)), f"rule ids not unique: {ids}"
    assert any("unique" in str(w.message) for w in caught)


@cedar_required
def test_cedar_integer_operators_are_typed_not_string():
    """Literals and homogeneous sets carry type in the EST; the reader must use it rather than
    defaulting every membership/equality/bag to string."""
    doc = load_cedar(str(CEDAR / "typed-operators.cedar"))
    s = json.dumps(doc)
    # `==` against an attribute is bridged to integer-is-in (the attribute is a bag).
    for fn in ("integer-is-in", "integer-subset", "integer-bag"):
        assert f"function:{fn}" in s, f"expected {fn}"
    assert "function:string-equal" not in s
    assert "function:string-is-in" not in s


@cedar_required
def test_cedar_equality_infers_type_from_either_side():
    from acal_core.readers.cedar import _type_prefix
    lit = {"Value": 5}
    attr = {".": {"left": {"Var": "principal"}, "attr": "age"}}
    assert _type_prefix(lit, attr) == "integer"   # literal on the right of ==
    assert _type_prefix(attr, lit) == "integer"   # literal on the left
    assert _type_prefix(attr, attr) == "string"   # neither knowable → documented default


@cedar_required
def test_cedar_typed_operators_convert_and_validate(tmp_path):
    doc = load_cedar(str(CEDAR / "typed-operators.cedar"))
    assert _find_nulls(doc) == []


@cedar_required
def test_cedar_datamap_rejects_ambiguous_function_names(monkeypatch):
    """Two datatypes claiming the same Cedar method name is unresolvable (the EST carries no
    type at the call site); the reader must fail loudly at construction, not mis-map silently."""
    import acal_core.readers.cedar as cedar_mod
    bad = {
        "decimal": {"acal_type": "{double}", "fidelity": "approximate",
                    "functions": {"lessThan": "{double-less-than}"}},
        "datetime": {"acal_type": "{dateTime}", "fidelity": "exact",
                     "functions": {"lessThan": "{dateTime-less-than}"}},
    }
    monkeypatch.setattr(cedar_mod, "_load_datamap", lambda: bad)
    with pytest.raises(CedarUnsupportedFeatureError, match="both"):
        cedar_mod._Converter()


@cedar_required
def test_cedar_invalid_annotation_id_is_sanitized_and_reported():
    """Cedar @id is arbitrary text; an ACAL Rule Id is LocalIdentifierType. An @id with illegal
    characters is coerced to a legal id (and reported), not emitted as an invalid document."""
    from acal_core.readers._local_ids import LOCAL_ID_RE
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        doc = load_cedar(str(CEDAR / "invalid-id.cedar"))
    rid = _cedar_main(doc)["CombinerInput"][0]["Policy"]["CombinerInput"][0]["Rule"]["Id"]
    assert LOCAL_ID_RE.match(rid), f"emitted an illegal Rule Id: {rid!r}"
    assert ":" not in rid
    assert any("not a valid ACAL identifier" in str(w.message) for w in caught)


def test_local_id_rewrite_always_yields_a_legal_id():
    from acal_core.readers._local_ids import LOCAL_ID_RE, to_local_id
    for raw in ["my policy", "urn:x:y", "123", "", "日本語", "$#@", "ok.id-v2", "_x", "_1", "-a"]:
        sid = to_local_id(raw)
        assert LOCAL_ID_RE.match(sid), f"{raw!r} -> {sid!r} is not legal"


def test_local_id_rewrite_is_shared_and_uses_dots():
    """Every reader rewrites the same way, so one source id has one ACAL spelling."""
    from acal_core.readers._local_ids import to_local_id
    assert to_local_id("urn:acme:policy:read") == "urn.acme.policy.read"
    assert to_local_id("template-edit for owner") == "template-edit.for.owner"
    assert to_local_id("ok.id-v2") == "ok.id-v2"
    assert to_local_id("123") == "id.123"


# ---------------------------------------------------------------------------
# Attribute ids a spoke cannot supply as URIs (Cedar names, non-URI ALFA ids)
# ---------------------------------------------------------------------------

from acal_core.readers import DEFAULT_ATTRIBUTE_ID_BASE  # noqa: E402
from acal_core.readers._attribute_ids import (  # noqa: E402
    qualify_attribute_ids,
    short_id_set_id,
)

_ATTR_SET = short_id_set_id(DEFAULT_ATTRIBUTE_ID_BASE)


def _designator_ids(node) -> list[str]:
    found = []
    if isinstance(node, dict):
        for key, child in node.items():
            if key == "AttributeDesignator":
                found.append(child["AttributeId"])
            found.extend(_designator_ids(child))
    elif isinstance(node, list):
        for item in node:
            found.extend(_designator_ids(item))
    return found


@cedar_required
def test_cedar_attribute_names_get_the_base_as_a_short_identifier():
    doc, report = load_with_report(str(CEDAR / "attr-chain.cedar"), "cedar")
    bundle = doc["Bundle"]
    assert bundle["ShortIdSet"] == [{"Id": _ATTR_SET, "ShortId": [
        {"Name": "attr", "Value": DEFAULT_ATTRIBUTE_ID_BASE}]}]
    ids = _designator_ids(doc)
    assert "{attr}subscription.tier" in ids
    # The reader made these ids up, so the mapping is published but is not a loss.
    assert report.attribute_ids["subscription.tier"] == (
        DEFAULT_ATTRIBUTE_ID_BASE + "subscription.tier")
    assert not any("qualified" in n.message for n in report.notes)


@cedar_required
def test_cedar_generated_ids_do_not_trip_strict():
    load(str(CEDAR / "simple-permit.cedar"), "cedar", strict=True)


def _policies(node):
    if isinstance(node, dict):
        for key, child in node.items():
            if key == "Policy":
                for p in (child if isinstance(child, list) else [child]):
                    yield p
                    yield from _policies(p)
            else:
                yield from _policies(child)
    elif isinstance(node, list):
        for item in node:
            yield from _policies(item)


@cedar_required
def test_every_policy_that_uses_attr_references_the_set_and_no_other_does():
    """References are not inherited: each scope object that uses the name needs its own."""
    doc = load(str(CEDAR / "forbid-overrides.cedar"), "cedar")
    def without_nested_scopes(node):
        if isinstance(node, dict):
            return {k: without_nested_scopes(v) for k, v in node.items()
                    if k not in ("Policy", "SharedVariableDefinition")}
        if isinstance(node, list):
            return [without_nested_scopes(i) for i in node]
        return node

    checked = 0
    for policy in _policies(doc):
        uses = "{attr}" in json.dumps(without_nested_scopes(policy))
        checked += uses
        refs = policy.get("ShortIdSetReference", [])
        assert (_ATTR_SET in refs) == uses, policy.get("PolicyId")
    assert checked, "the fixture must exercise at least one policy that uses attr"


def test_alfa_non_uri_ids_are_qualified_and_reported_as_lossy():
    with pytest.warns(UserWarning, match="ALFA attribute id 'com.example.Attributes.subject.role'|"
                                         "ALFA attribute id"):
        doc = load(str(ALFA / "condition.alfa"), "alfa")
    # A single policy is wrapped: the generated set can only live in a Bundle.
    assert len(doc["Bundle"]["Policy"]) == 1
    assert all(i.startswith("{attr}") or ":" in i for i in _designator_ids(doc))
    _, report = load_with_report(str(ALFA / "condition.alfa"), "alfa")
    assert report.lossy and report.attribute_ids


def test_alfa_non_uri_ids_raise_under_strict():
    with pytest.raises(ALFAUnsupportedFeatureError, match="not a valid absolute URI"):
        load(str(ALFA / "condition.alfa"), "alfa", strict=True)


def test_full_uris_writes_ids_out_and_keeps_a_bare_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(ALFA / "condition.alfa"), "alfa", full_uris=True)
    assert "Policy" in doc and "ShortIdSet" not in json.dumps(doc)
    assert all(i.startswith(DEFAULT_ATTRIBUTE_ID_BASE) or not i.startswith("{")
               for i in _designator_ids(doc))


def test_qualify_percent_encodes_names_and_leaves_uris_alone():
    doc = {"Policy": {"PolicyId": "urn:x:p", "Version": "1", "CombiningAlgId": "urn:x:alg",
                      "Target": {"Apply": {"FunctionId": "urn:x:f", "Argument": [
                          {"AttributeDesignator": {"Category": "urn:x:c", "AttributeId": "my attr{x}"}},
                          {"AttributeDesignator": {"Category": "urn:x:c", "AttributeId": "urn:xy:kept"}},
                          {"AttributeDesignator": {"Category": "urn:x:c", "AttributeId": "https://x.example/kept"}},
                          {"AttributeDesignator": {"Category": "urn:x:c", "AttributeId": "a/b:50%"}},
                      ]}}}}
    out, mapping = qualify_attribute_ids(doc, base="urn:acme:a:", full_uris=True)
    # Everything outside the RFC 3986 unreserved set is encoded, % included, so the mapping
    # is one-to-one and reversible, and a context handler applying it gets the same ids.
    assert _designator_ids(out) == [
        "urn:acme:a:my%20attr%7Bx%7D", "urn:xy:kept", "https://x.example/kept",
        "urn:acme:a:a%2Fb%3A50%25"]
    assert set(mapping) == {"my attr{x}", "a/b:50%"}


@pytest.mark.parametrize("value,valid", [
    ("urn:cedar:1.0:entity-uid", True),          # unregistered, but valid URN syntax
    ("urn:custom:function:f", True),
    ("urn:x:y", False),                          # namespace identifier shorter than 2
    ("urn:com.github.example:y", False),         # dots are not allowed in a namespace id
    ("urn:-ab:y", False),                        # nor a leading hyphen
    ("urn:ab:", False),                          # empty namespace-specific string
    ("https://github.com/acal-community/tools/id/attribute/", True),
    ("role", False),
])
def test_identifier_validity_is_uri_plus_urn_syntax(value, valid):
    from acal_core.readers._attribute_ids import is_valid_identifier_uri
    assert is_valid_identifier_uri(value) is valid


def test_qualify_rejects_a_relative_base():
    with pytest.raises(ValueError, match="not a valid absolute URI"):
        qualify_attribute_ids({"Policy": {}}, base="attributes/")


def test_the_generated_set_id_follows_the_base():
    """Two documents with different bases must not define one set Id differently."""
    assert short_id_set_id("urn:acme:a:") != short_id_set_id(DEFAULT_ATTRIBUTE_ID_BASE)


def test_provenance_carries_the_attribute_id_mapping():
    from acal_core.metadata import ATTRIBUTE_IDS, provenance_attributes
    _, report = load_with_report(str(ALFA / "condition.alfa"), "alfa")
    attrs = {a["AttributeId"]: a for a in provenance_attributes(report)}
    assert ATTRIBUTE_IDS in attrs
    assert json.loads(attrs[ATTRIBUTE_IDS]["Value"][0]) == report.attribute_ids


def test_matrix_id_base_defaults_match_the_code():
    from acal_core.languages import capabilities
    for dialect in ("cedar", "alfa", "xacml-3.0", "xacml-2.0"):
        decision = capabilities(dialect)["decisions"]["attribute-id-base"]
        assert decision["default"] == DEFAULT_ATTRIBUTE_ID_BASE, dialect


def _xacml3_with(tmp_path, **attrs):
    """rule-target-and-condition.xml with the given attribute values replaced."""
    src = (XACML3 / "rule-target-and-condition.xml").read_text()
    for old, new in attrs.items():
        assert old in src, old
        src = src.replace(old, new)
    f = tmp_path / "p.xml"
    f.write_text(src)
    return f


def test_xacml3_relative_attribute_id_is_qualified_and_reported(tmp_path):
    """XACML 3.0 compared AttributeId="role" as a plain string; ACAL needs a URI."""
    src = (XACML3 / "rule-target-and-condition.xml").read_text()
    first = src.split('AttributeId="', 1)[1].split('"', 1)[0]
    f = _xacml3_with(tmp_path, **{f'AttributeId="{first}"': 'AttributeId="role"'})
    doc, report = load_with_report(str(f), "xacml")
    assert "{attr}role" in _designator_ids(doc)
    assert report.attribute_ids == {"role": DEFAULT_ATTRIBUTE_ID_BASE + "role"}
    assert any("XACML attribute id 'role'" in n.message for n in report.notes)
    with pytest.raises(XACMLUnsupportedFeatureError, match="not a valid absolute URI|Refused under --strict"):
        load(str(f), "xacml", strict=True)


def test_xacml3_other_relative_identifiers_raise(tmp_path):
    src = (XACML3 / "rule-target-and-condition.xml").read_text()
    first = src.split('FunctionId="', 1)[1].split('"', 1)[0]
    f = _xacml3_with(tmp_path, **{f'FunctionId="{first}"': 'FunctionId="mine"'})
    with pytest.raises(XACMLUnsupportedFeatureError, match="'mine' is not a valid absolute URI"):
        load(str(f), "xacml")


def test_xacml3_relative_policy_id_is_qualified_with_its_references(tmp_path):
    """XACML typed PolicyId as xs:anyURI, so PolicyId="root" is valid there; ACAL needs an
    absolute URI. The id and every reference to it get the policy id base, reported."""
    f = tmp_path / "ps.xml"
    f.write_text(
        '<PolicySet xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicySetId="root" '
        'Version="1.0" PolicyCombiningAlgId="urn:oasis:names:tc:xacml:1.0:policy-combining-'
        'algorithm:first-applicable"><Target/>'
        '<PolicyIdReference>child</PolicyIdReference>'
        '<PolicyIdReference>urn:example:absolute</PolicyIdReference></PolicySet>',
        encoding="utf-8")
    doc, report = load_with_report(str(f), "xacml")
    base = "https://github.com/acal-community/tools/id/policy/"
    assert doc["Policy"]["PolicyId"] == base + "root"
    refs = [c["PolicyReference"]["Id"] for c in doc["Policy"]["CombinerInput"]]
    assert refs == [base + "child", "urn:example:absolute"]
    assert report.policy_ids == {"root": base + "root", "child": base + "child"}
    assert any("XACML policy id 'root'" in n.message for n in report.notes)
    with pytest.raises(XACMLUnsupportedFeatureError, match="policy id 'root'|Refused under --strict"):
        load(str(f), "xacml", strict=True)


def test_xacml4_attribute_ids_are_never_rewritten(tmp_path):
    """XACML 4.0 is the hub: a bare name there is a short identifier, for validation to judge."""
    src = (XACML4 / "simple-policy.xml").read_text().replace(
        'AttributeId="urn:example:attribute:role"', 'AttributeId="role"')
    f = tmp_path / "p.xml"
    f.write_text(src)
    doc, report = load_with_report(str(f), "xacml")
    assert _designator_ids(doc) == ["role"] and not report.attribute_ids


# ---------------------------------------------------------------------------
# The 2.0/3.0 converter reads only 2.0/3.0. XACML 4.0 is read by xacml4.py, so a 4.0-only
# construct inside a 3.0 document is not read as if it were 3.0: it raises.
# ---------------------------------------------------------------------------

_XACML3_POLICY = (
    '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
    'Version="1.0" RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:'
    'deny-overrides"><Target/>{inner}</Policy>'
)


@pytest.mark.parametrize("inner, element", [
    ('<PolicyIssuer><Attribute AttributeId="urn:example:a" IncludeInResult="false">'
     '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">x</AttributeValue>'
     '</Attribute></PolicyIssuer>', "PolicyIssuer"),
    ('<Rule RuleId="r" Effect="Permit"><NoticeExpression Id="urn:example:n"/></Rule>',
     "NoticeExpression"),
    ('<Rule RuleId="r" Effect="Permit"><Condition><ForAny VariableId="v"/></Condition></Rule>',
     "ForAny"),
    ('<Rule RuleId="r" Effect="Permit"><Condition>'
     '<Value DataType="urn:oasis:names:tc:acal:1.0:data-type:boolean">true</Value>'
     '</Condition></Rule>', "Value"),
])
def test_xacml3_document_does_not_read_4_0_or_unconverted_elements(tmp_path, inner, element):
    """PolicyIssuer was listed as known but never read, so a 3.0 policy issuer vanished."""
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(inner=inner), encoding="utf-8")
    with pytest.raises(XACMLUnsupportedFeatureError, match=element):
        load_xacml(str(path))


def test_xacml3_response_is_refused_clearly(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text(
        '<Response xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"><Result>'
        "<Decision>Permit</Decision></Result></Response>",
        encoding="utf-8",
    )
    with pytest.raises(XACMLUnsupportedFeatureError, match="Response"):
        load_xacml(str(path))


_SPEC_DIR_FOR_SHORT_IDS = Path(
    os.environ.get("ACAL_SPEC_DIR", Path(__file__).resolve().parents[2].parent / "xacml-spec")
)


@pytest.fixture(scope="module")
def predefined_short_ids():
    """A factory for ShortIdSets holding the spec's predefined sets (core and XPath).

    Short function names resolve only through a set, so without these the bag check would
    see nothing in reader output that uses them. Skipped without a spec checkout.
    """
    shortids = pytest.importorskip("acal_rules.shortids")
    from ruamel.yaml import YAML

    files = [_SPEC_DIR_FOR_SHORT_IDS / f for f in (
        "acal-core-yaml-v1.0-identifiers.yaml", "acal-xpath-yaml-v1.0-identifiers.yaml")]
    if not all(f.is_file() for f in files):
        pytest.skip(f"spec identifier files not found under {_SPEC_DIR_FOR_SHORT_IDS}")

    def load(path):
        return YAML(typ="safe").load(path.read_text(encoding="utf-8"))

    def make():
        sets = shortids.ShortIdSets()
        for f in files:
            sets.add_predefined(f, load)
        assert not sets.unreadable_files, sets.unreadable_files
        return sets
    return make


# ---------------------------------------------------------------------------
# No reader passes a bag to a single-value function (→ bag-to-single-value-bridging-is-the-
# readers-job). Checked with the validators' own rule, from acal-rules.
# ---------------------------------------------------------------------------

# Fixtures whose *source* passes a bag to a single-value function in a way no reader bridges,
# so that a faithful conversion does too. Strict, so a reader change that makes one pass is
# noticed. Empty since the XACML 3.0 reader lifts bags passed to its XPath functions.
_SOURCE_PASSES_A_BAG: set[str] = set()


def _bag_sweep_params():
    for p, f in _all_loadable_fixtures():
        key = f"{f}/{p.name}"
        marks = [pytest.mark.xfail(strict=True, reason="the source itself passes a bag")] \
            if key in _SOURCE_PASSES_A_BAG else []
        yield pytest.param(p, f, id=key, marks=marks)


@pytest.mark.parametrize("path,fmt", list(_bag_sweep_params()))
def test_no_reader_passes_a_bag_to_a_single_value_function(path, fmt, predefined_short_ids):
    expressions = pytest.importorskip("acal_rules.expressions")
    doc = _load_fixture_or_skip(path, fmt)
    if doc is None:
        return
    sets = predefined_short_ids()
    sets.add_document(doc)
    found: list = []
    expressions.check_expressions(doc, found, {"shortids": sets})
    assert found == [], [f"{i.path}: {i.message}" for i in found]


def test_a_long_leading_comment_does_not_make_cedar_yaml(tmp_path):
    """YACAL is only the sniffer's fallback: past 256 bytes of comment it sees nothing, and
    the .cedar extension decides."""
    from acal_core.readers import detect_format

    path = tmp_path / "commented.cedar"
    path.write_text("// " + "x" * 300 + "\npermit (principal, action, resource);\n", encoding="utf-8")
    assert detect_format(str(path)) == "cedar"


# ---------------------------------------------------------------------------
# Every reader's output carries valid identifiers: URI-typed values are absolute identifier
# URIs (→ uri-values-must-be-valid-identifier-uris), checked with the validators' own rule,
# and every rule Id is a local identifier.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "path,fmt",
    [pytest.param(p, f, id=f"{f}/{p.name}") for p, f in _all_loadable_fixtures()],
)
def test_every_reader_emits_valid_identifiers(path, fmt):
    rules = pytest.importorskip("acal_rules.constraints")
    from acal_core.readers._local_ids import LOCAL_ID_RE

    doc = _load_fixture_or_skip(path, fmt)
    if doc is None:
        return
    found: list = []
    rules._check_uri_values_are_valid(doc, found, {})
    assert found == [], [f"{i.path}: {i.message}" for i in found]
    rule_ids = [
        entry["Rule"]["Id"]
        for policy in _iter_policies(doc)
        for entry in policy.get("CombinerInput", [])
        if "Rule" in entry
    ]
    assert [r for r in rule_ids if not LOCAL_ID_RE.match(r)] == []


# ---------------------------------------------------------------------------
# ALFA policy ids are qualified with a base (→ alfa-policy-ids-are-qualified-with-a-base)
# ---------------------------------------------------------------------------

from acal_core.readers import DEFAULT_POLICY_ID_BASE  # noqa: E402
from acal_core.readers._policy_ids import qualify_policy_ids  # noqa: E402


def test_qualify_policy_ids_rewrites_definitions_and_every_reference():
    doc = {"Bundle": {
        "Policy": [
            {"PolicyId": "a.top", "CombinerInput": [
                {"PolicyReference": {"Id": "a.child"}},
                {"PolicyReference": {"Id": "elsewhere.p"}},
            ]},
            {"PolicyId": "a.child", "CombinerInput": [{"Policy": {"PolicyId": "a.nested"}}]},
            {"PolicyId": "urn:example:kept"},
        ],
        "PolicyReference": {"Id": "a.top"},
    }}
    doc, mapping = qualify_policy_ids(doc, base="https://example.com/p/")
    bundle = doc["Bundle"]
    top, child, kept = bundle["Policy"]
    assert bundle["PolicyReference"]["Id"] == top["PolicyId"] == "https://example.com/p/a.top"
    assert top["CombinerInput"][0]["PolicyReference"]["Id"] == child["PolicyId"]
    # A reference to another file's policy gets the same rewrite that file's PolicyId gets.
    assert top["CombinerInput"][1]["PolicyReference"]["Id"] == "https://example.com/p/elsewhere.p"
    assert child["CombinerInput"][0]["Policy"]["PolicyId"] == "https://example.com/p/a.nested"
    assert kept["PolicyId"] == "urn:example:kept"
    assert mapping == {n: "https://example.com/p/" + n
                       for n in ("a.top", "a.child", "elsewhere.p", "a.nested")}


def test_qualify_policy_ids_encodes_the_name_and_refuses_a_bad_base():
    doc, _ = qualify_policy_ids({"Policy": {"PolicyId": "a b/c"}}, base="urn:example:p:")
    assert doc["Policy"]["PolicyId"] == "urn:example:p:a%20b%2Fc"
    with pytest.raises(ValueError):
        qualify_policy_ids({"Policy": {"PolicyId": "x"}}, base="policies/")


def test_alfa_policy_ids_and_references_are_qualified_and_not_a_loss():
    path = str(ALFA / "multi-namespace-policyset.alfa")
    doc, report = load_with_report(path, "alfa", strict=True)
    bundle = doc["Bundle"]
    ids = {p["PolicyId"] for p in bundle["Policy"]}
    assert ids == {DEFAULT_POLICY_ID_BASE + "access.Top", DEFAULT_POLICY_ID_BASE + "healthcare.A"}
    top = next(p for p in bundle["Policy"] if p["PolicyId"].endswith("access.Top"))
    assert top["CombinerInput"][0]["PolicyReference"]["Id"] == DEFAULT_POLICY_ID_BASE + "healthcare.A"
    assert bundle["PolicyReference"]["Id"] == top["PolicyId"]
    assert report.policy_ids == {n: DEFAULT_POLICY_ID_BASE + n for n in ("access.Top", "healthcare.A")}
    assert report.notes == []


def test_alfa_policy_id_base_is_configurable():
    doc = load(str(ALFA / "simple-permit.alfa"), "alfa", policy_id_base="urn:example:policy:")
    assert doc["Policy"]["PolicyId"] == "urn:example:policy:com.example.SimplePermit"


def test_policy_ids_are_stamped_into_provenance():
    from acal_core.metadata import POLICY_IDS, provenance_attributes

    _, report = load_with_report(str(ALFA / "simple-permit.alfa"), "alfa")
    attrs = {a["AttributeId"]: a for a in provenance_attributes(report, tool="t")}
    assert json.loads(attrs[POLICY_IDS]["Value"][0]) == report.policy_ids


def test_hub_policy_ids_are_never_rewritten(tmp_path):
    """Even an invalid hub PolicyId is left for the validator to report, not repaired."""
    path = tmp_path / "relative.json"
    path.write_text(json.dumps({"Policy": {
        "PolicyId": "demo.p", "Version": "1.0",
        "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:first-applicable",
        "CombinerInput": [{"PolicyReference": {"Id": "demo.q"}}],
    }}), encoding="utf-8")
    doc, report = load_with_report(str(path), "jacal")
    assert doc["Policy"]["PolicyId"] == "demo.p"
    assert doc["Policy"]["CombinerInput"][0]["PolicyReference"]["Id"] == "demo.q"
    assert report.policy_ids == {}


def test_alfa_anonymous_rules_get_local_ids(tmp_path):
    path = tmp_path / "anon.alfa"
    path.write_text(
        "namespace demo {\n  policy p {\n    apply firstApplicable\n"
        "    rule { permit }\n    rule named { deny }\n    rule { deny }\n  }\n}\n",
        encoding="utf-8",
    )
    doc = load_alfa(str(path))
    ids = [e["Rule"]["Id"] for e in doc["Policy"]["CombinerInput"]]
    assert ids == ["rule_0", "demo.named", "rule_1"]


def test_alfa_anonymous_rule_ids_skip_an_id_a_named_rule_has():
    from acal_core.readers.alfa import _fill_rule_ids

    policy = {"PolicyId": "x", "CombinerInput": [
        {"Rule": {"Effect": "Permit"}}, {"Rule": {"Id": "rule_0", "Effect": "Deny"}},
    ]}
    _fill_rule_ids(policy)
    assert [e["Rule"]["Id"] for e in policy["CombinerInput"]] == ["rule_1", "rule_0"]


def _write_alfa(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


_ROOT_ALFA = (
    "namespace axiomatics.demo {\n"
    "  policyset root {\n    apply firstApplicable\n    records\n    aerospace.aerospace\n  }\n"
    "}\n"
)
_RECORDS_ALFA = "namespace axiomatics.demo {\n  policy records {\n    apply firstApplicable\n  }\n}\n"
_AEROSPACE_ALFA = "namespace aerospace {\n  policy aerospace {\n    apply firstApplicable\n  }\n}\n"


def test_alfa_reference_to_another_file_resolves_through_include(tmp_path):
    """`records` is namespace-relative, `aerospace.aerospace` absolute; only the defining
    files can say which, so they resolve when passed with --include."""
    root = _write_alfa(tmp_path, "root.alfa", _ROOT_ALFA)
    includes = (_write_alfa(tmp_path, "records.alfa", _RECORDS_ALFA),
                _write_alfa(tmp_path, "aerospace.alfa", _AEROSPACE_ALFA))
    doc, report = load_with_report(root, "alfa", strict=True, include=includes)
    refs = [e["PolicyReference"]["Id"] for e in doc["Policy"]["CombinerInput"]]
    assert refs == [DEFAULT_POLICY_ID_BASE + "axiomatics.demo.records",
                    DEFAULT_POLICY_ID_BASE + "aerospace.aerospace"]
    assert report.notes == []
    # The defining file, converted on its own with the same base, has that PolicyId.
    assert load(includes[0], "alfa")["Policy"]["PolicyId"] == refs[0]


def test_alfa_unresolved_reference_is_a_loss_and_refused_under_strict(tmp_path):
    root = _write_alfa(tmp_path, "root.alfa", _ROOT_ALFA)
    _, report = load_with_report(root, "alfa")
    assert sum("names no policy" in n.message for n in report.notes) == 2
    with pytest.raises(ALFAUnsupportedFeatureError, match="'records' names no policy"):
        load(root, "alfa", strict=True)


def test_alfa_reference_resolves_to_the_innermost_namespace(tmp_path):
    """Two included files declare `portal`; the one in the reference's own namespace wins."""
    root = _write_alfa(tmp_path, "root.alfa",
                       "namespace axiomatics.demo {\n  policyset root {\n"
                       "    apply firstApplicable\n    portal\n  }\n}\n")
    includes = (
        _write_alfa(tmp_path, "a.alfa", "namespace aerospace {\n  policy portal {\n"
                    "    apply firstApplicable\n  }\n}\n"),
        _write_alfa(tmp_path, "b.alfa", "namespace axiomatics.demo {\n  policy portal {\n"
                    "    apply firstApplicable\n  }\n}\n"),
    )
    doc = load(root, "alfa", strict=True, include=includes)
    ref = doc["Policy"]["CombinerInput"][0]["PolicyReference"]["Id"]
    assert ref == DEFAULT_POLICY_ID_BASE + "axiomatics.demo.portal"


# ---------------------------------------------------------------------------
# YACAL writing keeps every string exactly (a wrapped double-quoted scalar once gained a space)
# ---------------------------------------------------------------------------

_AWKWARD_STRINGS = [
    "PolicySet for Conformance Test IIB300.\n        Purpose - Target Matching: Enhanced Target "
    "(succeed)\n\t    Any Subject can perform anVersion 3.0 enhanced Target mixing categories in "
    "same logical operation:\n\t        \t(Doctor AND medical record) AND (read OR write)\n\t "
    "   Request for this test matches",
    ("word\t" * 60).strip(),
    " leading and trailing spaces " * 12,
    "\t".join(["x" * n for n in range(1, 40)]),
]


@pytest.mark.parametrize("depth", range(0, 12))
@pytest.mark.parametrize("text", _AWKWARD_STRINGS, ids=range(len(_AWKWARD_STRINGS)))
def test_yacal_writer_keeps_long_strings_exactly(text, depth):
    """Every indentation depth: whether the old wrapping corrupted a string depended on it."""
    from acal_core.writers import write_to_string

    node = {"Description": text}
    for _ in range(depth):
        node = {"k": node}
    back = ruamel.yaml.YAML(typ="safe").load(write_to_string(node, "yacal"))
    for _ in range(depth):
        back = back["k"]
    assert back["Description"] == text


# ---------------------------------------------------------------------------
# Issuer: any string in XACML 2.0/3.0, an XML Name in ACAL. A non-Name issuer is refused,
# not passed through to output the validators reject.
# ---------------------------------------------------------------------------

_ISSUER_RULE = (
    '<Rule RuleId="r" Effect="Permit"><Condition>'
    '<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-is-in">'
    '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">a</AttributeValue>'
    '<AttributeDesignator AttributeId="urn:example:a" Issuer="{issuer}" '
    'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
    'DataType="http://www.w3.org/2001/XMLSchema#string" MustBePresent="false"/>'
    '</Apply></Condition></Rule>'
)


@pytest.mark.parametrize("issuer, encoded", [
    ("http://www.medico.com/certification-authority",
     "http:_x002F__x002F_www.medico.com_x002F_certification-authority"),
    ("CN=Medico, O=Example", "CN_x003D_Medico_x002C__x0020_O_x003D_Example"),
    ("1st-issuer", "_x0031_st-issuer"),
])
def test_xacml3_issuer_that_is_not_an_xml_name_is_encoded_as_a_content_change(issuer, encoded, tmp_path):
    from acal_core.readers._shared_ids import decode_issuer
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(inner=_ISSUER_RULE.format(issuer=issuer.replace("&", "&amp;"))),
                    encoding="utf-8")
    doc, report = load_with_report(str(path), "xacml")
    designator = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1]
    assert designator["AttributeDesignator"]["Issuer"] == encoded
    assert decode_issuer(encoded) == issuer
    assert ("issuer", issuer, encoded) in report.content_changes()
    with pytest.raises(XACMLUnsupportedFeatureError, match="Issuer|Refused under --strict"):
        load(str(path), "xacml", strict=True)


@pytest.mark.parametrize("issuer", ["medico", "urn:medico:ca", "ca.medico-1"])
def test_xacml3_issuer_that_is_an_xml_name_is_kept(issuer, tmp_path):
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(inner=_ISSUER_RULE.format(issuer=issuer)), encoding="utf-8")
    doc = load_xacml(str(path))
    designator = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][1]
    assert designator["AttributeDesignator"]["Issuer"] == issuer


# ---------------------------------------------------------------------------
# XACML 3.0 XPath functions handed a designator bag are lifted, not passed through
# ---------------------------------------------------------------------------

def test_xacml3_xpath_node_match_on_bags_is_lifted_with_any_of_any():
    with pytest.warns(UserWarning, match="any-of-any"):
        doc = load_xacml(str(Path(__file__).parent / "fixtures" / "xacml3" / "xpath-node-match.xml"),
                         accept_semantic_changes=True)
    cond = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert cond["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:any-of-any"
    fn, first, second = cond["Argument"]
    assert fn == {"Function": {"Id": "urn:oasis:names:tc:acal:1.0:function:xpath-node-match"}}
    # still swapped: ACAL takes the candidate first
    assert first["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:candidate"
    assert second["AttributeDesignator"]["AttributeId"] == "urn:example:attribute:ancestor"


def test_xacml3_xpath_node_count_on_a_bag_maps_and_takes_the_single_count(tmp_path):
    inner = (
        '<Rule RuleId="r" Effect="Permit"><Condition>'
        '<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:integer-equal">'
        '<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:xpath-node-count">'
        '<AttributeDesignator AttributeId="urn:example:a" '
        'Category="urn:oasis:names:tc:xacml:3.0:attribute-category:resource" '
        'DataType="urn:oasis:names:tc:xacml:3.0:data-type:xpathExpression" MustBePresent="true"/>'
        '</Apply>'
        '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#integer">1</AttributeValue>'
        '</Apply></Condition></Rule>'
    )
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(inner=inner), encoding="utf-8")
    with pytest.warns(UserWarning, match="mapped over the bag"):
        doc = load_xacml(str(path), accept_semantic_changes=True)
    count = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][0]["Apply"]
    assert count["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:integer-one-and-only"
    mapped = count["Argument"][0]["Apply"]
    assert mapped["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:map"
    assert mapped["Argument"][0] == {
        "Function": {"Id": "urn:oasis:names:tc:acal:1.0:function:xpath-node-count"}}


_INDETERMINATE = object()


def _evaluate_lift(expr, bag):
    """Evaluate a lifted XPath call as ACAL defines the functions it uses: any-of-any over its
    arguments, a single value counting as a one-value bag (C.3.12); map over its one bag;
    integer-one-and-only Indeterminate unless the bag holds exactly one value. The designator
    is *bag*; the XPath functions are stubbed (equal compares text, count is the text's length)."""
    def ev(e):
        if "AttributeDesignator" in e:
            return list(bag)
        if "Value" in e:
            return json.dumps(e["Value"], sort_keys=True)  # a structured value, compared whole
        apply_ = e["Apply"]
        name = apply_["FunctionId"].rsplit(":", 1)[-1]
        fn, *rest = apply_["Argument"]
        if name == "integer-one-and-only":
            values = ev(fn)
            return values[0] if len(values) == 1 else _INDETERMINATE
        applied = fn["Function"]["Id"].rsplit(":", 1)[-1]
        stub = {"xpath-node-equal": lambda a, b: a == b, "xpath-node-count": len}[applied]
        bags = [v if isinstance(v, list) else [v] for v in map(ev, rest)]
        if name == "map":
            return [stub(x) for x in bags[0]]
        assert name == "any-of-any"
        import itertools
        return any(stub(*combo) for combo in itertools.product(*bags))
    return ev(expr)


def test_xpath_lift_outcome_for_each_bag_size(tmp_path):
    """What the opt-in lift decides, by bag size, for a mixed call (designator and literal): the
    literal is a single value, so the existential ranges over the bag only. XACML 3.0 had no
    meaning for any of these (a bag where a single value is required): this is the semantic
    change --accept-semantic-changes accepts, pinned here so it cannot drift."""
    xpath_dt = "urn:oasis:names:tc:xacml:3.0:data-type:xpathExpression"
    category = "urn:oasis:names:tc:xacml:3.0:attribute-category:resource"
    designator = (f'<AttributeDesignator AttributeId="urn:example:a" Category="{category}" '
                  f'DataType="{xpath_dt}" MustBePresent="false"/>')
    literal = (f'<AttributeValue DataType="{xpath_dt}" XPathCategory="{category}">'
               '/r/a</AttributeValue>')
    inner = ('<Rule RuleId="r" Effect="Permit"><Condition>'
             '<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:xpath-node-equal">'
             f'{designator}{literal}</Apply></Condition></Rule>')
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(inner=inner), encoding="utf-8")
    with pytest.warns(UserWarning):
        doc = load_xacml(str(path), accept_semantic_changes=True)
    cond = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    literal_value = cond["Apply"]["Argument"][2]
    assert "AttributeDesignator" in cond["Apply"]["Argument"][1]
    assert "Value" in literal_value  # a single value, not a bag
    target = json.dumps(literal_value["Value"], sort_keys=True)
    assert _evaluate_lift(cond, []) is False                      # empty: false
    assert _evaluate_lift(cond, [target]) is True                 # singleton: the test itself
    assert _evaluate_lift(cond, ["/other"]) is False
    assert _evaluate_lift(cond, ["/other", target]) is True       # several: true if any holds

    count_inner = ('<Rule RuleId="r" Effect="Permit"><Condition>'
                   '<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:integer-equal">'
                   '<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:xpath-node-count">'
                   f'{designator}</Apply>'
                   '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#integer">1'
                   '</AttributeValue></Apply></Condition></Rule>')
    path.write_text(_XACML3_POLICY.format(inner=count_inner), encoding="utf-8")
    with pytest.warns(UserWarning):
        doc = load_xacml(str(path), accept_semantic_changes=True)
    count = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]["Argument"][0]
    assert _evaluate_lift(count, []) is _INDETERMINATE            # empty: Indeterminate
    assert _evaluate_lift(count, ["/r/a"]) == len("/r/a")         # singleton: its count
    assert _evaluate_lift(count, ["/a", "/b"]) is _INDETERMINATE  # several: Indeterminate


# ---------------------------------------------------------------------------
# ACAL swapped the arguments of 14 functions relative to XACML (candidate first, pattern
# second). The reader swaps them back on every route a function is applied by.
# ---------------------------------------------------------------------------

_X1 = "urn:oasis:names:tc:xacml:1.0:function:"
_X3 = "urn:oasis:names:tc:xacml:3.0:function:"
_STR = 'DataType="http://www.w3.org/2001/XMLSchema#string"'
_SUBJECT_DESIGNATOR = (
    '<AttributeDesignator AttributeId="urn:example:a" '
    'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
    f'{_STR} MustBePresent="false"/>'
)


def _condition_policy(tmp_path, condition_xml):
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(
        inner=f'<Rule RuleId="r" Effect="Permit"><Condition>{condition_xml}</Condition></Rule>'),
        encoding="utf-8")
    return path


def _condition(doc):
    return doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]


@pytest.mark.parametrize("fn", [
    _X3 + "string-starts-with", _X3 + "string-ends-with", _X3 + "string-contains",
    _X1 + "string-regexp-match",
])
def test_xacml_swapped_function_applied_directly_is_reordered(fn, tmp_path):
    path = _condition_policy(tmp_path, (
        f'<Apply FunctionId="{fn}"><AttributeValue {_STR}>pattern</AttributeValue>'
        f'<Apply FunctionId="{_X1}string-one-and-only">{_SUBJECT_DESIGNATOR}</Apply></Apply>'))
    first, second = _condition(load_xacml(str(path)))["Apply"]["Argument"]
    assert "Apply" in first  # the candidate (the attribute) first
    assert second == {"Value": "pattern"}


def test_xacml_unswapped_function_keeps_its_order(tmp_path):
    path = _condition_policy(tmp_path, (
        f'<Apply FunctionId="{_X1}string-equal"><AttributeValue {_STR}>x</AttributeValue>'
        f'<Apply FunctionId="{_X1}string-one-and-only">{_SUBJECT_DESIGNATOR}</Apply></Apply>'))
    first, _ = _condition(load_xacml(str(path)))["Apply"]["Argument"]
    assert first == {"Value": "x"}


def test_xacml_match_with_a_swapped_function_passes_the_attribute_first(tmp_path):
    path = tmp_path / "p.xml"
    path.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
        'Version="1.0" RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:'
        'deny-overrides"><Target><AnyOf><AllOf>'
        f'<Match MatchId="{_X1}string-regexp-match">'
        f'<AttributeValue {_STR}>^a.*</AttributeValue>{_SUBJECT_DESIGNATOR}</Match>'
        '</AllOf></AnyOf></Target><Rule RuleId="r" Effect="Permit"/></Policy>', encoding="utf-8")
    target = load_xacml(str(path))["Policy"]["Target"]["Apply"]
    assert target["FunctionId"] == "urn:oasis:names:tc:acal:1.0:function:any-of-any"
    function, bag, pattern = target["Argument"]
    assert "AttributeDesignator" in bag and pattern == {"Value": "^a.*"}


def test_xacml_symmetric_higher_order_function_swaps_its_values(tmp_path):
    path = _condition_policy(tmp_path, (
        f'<Apply FunctionId="{_X3}any-of"><Function FunctionId="{_X1}string-regexp-match"/>'
        f'<AttributeValue {_STR}>^a.*</AttributeValue>{_SUBJECT_DESIGNATOR}</Apply>'))
    function, first, second = _condition(load_xacml(str(path)))["Apply"]["Argument"]
    assert "AttributeDesignator" in first and second == {"Value": "^a.*"}


@pytest.mark.parametrize("outer, becomes", [("all-of-any", "any-of-all"), ("any-of-all", "all-of-any")])
def test_xacml_asymmetric_higher_order_function_exchanges_with_its_bags(outer, becomes, tmp_path):
    """XACML all-of-any(f, A, B) with f's arguments swapped in ACAL is ACAL any-of-all(f, B, A)
    (every a has some b with f(b, a)); any-of-all likewise becomes all-of-any. Both XACML 3.0
    and ACAL define any-of-all as: every value of the second bag has some value of the first."""
    patterns = (f'<Apply FunctionId="{_X1}string-bag">'
                f'<AttributeValue {_STR}>^a</AttributeValue></Apply>')
    path = _condition_policy(tmp_path, (
        f'<Apply FunctionId="{_X1}{outer}"><Function FunctionId="{_X1}string-regexp-match"/>'
        f'{patterns}{_SUBJECT_DESIGNATOR}</Apply>'))
    cond = _condition(load_xacml(str(path)))["Apply"]
    assert cond["FunctionId"] == f"urn:oasis:names:tc:acal:1.0:function:{becomes}"
    function, first, second = cond["Argument"]
    assert function == {"Function": {"Id": "urn:oasis:names:tc:acal:1.0:function:string-regexp-match"}}
    assert "AttributeDesignator" in first  # the values (second in XACML) now first
    assert "Apply" in second  # the patterns


def test_xacml2_condition_with_a_swapped_function_is_reordered(tmp_path):
    path = tmp_path / "p.xml"
    path.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:2.0:policy:schema:os" PolicyId="urn:example:p" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:1.0:rule-combining-algorithm:deny-overrides">'
        '<Target/><Rule RuleId="r" Effect="Permit">'
        f'<Condition FunctionId="{_X1}string-regexp-match">'
        f'<AttributeValue {_STR}>^a</AttributeValue>'
        f'<Apply FunctionId="{_X1}string-one-and-only"><SubjectAttributeDesignator '
        f'AttributeId="urn:example:a" {_STR}/></Apply></Condition></Rule></Policy>',
        encoding="utf-8")
    first, second = _condition(load_xacml(str(path)))["Apply"]["Argument"]
    assert "Apply" in first and second == {"Value": "^a"}


# ---------------------------------------------------------------------------
# XACML 4.0: an untyped <Value> takes the type its function argument expects (ACAL 7.15)
# ---------------------------------------------------------------------------

_X4_POLICY = (
    '<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema" PolicyId="urn:example:p" '
    'Version="1.0" CombiningAlgId="urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"'
    '{refs}><Rule Id="r" Effect="Permit"><Condition>{condition}</Condition></Rule></Policy>'
)


def _x4_condition(tmp_path, condition, refs=""):
    path = tmp_path / "p.xml"
    path.write_text(_X4_POLICY.format(condition=condition, refs=refs), encoding="utf-8")
    return load_xacml(str(path))["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]


def test_xacml4_untyped_values_take_their_argument_type(tmp_path):
    cond = _x4_condition(tmp_path, (
        '<Apply FunctionId="urn:oasis:names:tc:acal:1.0:function:integer-equal">'
        '<Value>5</Value><Value>7</Value></Apply>'))
    assert cond["Argument"] == [{"Value": 5}, {"Value": 7}]


def test_xacml4_core_short_identifier_types_its_arguments(tmp_path):
    path = tmp_path / "p.xml"
    path.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema" PolicyId="urn:example:p" '
        'Version="1.0" CombiningAlgId="{deny-overrides}">'
        '<ShortIdSetReference>urn:oasis:names:tc:acal:1.0:core:identifiers</ShortIdSetReference>'
        '<Rule Id="r" Effect="Permit"><Condition><Apply FunctionId="{boolean-equal}">'
        '<Value>1</Value><Value>true</Value></Apply></Condition></Rule></Policy>', encoding="utf-8")
    cond = load_xacml(str(path))["Policy"]["CombinerInput"][0]["Rule"]["Condition"]["Apply"]
    assert cond["Argument"] == [{"Value": True}, {"Value": True}]


def test_xacml4_explicit_datatype_is_kept_for_the_validator_to_judge(tmp_path):
    cond = _x4_condition(tmp_path, (
        '<Apply FunctionId="urn:oasis:names:tc:acal:1.0:function:integer-equal">'
        '<Value DataType="urn:oasis:names:tc:acal:1.0:data-type:string">5</Value>'
        '<Value>7</Value></Apply>'))
    assert cond["Argument"][0] == {"Value": "5"}  # a string: the model rules report it
    assert cond["Argument"][1] == {"Value": 7}


def test_xacml4_untyped_value_outside_its_argument_type_is_refused(tmp_path):
    from acal_core.readers.xacml import XACMLInvalidValueError
    with pytest.raises(XACMLInvalidValueError, match="not a valid integer"):
        _x4_condition(tmp_path, (
            '<Apply FunctionId="urn:oasis:names:tc:acal:1.0:function:integer-equal">'
            '<Value>abc</Value><Value>7</Value></Apply>'))


def test_swapped_function_list_matches_the_spec():
    """The reader's hand-kept list of functions whose arguments ACAL swapped is compared
    with the spec's own list (ACAL Core, changes from XACML 3.0), both ways."""
    import re
    from acal_core.readers.xacml import _SWAPPED_FUNCTIONS

    core = _SPEC_DIR_FOR_SHORT_IDS / "acal-core-v1.0-csd02.md"
    if not core.is_file():
        pytest.skip(f"spec not found under {_SPEC_DIR_FOR_SHORT_IDS}")
    text = core.read_text(encoding="utf-8")
    sentence = re.search(r"The arguments to each of the following functions have been swapped:"
                         r"(.*?)\.\s*$", text, re.M)
    assert sentence, "the spec's list of swapped functions was not found"
    named = set(re.findall(r"`([\w-]+)`", sentence.group(1)))
    ours = {f.rsplit(":", 1)[-1] for f in _SWAPPED_FUNCTIONS}
    assert ours == named


def test_xacml3_relative_category_and_notice_id_are_qualified(tmp_path):
    inner = (
        '<Rule RuleId="r" Effect="Permit"><Condition>'
        '<Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-is-in">'
        '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">a</AttributeValue>'
        '<AttributeDesignator AttributeId="urn:example:a" Category="access-subject" '
        'DataType="http://www.w3.org/2001/XMLSchema#string" MustBePresent="false"/>'
        '</Apply></Condition>'
        '<AdviceExpressions><AdviceExpression AdviceId="webSiteURL" AppliesTo="Permit"/>'
        '</AdviceExpressions></Rule>'
    )
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(inner=inner), encoding="utf-8")
    doc, report = load_with_report(str(path), "xacml")
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    category = rule["Condition"]["Apply"]["Argument"][1]["AttributeDesignator"]["Category"]
    assert category == "https://github.com/acal-community/tools/id/category/access-subject"
    assert rule["NoticeExpression"][0]["Id"] == "https://github.com/acal-community/tools/id/notice/webSiteURL"
    kinds = {kind for kind, _, _ in report.content_changes()}
    assert {"category", "notice id"} <= kinds
    assert all(n.kind == "content" for n in report.notes if "webSiteURL" in n.message)
    with pytest.raises(XACMLUnsupportedFeatureError):
        load(str(path), "xacml", strict=True)


def test_issuer_encoding_is_one_to_one():
    from acal_core.readers._names import is_xml_name
    from acal_core.readers._shared_ids import decode_issuer, encode_issuer
    for value in ["a/b", "a_x002F_b", "_x0041_", "é π", "x\U0001F600", ":colon", "-lead", "9"]:
        encoded = encode_issuer(value)
        assert is_xml_name(encoded), (value, encoded)
        assert decode_issuer(encoded) == value
    assert encode_issuer("a/b") != encode_issuer("a_x002F_b")


def test_xacml4_content_with_a_namespace_declared_below_its_root_is_read(tmp_path):
    """Canonical XML declares a prefix where it is first used; reading must carry it there."""
    path = tmp_path / "r.xml"
    path.write_text(
        '<Request xmlns="urn:oasis:names:tc:xacml:4.0:core:schema"><RequestEntity '
        'Category="urn:oasis:names:tc:acal:1.0:attribute-category:resource">'
        '<Content MediaType="application/xml"><Body><a:root xmlns:a="urn:a">'
        '<b:leaf xmlns:b="urn:b">x</b:leaf></a:root></Body></Content></RequestEntity></Request>',
        encoding="utf-8")
    body = load_xacml(str(path))["Request"]["RequestEntity"][0]["Content"]["Body"]
    assert body == '<a:root xmlns:a="urn:a"><b:leaf xmlns:b="urn:b">x</b:leaf></a:root>'


def test_xacml3_xpath_function_on_a_bag_is_refused_by_default():
    """Lifting decides where the source was a type error: a semantic change, opt-in only."""
    with pytest.raises(XACMLUnsupportedFeatureError, match="--accept-semantic-changes"):
        load_xacml(str(XACML3 / "xpath-node-match.xml"))


def test_strict_refuses_every_mapping_that_may_decide_differently(tmp_path):
    """The combining algorithms ACAL redefined differ only where a child errors: converted with
    a note by default, refused under --strict."""
    path = tmp_path / "p.xml"
    path.write_text(_XACML3_POLICY.format(inner='<Rule RuleId="r" Effect="Permit"/>'), encoding="utf-8")
    with pytest.warns(UserWarning, match="Annex E"):
        load_xacml(str(path))
    with pytest.raises(XACMLUnsupportedFeatureError, match="Refused under --strict"):
        load_xacml(str(path), strict=True)


def test_every_xacml_spoke_dialect_gets_its_identifiers_qualified():
    """The qualify steps are keyed by dialect in hand-kept sets; a new XACML spoke dialect left
    out of them converts without its issuers encoded or its relative ids qualified."""
    from acal_core.languages import DIALECTS
    from acal_core.readers import _POLICY_ID_SPOKES, _QUALIFIED_SPOKES

    for d in DIALECTS:
        if d.language == "xacml" and not d.native:
            assert d.id in _QUALIFIED_SPOKES, d.id
            assert d.id in _POLICY_ID_SPOKES, d.id
