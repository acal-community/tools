"""An XACML 3.0 Target means: every AnyOf matches, where an AnyOf matches if any of its AllOfs
does, and an AllOf matches if all of its Matches do (XACML 3.0 section 7.7). The converted ACAL
expression must match the same requests, so these tests evaluate it against requests rather than
checking its shape.

The policy is shaped like the OASIS conformance test IIA001: a rule whose Target names a
subject, a resource, and an action that is either read or write.
"""
from __future__ import annotations

import itertools
import warnings

import pytest

from acal_core.readers import load

FN = "urn:oasis:names:tc:acal:1.0:function:"
SUBJECT_ID = "urn:oasis:names:tc:acal:1.0:subject:subject-id"
RESOURCE_ID = "urn:oasis:names:tc:acal:1.0:resource:resource-id"
ACTION_ID = "urn:oasis:names:tc:acal:1.0:action:action-id"


def _match(value, data_type, attribute_id, category):
    return f"""
        <AllOf><Match MatchId="urn:oasis:names:tc:xacml:1.0:function:string-equal">
          <AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">{value}</AttributeValue>
          <AttributeDesignator AttributeId="{attribute_id}" Category="{category}"
            DataType="http://www.w3.org/2001/XMLSchema#string" MustBePresent="false"/>
        </Match></AllOf>"""


SUBJECT = ("urn:oasis:names:tc:xacml:1.0:subject:subject-id",
           "urn:oasis:names:tc:xacml:1.0:subject-category:access-subject")
RESOURCE = ("urn:oasis:names:tc:xacml:1.0:resource:resource-id",
            "urn:oasis:names:tc:xacml:3.0:attribute-category:resource")
ACTION = ("urn:oasis:names:tc:xacml:1.0:action:action-id",
          "urn:oasis:names:tc:xacml:3.0:attribute-category:action")


def _target():
    return (
        "<Target>"
        f"<AnyOf>{_match('Julius Hibbert', 'string', *SUBJECT)}</AnyOf>"
        f"<AnyOf>{_match('record', 'string', *RESOURCE)}</AnyOf>"
        f"<AnyOf>{_match('read', 'string', *ACTION)}{_match('write', 'string', *ACTION)}</AnyOf>"
        "</Target>"
    )


def _policy(where):
    policy_target = _target() if where == "policy" else "<Target/>"
    rule_target = _target() if where == "rule" else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p"
  RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"
  Version="1.0">
  {policy_target}
  <Rule Effect="Permit" RuleId="r">{rule_target}</Rule>
</Policy>"""


def _evaluate(expr, request):
    if "Value" in expr:
        v = expr["Value"]
        return v["Value"] if isinstance(v, dict) else v
    if "AttributeDesignator" in expr:
        return request.get(expr["AttributeDesignator"]["AttributeId"], [])
    fn, args = expr["Apply"]["FunctionId"], expr["Apply"]["Argument"]
    if fn == FN + "and":
        return all(_evaluate(a, request) for a in args)
    if fn == FN + "or":
        return any(_evaluate(a, request) for a in args)
    if fn == FN + "string-is-in":
        value, bag = (_evaluate(a, request) for a in args)
        return value in bag
    raise AssertionError(f"unexpected function {fn}")


def _expression(doc, where):
    policy = doc["Policy"]
    if where == "policy":
        return policy["Target"]
    return policy["CombinerInput"][0]["Rule"]["Condition"]


def _source_decides(request):
    """XACML 3.0's reading of the Target above, written out by hand."""
    return (
        "Julius Hibbert" in request.get(SUBJECT_ID, [])
        and "record" in request.get(RESOURCE_ID, [])
        and ("read" in request.get(ACTION_ID, []) or "write" in request.get(ACTION_ID, []))
    )


REQUESTS = [
    {SUBJECT_ID: [s], RESOURCE_ID: [r], ACTION_ID: [a]}
    for s, r, a in itertools.product(["Julius Hibbert", "Bart Simpson"], ["record", "other"],
                                     ["read", "write", "delete"])
]


