"""An XACML 3.0 Target means: every AnyOf matches, where an AnyOf matches if any of its AllOfs
does, and an AllOf matches if all of its Matches do (XACML 3.0 section 7.7). The converted ACAL
expression must decide the same, so these tests evaluate it against requests rather than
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
    for request in REQUESTS:
        assert _evaluate(expr, request) == _source_decides(request), request
