"""One decision: a request evaluated against the policies that define the PDP (Section 8.15),
returned as an ACAL Response (Sections 7.38 to 7.45) in its JACAL form."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from acal_rules.shortids import ShortIdSets

from .combining import DENY, INDETERMINATE, NOT_APPLICABLE, PERMIT, Result
from .config import Config, unicode_version_problem
from .context import RequestContext
from .errors import Indeterminate, Status, processing_error, syntax_error
from .expressions import Bundle, Evaluator, Findings
from .ids import STATUS_MISSING_ATTRIBUTE, STATUS_OK
from .loader import Document, InputRefused, resolve_identifiers
from .policy import PolicyEvaluator


@dataclass
class Outcome:
    response: dict
    findings: Findings
    result: Result
    notes: list[str] = field(default_factory=list)


def assemble(policy: Document, includes: list[Document], sets: ShortIdSets,
             entry: str | None = None) -> Bundle:
    """The bundle that defines the PDP. A lone policy is the bundle holding that policy, whose
    entry point references it (Section 8.15; reading R17). *entry*, if given, is the PolicyId
    the entry point references instead (any version: the most recent)."""
    for doc in [policy, *includes]:
        sets.add_document(doc.model)  # a Bundle's sets, or a ShortIdSet document
    bundle = Bundle()
    root = resolve_identifiers(policy.model, sets, policy.path)
    if "Bundle" in root:
        b = root["Bundle"]
        bundle.policies.extend(b.get("Policy") or [])
        bundle.shared_variables.extend(b.get("SharedVariableDefinition") or [])
        bundle.entry = b.get("PolicyReference")
    elif "Policy" in root:
        p = root["Policy"]
        bundle.policies.append(p)
        bundle.entry = {"Id": p.get("PolicyId"), "Version": p.get("Version")}
    else:
        kind = next(iter(root))
        raise InputRefused(policy.path, f"It is a {kind}, not a Policy or a Bundle.")
    for doc in includes:
        model = resolve_identifiers(doc.model, sets, doc.path)
        if "Bundle" in model:
            bundle.policies.extend(model["Bundle"].get("Policy") or [])
            bundle.shared_variables.extend(model["Bundle"].get("SharedVariableDefinition") or [])
        elif "Policy" in model:
            bundle.policies.append(model["Policy"])
        elif "SharedVariableDefinition" in model:
            bundle.shared_variables.append(model["SharedVariableDefinition"])
        elif "ShortIdSet" not in model:
            raise InputRefused(doc.path, f"An included {next(iter(model))} defines nothing for the PDP.")
    if entry is not None:
        bundle.entry = {"Id": entry}
    return bundle


def request_of(request: Document, sets: ShortIdSets) -> dict:
    model = resolve_identifiers(request.model, sets, request.path)
    if "Request" not in model:
        raise InputRefused(request.path, f"It is a {next(iter(model))}, not a Request.")
    return model["Request"]


def evaluate(request: dict, bundle: Bundle, config: Config,
             trace: Callable[[str], None] | None = None) -> Outcome:
    problem = unicode_version_problem()
    if problem is not None:
        raise RuntimeError(problem)
    findings = Findings()
    context = RequestContext(request, config)
    notes: list[str] = []
    if context.error is not None:
        result = Result(INDETERMINATE, status=context.error.status)
    elif config.refuse_out_of_interval_requests and context.out_of_interval_integers():
        # Annex C.2.6: a refused request is not evaluated; its decision is Indeterminate with
        # processing-error.
        names = ", ".join(sorted(set(context.out_of_interval_integers())))
        notes.append(f"The request was refused before evaluation: {names} holds an integer "
                     "outside the supported integer interval.")
        result = Result(INDETERMINATE, status=processing_error(
            "The request holds an integer outside the supported integer interval.").status)
    else:
        if bundle.entry is None:
            notes.append("The bundle has no PolicyReference, so the PDP it defines is "
                         "NotApplicable for every request (Section 7.48); --entry names one.")
        evaluator = Evaluator(bundle, context, config, findings)
        try:
            result = PolicyEvaluator(evaluator, trace).decide()
        except RecursionError:
            # Annex C.2.6: a stack depth reached during evaluation is exhaustion of an
            # execution resource, not a limit on the input.
            notes.append("Evaluation exhausted the evaluator's stack depth.")
            result = Result(INDETERMINATE, status=processing_error(
                "An execution resource (stack depth) was exhausted.").status)
    return Outcome(response(result, context, config), findings, result, notes)


def invalid_response(status: Status) -> dict:
    """Section 8.17.2: the response for an input that fails validation, when asked for."""
    return {"Result": [{"Decision": INDETERMINATE, "Status": _status_json(status, None, None)}]}


def response(result: Result, context: RequestContext, config: Config) -> dict:
    # Section 8.10: an extended Indeterminate is returned as a plain Indeterminate.
    out: dict = {"Decision": result.decision}
    if result.decision in (PERMIT, DENY, NOT_APPLICABLE):
        out["Status"] = {"StatusCode": {"Value": STATUS_OK}}
    else:
        out["Status"] = _status_json(result.status, context, config)
    if result.decision in (PERMIT, DENY) and result.notices:
        out["Notice"] = result.notices
    entities = context.result_entities()
    if entities:
        out["ResultEntity"] = entities
    return {"Result": [out]}


def _status_json(status: Status | None, context: RequestContext | None, config: Config | None) -> dict:
    if status is None:
        status = processing_error("No status was recorded.").status
    out: dict = {"StatusCode": {"Value": status.code}}
    if status.message:
        out["StatusMessage"] = status.message
    if (status.code == STATUS_MISSING_ATTRIBUTE and config is not None
            and config.missing_attribute_detail and context is not None):
        details: list[dict] = []
        for detail in status.missing:
            # Section 8.17.3: never an attribute the request supplied.
            if context.supplied(detail.category, detail.attribute_id, detail.data_type):
                continue
            entry = detail.as_json()
            if entry not in details:
                details.append(entry)
        if details:
            out["StatusDetail"] = {"MissingAttributeDetail": details}
    return out


__all__ = ["Outcome", "assemble", "evaluate", "invalid_response", "request_of", "syntax_error",
           "Indeterminate"]