@pytest.mark.parametrize("where", ["policy", "rule"])
def test_a_converted_xacml3_target_requires_every_anyof(tmp_path, where):
    path = tmp_path / "p.xml"
    path.write_text(_policy(where), encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(path), "xacml")
    expr = _expression(doc, where)
    if where == "policy":
        # The policy keeps its Target; it is not also copied into the rule's Condition.
        assert "Condition" not in doc["Policy"]["CombinerInput"][0]["Rule"]
    for request in REQUESTS:
        assert _evaluate(expr, request) == _source_decides(request), request


# --- Three-valued: Indeterminate -----------------------------------------------------------------
#
# A designator with MustBePresent="true" whose attribute is missing is Indeterminate. XACML 3.0
# section 7.7 (Tables 1-3): an AllOf is No match if any Match is, else Indeterminate if any is,
# else Match; an AnyOf is Match if any AllOf is, else Indeterminate if any is, else No match; a
# Target is No match if any AnyOf is, else Indeterminate if any is, else Match. ACAL's and/or
# (Annex C.3.5) give the same three values regardless of argument order.

INDETERMINATE = "Indeterminate"


def _match3(value, attribute_id, category, must_be_present):
    return f"""
        <AllOf><Match MatchId="urn:oasis:names:tc:xacml:1.0:function:string-equal">
          <AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">{value}</AttributeValue>
          <AttributeDesignator AttributeId="{attribute_id}" Category="{category}"
            DataType="http://www.w3.org/2001/XMLSchema#string"
            MustBePresent="{'true' if must_be_present else 'false'}"/>
        </Match></AllOf>"""


def _evaluate3(expr, request):
    """ACAL's three-valued and/or (Annex C.3.5), with a missing MustBePresent attribute
    Indeterminate."""
    if "Value" in expr:
        v = expr["Value"]
        return v["Value"] if isinstance(v, dict) else v
    if "AttributeDesignator" in expr:
        d = expr["AttributeDesignator"]
        if d["AttributeId"] not in request:
            return INDETERMINATE if d.get("MustBePresent") else []
        return request[d["AttributeId"]]
    fn, args = expr["Apply"]["FunctionId"], expr["Apply"]["Argument"]
    values = [_evaluate3(a, request) for a in args]
    if fn == FN + "and":
        return False if False in values else INDETERMINATE if INDETERMINATE in values else True
    if fn == FN + "or":
        return True if True in values else INDETERMINATE if INDETERMINATE in values else False
    if fn == FN + "string-is-in":
        value, bag = values
        return INDETERMINATE if INDETERMINATE in (value, bag) else value in bag
    raise AssertionError(f"unexpected function {fn}")


def _target_of(anyofs):
    return "<Target>" + "".join(f"<AnyOf>{''.join(a)}</AnyOf>" for a in anyofs) + "</Target>"


def _load_policy_target(tmp_path, target_xml):
    path = tmp_path / "p.xml"
    path.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p"
  RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"
  Version="1.0">{target_xml}<Rule Effect="Permit" RuleId="r"/></Policy>""", encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return load(str(path), "xacml")["Policy"]["Target"]


MATCHING = _match3("Julius Hibbert", *SUBJECT, False)          # matches the request below
NOT_MATCHING = _match3("someone else", *SUBJECT, False)        # does not
INDET = _match3("x", "urn:example:missing", SUBJECT[1], True)  # Indeterminate: attribute missing
REQUEST = {SUBJECT_ID: ["Julius Hibbert"]}


@pytest.mark.parametrize("anyofs, expected", [
    ([[NOT_MATCHING], [INDET]], False),             # a No match AnyOf beside an Indeterminate one
    ([[INDET], [NOT_MATCHING]], False),             # either order
    ([[MATCHING], [INDET]], INDETERMINATE),
    ([[MATCHING, INDET]], True),                    # an AnyOf with a matching AllOf
    ([[INDET, MATCHING]], True),
    ([[INDET, NOT_MATCHING]], INDETERMINATE),
])
def test_a_converted_xacml3_target_keeps_indeterminate_as_xacml_does(tmp_path, anyofs, expected):
    expr = _load_policy_target(tmp_path, _target_of(anyofs))
    assert _evaluate3(expr, REQUEST) == expected


def _rule_policy(tmp_path, target, condition):
    path = tmp_path / "r.xml"
    cond = (f'<Condition><Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:boolean-equal">'
            f'<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#boolean">true</AttributeValue>'
            f'<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#boolean">true</AttributeValue>'
            f'</Apply></Condition>') if condition else ""
    path.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p"
  RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"
  Version="1.0"><Target/><Rule Effect="Permit" RuleId="r">{target}{cond}</Rule></Policy>""",
                    encoding="utf-8")
    return path


