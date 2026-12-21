"""Expression evaluation (Sections 7.15 to 7.26, 8.4, 8.5, 8.8).

``Evaluator.eval`` takes an expression, the scope its variable references resolve in, and the
expected data type its holder gives it (Section 7.15: one data type, a set of allowed ones, or
none), and returns a ``Value`` or a ``Bag``, or raises ``Indeterminate``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from acal_rules.expressions import _Checker

from .config import Config
from .context import RequestContext, match_values
from .errors import Indeterminate, MissingAttribute, missing_attribute, processing_error, syntax_error
from .functions import (
    IMPLEMENTATIONS, IMPLEMENTED, Ctx, availability, check_argument, signature, unavailable,
)
from .ids import FUNCTION, type_name, type_uri
from .scope import Scope
from .values import Bag, Expected, Value, literal

STRING = type_uri("string")

# Object types this evaluator does not support, all optional (Section 11.2.1): Section 8.17.1
# gives syntax-error for them.
QUANTIFIED = ("ForAny", "ForAll", "Map", "Select")


def is_selector(key: str) -> bool:
    """Any concrete attribute selector or entity attribute selector (Sections 7.21 to 7.23):
    each ACAL Profile names its own (XPathAttributeSelector, JSONPathEntityAttributeSelector)."""
    return key.endswith("AttributeSelector")


@dataclass
class Bundle:
    """What defines the PDP (Section 8.15): its policies, shared variables and entry point."""

    policies: list[dict] = field(default_factory=list)
    shared_variables: list[dict] = field(default_factory=list)
    entry: dict | None = None


@dataclass
class Findings:
    """What this evaluation reached that the specification defines but this evaluator lacks
    (gaps), or that the specification lets it leave unsupported."""

    gaps: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)

    def add_gap(self, what: str) -> None:
        if what not in self.gaps:
            self.gaps.append(what)

    def add_unsupported(self, what: str) -> None:
        if what not in self.unsupported:
            self.unsupported.append(what)


def select_definition(definitions: list[dict], version_match: Any, what: str) -> dict:
    """The definition a reference selects (Sections 7.10, 8.13): its version must match, and the
    most recent acceptable version is used (the SHOULD of 7.10). Failure is processing-error."""
    chosen, reason = _Checker._select(definitions, version_match, what)
    if chosen is None:
        raise processing_error(reason or f"{what} does not resolve.")
    return chosen


class Evaluator:
    def __init__(self, bundle: Bundle, context: RequestContext, config: Config,
                 findings: Findings) -> None:
        self.bundle = bundle
        self.context = context
        self.config = config
        self.findings = findings
        self.fctx = Ctx(config)
        self.root = Scope()
        self._active_shared: list[int] = []

    # -- dispatch -------------------------------------------------------------------------------

    def eval(self, expr: Any, scope: Scope, expected: Expected) -> Value | Bag:
        if not isinstance(expr, dict) or len(expr) != 1:
            raise syntax_error("An expression holds exactly one property.")
        (key, body), = expr.items()
        if key == "Value":
            result: Value | Bag = self._value(body, expected)
        elif key == "Apply":
            result = self._apply(body, scope)
        elif key == "AttributeDesignator":
            result = self._designator(body, expected)
        elif key == "EntityAttributeDesignator":
            result = self._entity_designator(body, scope, expected)
        elif key == "VariableReference":
            result = self._variable(body, scope)
        elif key == "SharedVariableReference":
            result = self._shared_variable(body, scope)
        elif key == "Function":
            raise processing_error(
                "A Function is an argument of a higher-order bag function only (Section 7.17).")
        elif key in QUANTIFIED or is_selector(key):
            self.findings.add_unsupported(key)
            raise syntax_error(f"{key} (an optional object type) is not supported.")
        else:
            raise syntax_error(f"{key} is not an expression.")
        if isinstance(expected, str) and result.dt is not None and result.dt != expected:
            # A static type error found at run time (Section 8.17.2).
            raise processing_error(f"An expression of data type {result.dt} where {expected} is required.")
        return result

    # -- Section 7.24 ---------------------------------------------------------------------------

    def _value(self, raw: Any, expected: Expected) -> Value:
        if isinstance(raw, dict) and "XPath" in raw:
            # An xpathExpression value: a data type of the XPath Profile, which is optional and
            # not implemented here.
            self.findings.add_unsupported("xpathExpression")
            raise processing_error("The xpathExpression data type (XPath Profile) is not supported.")
        value = literal(raw, expected)
        if value.dt == "integer" and not self.config.in_interval(value.v):
            raise processing_error("An integer literal is outside the supported integer interval.")
        return value

    # -- Section 7.16 and Annex C.3 -------------------------------------------------------------

    def _apply(self, apply: dict, scope: Scope) -> Value | Bag:
        function_id = apply.get("FunctionId")
        status = availability(function_id, self.config)
        if status != IMPLEMENTED:
            self._note(function_id, status)
            raise unavailable(function_id, status)
        sig = signature(function_id)
        implementation = IMPLEMENTATIONS[function_id[len(FUNCTION):]]
        arguments = apply.get("Argument") or []
        if any(isinstance(a, dict) and "NamedArgument" in a for a in arguments):
            # Section 7.16: named arguments only for a function whose parameters all have names;
            # no ACAL 1.0 function has.
            raise processing_error(f"{function_id} takes no named arguments.")
        if len(arguments) < sig.min_args or (sig.max_args is not None and len(arguments) > sig.max_args):
            raise processing_error(f"{function_id} takes {sig.arity_text()}, not {len(arguments)}.")

        def argument(index: int, expr: Any) -> Value | Bag:
            value = self.eval(expr, scope, sig.type_at(index))
            check_argument(sig, index, value, function_id)
            return value

        if implementation.lazy:
            thunks = [lambda i=i, e=e: argument(i, e) for i, e in enumerate(arguments)]
            return implementation.call(self.fctx, *thunks)
        # Annex C.3: an Indeterminate argument makes the function Indeterminate; the arguments are
        # evaluated in order and the first Indeterminate is the one reported.
        values = [argument(i, e) for i, e in enumerate(arguments)]
        return implementation.call(self.fctx, *values)

    def _note(self, function_id: str, status: str) -> None:
        from .functions import GAP, UNSUPPORTED
        if status == GAP:
            self.findings.add_gap(function_id)
        elif status == UNSUPPORTED:
            self.findings.add_unsupported(function_id)

    # -- Sections 7.18 to 7.20, 8.4.5 -----------------------------------------------------------

    def _designator_type(self, body: dict, expected: Expected) -> str:
        declared = body.get("DataType")
        if isinstance(declared, str):
            return declared
        if isinstance(expected, str):
            return type_uri(expected)
        return STRING  # Section 7.15 rule 2(d)

    def _bag(self, values: list[Value], data_type: str, body: dict,
             detail: MissingAttribute) -> Bag:
        dt = type_name(data_type)
        if dt is None:
            raise processing_error(f"The data type {data_type} is not supported by this evaluator.")
        if not values:
            if body.get("MustBePresent") is True:
                raise missing_attribute(detail, f"The attribute {detail.attribute_id} is missing.")
            return Bag(dt, ())
        return Bag(dt, tuple(values))

    def _designator(self, body: dict, expected: Expected) -> Bag:
        data_type = self._designator_type(body, expected)
        category, attribute_id, issuer = body.get("Category"), body.get("AttributeId"), body.get("Issuer")
        if type_name(data_type) is None:
            raise processing_error(f"The data type {data_type} is not supported by this evaluator.")
        values = self.context.designate(category, attribute_id, data_type, issuer)
        detail = MissingAttribute(attribute_id, data_type, category, issuer)
        return self._bag(values, data_type, body, detail)

    def _entity_designator(self, body: dict, scope: Scope, expected: Expected) -> Bag:
        data_type = self._designator_type(body, expected)
        attribute_id, issuer = body.get("AttributeId"), body.get("Issuer")
        if type_name(data_type) is None:
            raise processing_error(f"The data type {data_type} is not supported by this evaluator.")
        source = self.eval(body.get("Expression"), scope, frozenset({"entity", "anyURI"}))
        if not isinstance(source, Value) or source.dt not in ("entity", "anyURI"):
            raise processing_error(
                "The Expression of an EntityAttributeDesignator must give one entity or anyURI value.")
        if source.dt == "entity":
            # Section 7.20: the attributes of the entity value. Section 7.45: no Category.
            attributes = source.v.get("Attribute") or []
            values = match_values(attributes, attribute_id, data_type, issuer, self.config)
            detail = MissingAttribute(attribute_id, data_type, None, issuer)
        else:
            # Section 7.20: the request's attribute category with that identifier.
            values = self.context.designate(source.v, attribute_id, data_type, issuer)
            detail = MissingAttribute(attribute_id, data_type, source.v, issuer)
        return self._bag(values, data_type, body, detail)

    # -- Sections 7.25, 8.8 ---------------------------------------------------------------------

    def _variable(self, body: dict, scope: Scope) -> Value | Bag:
        name = body.get("VariableId")
        binding = scope.lookup(name)
        if binding is None:
            raise processing_error(f"The variable reference {name} does not resolve (Section 8.8).")
        return binding.get()

    def bind_variables(self, owner: dict, scope: Scope) -> Scope:
        """A new scope holding *owner*'s VariableDefinitions (Section 7.13), in *scope*."""
        inner = Scope(scope)
        for definition in owner.get("VariableDefinition") or []:
            expr = definition.get("Expression")
            inner.bind(definition.get("VariableId"),
                       lambda expr=expr: self.eval(expr, inner, None))
        return inner

    # -- Sections 7.6, 7.11, 7.26, 7.49 ---------------------------------------------------------

    def bind_parameters(self, parameters: list[dict], arguments: list, caller: Scope,
                        what: str) -> Scope:
        """The scope of a parameterized policy or shared variable: each parameter bound to its
        argument, evaluated in the caller's scope, or to its default value."""
        named = [a for a in arguments if isinstance(a, dict) and "NamedArgument" in a]
        if named and len(named) != len(arguments):
            raise processing_error(f"The arguments of {what} mix positional and named arguments.")
        by_name: dict[str, Any] = {}
        if named:
            for a in named:
                name = a["NamedArgument"].get("Name")
                if name in by_name:
                    raise processing_error(f"{what} is given the argument {name} twice.")
                by_name[name] = a["NamedArgument"].get("Expression")
            unknown = set(by_name) - {p.get("Name") for p in parameters}
            if unknown:
                raise processing_error(f"{what} has no parameter {sorted(unknown)[0]}.")
        elif len(arguments) > len(parameters):
            raise processing_error(f"{what} takes {len(parameters)} arguments, not {len(arguments)}.")
        else:
            by_name = {p.get("Name"): arguments[i] for i, p in enumerate(parameters)
                       if i < len(arguments)}

        params = Scope(self.root)
        for parameter in parameters:
            name = parameter.get("Name")
            declared = parameter.get("DataType") or STRING
            dt = type_name(declared)
            if dt is None:
                raise processing_error(f"The data type {declared} is not supported by this evaluator.")
            is_bag = parameter.get("IsBag") is True
            if name in by_name:
                expr, where = by_name[name], caller
            elif parameter.get("Expression") is not None:
                # Section 7.6: the default value, used when no argument is given. It is evaluated
                # outside any policy's variables (reading: the definition's own outer scope).
                expr, where = parameter["Expression"], self.root
            else:
                raise processing_error(f"{what} is given no argument for its parameter {name}.")

            # An argument is the caller's expression: it is evaluated as the caller would, with
            # the shared variables the caller was inside, not those it is passed into. Section
            # 7.14 forbids a definition's own expression from referring to it; an argument such
            # as the inner reference of f(f(1)) is not that.
            # A default value belongs to the definition, so it keeps the stack it is evaluated in.
            callers = list(self._active_shared) if name in by_name else None

            def compute(expr=expr, where=where, dt=dt, is_bag=is_bag, name=name, callers=callers):
                if callers is None:
                    value = self.eval(expr, where, dt)
                else:
                    active, self._active_shared = self._active_shared, list(callers)
                    try:
                        value = self.eval(expr, where, dt)
                    finally:
                        self._active_shared = active
                if is_bag != isinstance(value, Bag):
                    raise processing_error(
                        f"The argument for parameter {name} of {what} must be "
                        f"{'a bag' if is_bag else 'a single value'}.")
                return value

            params.bind(name, compute)
        return params

    def _shared_variable(self, body: dict, caller: Scope) -> Value | Bag:
        identifier = body.get("Id")
        candidates = [d for d in self.bundle.shared_variables if d.get("Id") == identifier]
        if not candidates:
            raise processing_error(f"The shared variable {identifier} does not resolve.")
        definition = select_definition(candidates, body.get("Version"), f"the shared variable {identifier}")
        key = id(definition)
        if key in self._active_shared:
            raise processing_error(f"The shared variable {identifier} refers to itself (a circular reference).")
        what = f"the shared variable {identifier}"
        params = self.bind_parameters(definition.get("Parameter") or [], body.get("Argument") or [],
                                      caller, what)
        self._active_shared.append(key)
        try:
            return self.eval(definition.get("Expression"), params, None)
        finally:
            self._active_shared.pop()
