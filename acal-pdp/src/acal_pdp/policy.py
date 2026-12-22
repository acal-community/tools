"""Rule, policy and policy reference evaluation (Sections 8.7, 8.9, 8.11 to 8.13, 8.16, 8.17.1).

Before a policy is evaluated it is scanned for what Section 8.17.1 and Annex C.2.6 make the
policy Indeterminate "whenever the PDP evaluates the policy, whether or not evaluation reaches"
it: an optional object type or function this evaluator does not support, a mandatory function it
does not implement yet (a gap), or an integer literal outside the supported interval. The scan
covers the policy's own content; a nested policy is scanned when it is evaluated (reading R15).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Callable

from .combining import (
    ALGORITHMS, DENY, DP, INDETERMINATE, NOT_APPLICABLE, PERMIT, Result, combine, indeterminate,
)
from .errors import Indeterminate, Status, gap, processing_error, syntax_error
from .expressions import Bundle, Evaluator, Findings, QUANTIFIED, is_selector, select_definition
from .functions import GAP, HIGHER_ORDER, IMPLEMENTED, UNSUPPORTED, availability, unavailable
from .ids import FUNCTION, type_name, type_uri
from .regex import RegexGap, RegexInvalid, compile_pattern
from .scope import Scope
from .values import Bag, JsonNumber, Value, to_json

EXT = {PERMIT: "P", DENY: "D"}


class PolicyEvaluator:
    def __init__(self, evaluator: Evaluator, trace: Callable[[str], None] | None = None) -> None:
        self.ev = evaluator
        self.config = evaluator.config
        self.findings: Findings = evaluator.findings
        self._scanned: dict[int, Indeterminate | None] = {}
        self._active: list[int] = []
        self._trace = trace
        self._depth = 0

    def _log(self, text: str) -> None:
        if self._trace is not None:
            self._trace("  " * self._depth + text)

    # -- Section 8.15 ---------------------------------------------------------------------------

    def decide(self) -> Result:
        entry = self.ev.bundle.entry
        if entry is None:
            return Result(NOT_APPLICABLE)  # Section 7.48: no PolicyReference
        return self.reference(entry, self.ev.root)

    # -- Section 8.13 ---------------------------------------------------------------------------

    def reference(self, ref: dict, caller: Scope) -> Result:
        identifier = ref.get("Id")
        what = f"the policy {identifier}"
        try:
            candidates = [p for p in self.ev.bundle.policies if p.get("PolicyId") == identifier]
            if not candidates:
                # Section 8.13 allows retrieval from a URL (MAY); this evaluator does not retrieve.
                raise processing_error(f"The policy reference {identifier} does not resolve.")
            policy = select_definition(candidates, ref.get("Version"), what)
            if id(policy) in self._active:
                raise processing_error(f"The policy reference {identifier} is circular.")
            params = self.ev.bind_parameters(policy.get("Parameter") or [],
                                             ref.get("Argument") or [], caller, what)
        except Indeterminate as exc:
            self._log(f"PolicyReference {identifier}: Indeterminate ({exc.status.code})")
            return indeterminate(DP, exc.status)
        self._active.append(id(policy))
        try:
            return self.policy(policy, params)
        finally:
            self._active.pop()

    # -- Section 8.12 ---------------------------------------------------------------------------

    def policy(self, policy: dict, scope: Scope) -> Result:
        label = f"Policy {policy.get('PolicyId')} {policy.get('Version')}"
        self._log(label)
        self._depth += 1
        try:
            result = self._policy(policy, scope)
        finally:
            self._depth -= 1
        self._log(f"{label}: {result.label()}")
        return result

    def _policy(self, policy: dict, scope: Scope) -> Result:
        problem = self.scan(policy)
        if problem is not None:
            # Section 8.17.1, Annex C.2.6. The value is Indeterminate{DP}: nothing about what the
            # policy could have been is known (reading R15).
            return indeterminate(DP, problem.status)
        inner = self.ev.bind_variables(policy, scope)

        target = policy.get("Target")
        target_value, target_status = "Match", None
        if target is not None:
            try:
                matched = self.ev.eval(target, inner, "boolean")
                target_value = "Match" if matched.v else "No-match"
            except Indeterminate as exc:
                target_value, target_status = INDETERMINATE, exc.status
        if target_value == "No-match":
            return Result(NOT_APPLICABLE)

        algorithm = policy.get("CombiningAlgId")
        if algorithm not in ALGORITHMS:
            return indeterminate(DP, processing_error(
                f"The combining algorithm {algorithm} is not supported.").status)
        children = [self._child(c, inner) for c in policy.get("CombinerInput") or []]
        combined = combine(algorithm, children, self.config.indeterminate_status)

        # Table 3, the policy truth table.
        if combined.decision == NOT_APPLICABLE:
            return Result(NOT_APPLICABLE)
        if target_value == INDETERMINATE:
            if combined.decision in (PERMIT, DENY):
                return indeterminate(EXT[combined.decision], target_status)
            return indeterminate(combined.ext or DP, target_status)
        if combined.decision == INDETERMINATE:
            return indeterminate(combined.ext or DP, combined.status)
        try:
            own = self.notices(policy, combined.decision, inner)
        except Indeterminate as exc:
            return indeterminate(EXT[combined.decision], exc.status)
        return Result(combined.decision, notices=combined.notices + own)

    def _child(self, item: dict, scope: Scope) -> Callable[[], Result]:
        if "Rule" in item:
            return lambda: self.rule(item["Rule"], scope)
        if "Policy" in item:
            return lambda: self.policy(item["Policy"], scope)
        if "PolicyReference" in item:
            return lambda: self.reference(item["PolicyReference"], scope)
        return lambda: indeterminate(DP, syntax_error("A CombinerInput holds a Policy, PolicyReference or Rule.").status)

    # -- Sections 8.9, 8.11 ---------------------------------------------------------------------

    def rule(self, rule: dict, scope: Scope) -> Result:
        result = self._rule(rule, scope)
        self._log(f"Rule {rule.get('Id')}: {result.label()}")
        return result

    def _rule(self, rule: dict, scope: Scope) -> Result:
        effect = rule.get("Effect")
        inner = self.ev.bind_variables(rule, scope)
        condition = rule.get("Condition")
        try:
            satisfied = True if condition is None else self.ev.eval(condition, inner, "boolean").v
        except Indeterminate as exc:
            return indeterminate(EXT.get(effect, DP), exc.status)  # Table 2
        if not satisfied:
            return Result(NOT_APPLICABLE)
        try:
            notices = self.notices(rule, effect, inner)
        except Indeterminate as exc:
            return indeterminate(EXT.get(effect, DP), exc.status)
        return Result(effect, notices=notices)

    # -- Section 8.16 ---------------------------------------------------------------------------

    def notices(self, owner: dict, decision: str, scope: Scope) -> list[dict]:
        """The notices *owner* passes up for *decision*. An Indeterminate condition or assignment
        of a notice that applies makes the owner Indeterminate: it is raised."""
        out: list[dict] = []
        for expression in owner.get("NoticeExpression") or []:
            applies = expression.get("AppliesTo")
            if applies is not None and applies != decision:
                continue  # its Indeterminate evaluations have no effect: it is not evaluated
            condition = expression.get("Condition")
            if condition is not None and not self.ev.eval(condition, scope, "boolean").v:
                continue
            assignments: list[dict] = []
            for assignment in expression.get("AttributeAssignmentExpression") or []:
                value = self.ev.eval(assignment.get("Expression"), scope, None)
                values = value.items if isinstance(value, Bag) else (value,)
                for item in values:
                    out_assignment: dict[str, Any] = {"AttributeId": assignment.get("AttributeId")}
                    if assignment.get("Category") is not None:
                        out_assignment["Category"] = assignment["Category"]
                    if assignment.get("Issuer") is not None:
                        out_assignment["Issuer"] = assignment["Issuer"]
                    out_assignment["DataType"] = type_uri(item.dt)
                    out_assignment["Value"] = [to_json(item)]
                    assignments.append(out_assignment)
            notice: dict[str, Any] = {"Id": expression.get("Id")}
            if "IsObligation" in expression:
                notice["IsObligation"] = expression["IsObligation"]
            if assignments:
                notice["AttributeAssignment"] = assignments
            out.append(notice)
        return out

    # -- Section 8.17.1 and Annex C.2.6 ---------------------------------------------------------

    def scan(self, policy: dict) -> Indeterminate | None:
        key = id(policy)
        if key not in self._scanned:
            self._scanned[key] = self._scan(policy)
        return self._scanned[key]

    def _scan(self, policy: dict) -> Indeterminate | None:
        found: list[Indeterminate] = []

        def visit(node: Any, key: str | None) -> None:
            if isinstance(node, list):
                for item in node:
                    visit(item, key)
                return
            if not isinstance(node, dict):
                return
            for k, v in node.items():
                if k == "Policy" and key == "CombinerInput":
                    continue  # a nested policy is scanned when it is evaluated
                if k in QUANTIFIED or is_selector(k) or k == "PolicyIssuer":
                    # PolicyIssuer: Section 7.4, the administration profile, not implemented.
                    self.findings.add_unsupported(k)
                    found.append(syntax_error(f"{k} (an optional object type or profile) is not supported."))
                    continue
                if k == "PolicyDefaults":
                    continue  # read only by selectors, which are unsupported (reading R16)
                if k == "Apply" and isinstance(v, dict):
                    self._function(v.get("FunctionId"), found)
                    self._regex_literals(v, found)
                if k == "Function" and isinstance(v, dict):
                    self._function(v.get("Id"), found)
                if k == "Value":
                    self._integer_literal(v, found)
                    continue
                visit(v, k)

        visit({k: v for k, v in policy.items()}, None)
        return found[0] if found else None

    def _function(self, function_id: Any, found: list[Indeterminate]) -> None:
        status = availability(function_id, self.config)
        if status == IMPLEMENTED:
            return
        if status == GAP:
            self.findings.add_gap(function_id)
        elif status == UNSUPPORTED:
            self.findings.add_unsupported(function_id)
        found.append(unavailable(function_id, status))

    def _regex_literals(self, apply: dict, found: list[Indeterminate]) -> None:
        """A regular expression the policy writes as a literal is translated before the policy
        is evaluated, so a feature it uses that is not implemented yet (a Unicode block escape)
        is a gap of the whole policy, as an unimplemented function is (Section 8.17.1, R15).
        Reading R38: a pattern that arrives only at evaluation (from an attribute or a variable)
        is translated when it is evaluated, and its gap is that expression's Indeterminate."""
        function_id = apply.get("FunctionId")
        arguments = apply.get("Argument") or []
        if not isinstance(function_id, str) or not isinstance(arguments, list):
            return
        name = function_id[len(FUNCTION):] if function_id.startswith(FUNCTION) else ""
        position = None
        if name.endswith("-regexp-match"):
            position = 1
        elif name in HIGHER_ORDER and arguments and isinstance(arguments[0], dict):
            inner = (arguments[0].get("Function") or {}).get("Id")
            if isinstance(inner, str) and inner.endswith("-regexp-match"):
                position = 2  # the applied function's second parameter
        if position is None or len(arguments) <= position:
            return
        for pattern in _literal_strings(arguments[position]):
            try:
                compile_pattern(pattern)
            except RegexGap as exc:
                what = f"{exc} in a regular expression"
                self.findings.add_gap(what)
                found.append(gap(what))
            except RegexInvalid:
                pass  # an invalid expression is the function's processing-error when evaluated

    def _integer_literal(self, raw: Any, found: list[Indeterminate]) -> None:
        if self.config.integer_interval is None:
            return
        n: int | None = None
        if isinstance(raw, dict) and type_name(str(raw.get("DataType"))) == "integer":
            inner = raw.get("Value")
            try:
                n = int(Decimal(str(inner)))
            except Exception:
                n = None
        elif isinstance(raw, int) and not isinstance(raw, bool):
            n = int(raw)
        elif isinstance(raw, JsonNumber):
            exact = Decimal(raw)
            if exact == exact.to_integral_value():
                n = int(exact)
        if n is not None and not self.config.in_interval(n):
            found.append(processing_error(
                f"The policy holds the integer literal {n}, outside the supported integer interval."))


def _literal_strings(expr: Any) -> list[str]:
    """The string literals an argument holds: a Value, or a string-bag Apply of Values."""
    if not isinstance(expr, dict):
        return []
    if "Value" in expr:
        raw = expr["Value"]
        if isinstance(raw, dict) and isinstance(raw.get("Value"), str):
            return [raw["Value"]]
        return [raw] if isinstance(raw, str) else []
    body = expr.get("Apply")
    if isinstance(body, dict) and body.get("FunctionId") == FUNCTION + "string-bag":
        return [s for a in body.get("Argument") or [] for s in _literal_strings(a)]
    return []


__all__ = ["PolicyEvaluator", "Bundle", "Findings", "Result", "INDETERMINATE", "Status", "Value"]