def test_a_rule_with_a_target_and_a_condition_is_noted(tmp_path):
    from acal_core.readers import load_with_report
    path = _rule_policy(tmp_path, _target_of([[MATCHING]]), condition=True)
    _, report = load_with_report(str(path), "xacml")
    notes = [n.message for n in report.notes]
    assert any("rule with both a Target and a Condition (rule 'r'" in m
               and "NotApplicable" in m for m in notes), notes


def test_a_rule_with_a_target_and_a_condition_is_refused_under_strict_for_that_reason(
        tmp_path, monkeypatch):
    """Every XACML 1.x-3.0 policy is refused under --strict for its combining algorithm, so let
    the algorithm through here to see that the Target-and-Condition fold is itself refused."""
    from acal_core.readers import xacml as reader
    from acal_core.readers.xacml import XACMLUnsupportedFeatureError
    cls = next(c for c in vars(reader).values()
               if isinstance(c, type) and hasattr(c, "_semantic_change"))
    original = cls._semantic_change

    def only_the_fold(self, tier, message):
        if message == reader._TARGET_AND_CONDITION_NOTE:
            return original(self, tier, message)
    monkeypatch.setattr(cls, "_semantic_change", only_the_fold)
    monkeypatch.setattr(cls, "report_identifier_notes", lambda self: None)
    path = _rule_policy(tmp_path, _target_of([[MATCHING]]), condition=True)
    with pytest.raises(XACMLUnsupportedFeatureError, match="Target and Condition became one"):
        load(str(path), "xacml", strict=True)
    # Without the fold (a rule with a Target only) nothing is refused.
    load(str(_rule_policy(tmp_path, _target_of([[MATCHING]]), condition=False)), "xacml", strict=True)


def test_the_noted_difference_is_the_one_converted(tmp_path):
    """Where the Target is Indeterminate and the Condition false, the converted Condition is
    false (the rule NotApplicable), where XACML's rule is Indeterminate: the difference the note
    describes."""
    false_condition = ('<Condition><Apply FunctionId="urn:oasis:names:tc:xacml:1.0:function:'
                       'string-is-in"><AttributeValue DataType="http://www.w3.org/2001/XMLSchema'
                       '#string">nobody</AttributeValue><AttributeDesignator AttributeId="'
                       f'{SUBJECT[0]}" Category="{SUBJECT[1]}" DataType="http://www.w3.org/2001/'
                       'XMLSchema#string" MustBePresent="false"/></Apply></Condition>')
    path = tmp_path / "p.xml"
    path.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p"
  RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides"
  Version="1.0"><Target/><Rule Effect="Permit" RuleId="r">{_target_of([[INDET]])}{false_condition}
  </Rule></Policy>""", encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doc = load(str(path), "xacml")
    condition = doc["Policy"]["CombinerInput"][0]["Rule"]["Condition"]
    assert _evaluate3(condition, REQUEST) is False


@pytest.mark.parametrize("target, condition", [(True, False), (False, True)])
def test_a_rule_with_only_a_target_or_only_a_condition_is_exact(tmp_path, target, condition):
    from acal_core.readers import load_with_report
    path = _rule_policy(tmp_path, _target_of([[MATCHING]]) if target else "", condition)
    _, report = load_with_report(str(path), "xacml")
    assert not any("Target and a Condition" in n.message for n in report.notes)
