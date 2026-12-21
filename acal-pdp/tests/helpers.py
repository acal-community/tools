"""Builders for test documents in the JACAL document model, written from the specification's
structures (ACAL Core Section 7), and shortcuts to evaluate them in-process."""
from __future__ import annotations

from typing import Any

from acal_pdp.config import Config
from acal_pdp.context import RequestContext
from acal_pdp.expressions import Bundle, Evaluator, Findings
from acal_pdp.pdp import Outcome, evaluate
from acal_pdp.scope import Scope

A = "urn:oasis:names:tc:acal:1.0:"
FN = A + "function:"
DT = A + "data-type:"
ALG = A + "combining-algorithm:"
STATUS = A + "status:"
SUBJECT = A + "subject-category:access-subject"
RESOURCE = A + "attribute-category:resource"
ACTION = A + "attribute-category:action"
ENVIRONMENT = A + "attribute-category:environment"

OK = STATUS + "ok"
MISSING = STATUS + "missing-attribute"
SYNTAX = STATUS + "syntax-error"
PROCESSING = STATUS + "processing-error"


def fn(name: str) -> str:
    return FN + name


def dt(name: str) -> str:
    return DT + name


def alg(name: str) -> str:
    return ALG + name


# --- Expressions ---------------------------------------------------------------------------

def val(v: Any, data_type: str | None = None) -> dict:
    if data_type is None:
        return {"Value": v}
    return {"Value": {"DataType": dt(data_type), "Value": v}}


def apply(name: str, *args: dict) -> dict:
    body: dict = {"FunctionId": fn(name)}
    if args:
        body["Argument"] = list(args)
    return {"Apply": body}


def designator(attribute_id: str, category: str = SUBJECT, data_type: str | None = None,
               must: bool | None = None, issuer: str | None = None) -> dict:
    body: dict = {"Category": category, "AttributeId": attribute_id}
    if data_type is not None:
        body["DataType"] = dt(data_type)
    if issuer is not None:
        body["Issuer"] = issuer
    if must is not None:
        body["MustBePresent"] = must
    return {"AttributeDesignator": body}


def var(name: str) -> dict:
    return {"VariableReference": {"VariableId": name}}


def true() -> dict:
    """An expression that is true but not a literal (a Condition or Target must not be one)."""
    return apply("boolean-equal", val(True), val(True))


def false() -> dict:
    return apply("boolean-equal", val(True), val(False))


def error() -> dict:
    """A boolean expression that is Indeterminate with processing-error (division by zero)."""
    return apply("integer-equal", apply("integer-divide", val(1), val(0)), val(1))


def missing(attribute_id: str = "urn:example:missing") -> dict:
    """A boolean expression that is Indeterminate with missing-attribute."""
    return apply("string-equal",
                 apply("string-one-and-only", designator(attribute_id, must=True)), val("x"))


# --- Policies --------------------------------------------------------------------------------

def rule(rule_id: str, effect: str, condition: dict | None = None,
         notices: list | None = None, variables: list | None = None) -> dict:
    body: dict = {"Id": rule_id, "Effect": effect}
    if variables:
        body["VariableDefinition"] = variables
    if condition is not None:
        body["Condition"] = condition
    if notices:
        body["NoticeExpression"] = notices
    return {"Rule": body}


def policy(policy_id: str, algorithm: str, *inputs: dict, target: dict | None = None,
           version: str = "1.0", variables: list | None = None, params: list | None = None,
           notices: list | None = None) -> dict:
    body: dict = {"PolicyId": policy_id, "Version": version, "CombiningAlgId": alg(algorithm)}
    if params:
        body["Parameter"] = params
    if variables:
        body["VariableDefinition"] = variables
    if target is not None:
        body["Target"] = target
    if inputs:
        body["CombinerInput"] = list(inputs)
    if notices:
        body["NoticeExpression"] = notices
    return body


def nested(p: dict) -> dict:
    return {"Policy": p}


def reference(policy_id: str, version: str | None = None, args: list | None = None) -> dict:
    body: dict = {"Id": policy_id}
    if version is not None:
        body["Version"] = version
    if args:
        body["Argument"] = args
    return {"PolicyReference": body}


def notice(notice_id: str, *assignments: dict, applies_to: str | None = None,
           condition: dict | None = None, obligation: bool | None = None) -> dict:
    body: dict = {"Id": notice_id}
    if obligation is not None:
        body["IsObligation"] = obligation
    if applies_to is not None:
        body["AppliesTo"] = applies_to
    if condition is not None:
        body["Condition"] = condition
    if assignments:
        body["AttributeAssignmentExpression"] = list(assignments)
    return body


def assign(attribute_id: str, expression: dict, category: str | None = None,
           issuer: str | None = None) -> dict:
    body: dict = {"AttributeId": attribute_id, "Expression": expression}
    if category is not None:
        body["Category"] = category
    if issuer is not None:
        body["Issuer"] = issuer
    return body


# --- Requests -------------------------------------------------------------------------------

def attr(attribute_id: str, *values: Any, data_type: str | None = None,
         issuer: str | None = None, include: bool = False) -> dict:
    body: dict = {"AttributeId": attribute_id}
    if issuer is not None:
        body["Issuer"] = issuer
    if data_type is not None:
        body["DataType"] = dt(data_type)
    body["Value"] = list(values)
    if include:
        body["IncludeInResult"] = True
    return body


def entity(category: str, *attributes: dict, entity_id: str | None = None) -> dict:
    body: dict = {"Category": category}
    if entity_id is not None:
        body["Id"] = entity_id
    if attributes:
        body["RequestAttribute"] = list(attributes)
    return body


def request(*entities: dict, **extra: Any) -> dict:
    body: dict = {"RequestEntity": list(entities) or [entity(SUBJECT)]}
    body.update(extra)
    return body


EMPTY_REQUEST = request(entity(SUBJECT, attr("urn:example:unused", "x")))


# --- Evaluation ------------------------------------------------------------------------------

def decide(req: dict, top: dict, config: Config | None = None, policies: tuple = (),
           shared: tuple = (), entry: dict | None = None) -> Outcome:
    bundle = Bundle(policies=[top, *policies], shared_variables=list(shared),
                    entry=entry or {"Id": top["PolicyId"], "Version": top["Version"]})
    return evaluate(req, bundle, config or Config())


def result_of(outcome: Outcome) -> dict:
    return outcome.response["Result"][0]


def decision(req: dict, top: dict, **kwargs: Any) -> str:
    return result_of(decide(req, top, **kwargs))["Decision"]


def status(outcome: Outcome) -> str:
    return result_of(outcome)["Status"]["StatusCode"]["Value"]


def evaluator(req: dict | None = None, config: Config | None = None,
              shared: tuple = ()) -> Evaluator:
    config = config or Config()
    context = RequestContext(req or EMPTY_REQUEST, config)
    return Evaluator(Bundle(shared_variables=list(shared)), context, config, Findings())


def ev(expr: dict, req: dict | None = None, config: Config | None = None,
       expected: Any = None, shared: tuple = ()):
    """Evaluate one expression: a Value or Bag, or Indeterminate raised."""
    e = evaluator(req, config, shared)
    return e.eval(expr, Scope(e.root), expected)
