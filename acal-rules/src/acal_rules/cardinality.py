"""Bag versus single value: a static check of every expression in a document.

An attribute designator or selector yields a *bag*; most functions take *single* values;
a few take bags. The two must be bridged explicitly — reduced with ``<type>-one-and-only``,
or lifted with ``<type>-is-in`` or a higher-order function — and a document that does not
is wrong in a way no PDP can evaluate. It is also structurally well-formed: the schemas
admit it and no catalog rule notices, which is why this check exists.

The check works out the *kind* of each expression — single value, bag, or function — from
what the specification says about it:

- ``Value`` is a single value; a ``Function`` object is a function.
- A designator or selector (any profile) is a bag.
- ``Apply`` returns what its function's signature says (:mod:`acal_rules.functions`).
- ``ForAny`` and ``ForAll`` are single (Boolean) values; ``Select`` and ``Map`` are bags.
- A ``VariableReference`` has the kind of what it names: an enclosing variable definition
  (resolved, with cycle protection), a parameter (by its ``IsBag``), or the quantified
  variable of an enclosing quantified expression (a single value).
- A ``SharedVariableReference`` has the kind of the definition's expression, if the
  definition is in the document or an included one.

Function identifiers are resolved through the document's short identifier sets, strictly:
a name that does not resolve is left to ``short-identifier-resolves`` and nothing is
concluded about it here. Wherever a kind cannot be determined, nothing is reported — every
finding is a definite contradiction of the specification, never a guess.
"""
from __future__ import annotations

from typing import Any, Callable

from .functions import BAG, EITHER, FUNCTION, SINGLE, Signature, local_name, signature
from .issues import Severity, ValidationIssue
from .shortids import SCOPE_KEYS, ShortIdSets, Unresolvable

_SPEC_FUNCTIONS = "ACAL Annex C.3 (function signatures)"
_SPEC_QUANTIFIED = "ACAL §7.27 (QuantifiedExpressionType)"
_SPEC_CONDITION = "ACAL §7.7, §8.7, §8.9 (a Boolean expression evaluating to true or false)"
_SPEC_PARAMETER = "ACAL §7.6 / §7.26 (Parameter IsBag)"

# Every property the structure schemas type BooleanExpressionType: Rule.Condition,
# NoticeExpression.Condition and Policy.Target.
_BOOLEAN_SLOTS = frozenset({"Condition", "Target"})

_QUANTIFIERS = {"ForAny": SINGLE, "ForAll": SINGLE, "Select": BAG, "Map": BAG}

# Properties whose contents are data, not expressions: a structured value or request
# content may hold any keys at all, including "Apply" or "Condition".
_OPAQUE = frozenset({"Value", "Content", "ShortIdSet"})

_KIND_TEXT = {SINGLE: "a single value", BAG: "a bag", FUNCTION: "a Function object"}

Kind = str | None


def _is_designator_or_selector(key: str) -> bool:
    return key.endswith("AttributeDesignator") or key.endswith("AttributeSelector")


class _Env:
    """Variables in scope: name → a fixed kind, or a definition to resolve on demand."""

    def __init__(self, parent: "_Env | None" = None) -> None:
        self.parent = parent
        self.fixed: dict[str, Kind] = {}
        self.defined: dict[str, tuple[Any, "_Env", Any]] = {}

    def lookup(self, name: str):
        env: _Env | None = self
        while env is not None:
            if name in env.fixed:
                return ("fixed", env.fixed[name])
            if name in env.defined:
                return ("defined", env.defined[name])
            env = env.parent
        return None


class _Checker:
    def __init__(self, document: Any, extra_docs: list[Any], sets: ShortIdSets,
                 out: list[ValidationIssue]) -> None:
        self.sets = sets
        self.out = out
        self.shared: dict[str, list[tuple[dict, Any]]] = {}
        self.policies: dict[str, list[dict]] = {}
        for doc in [document, *extra_docs]:
            self._index(doc)
        self._resolving: set[int] = set()
        self._memo: dict[int, Kind] = {}

    # -- indexes ------------------------------------------------------------------------

    def _index(self, node: Any, parent_key: str | None = None) -> None:
        if isinstance(node, dict):
            if parent_key == "SharedVariableDefinition" and isinstance(node.get("Id"), str):
                self.shared.setdefault(node["Id"], []).append(
                    (node, node.get("ShortIdSetReference") or []))
            if parent_key == "Policy" and isinstance(node.get("PolicyId"), str):
                self.policies.setdefault(node["PolicyId"], []).append(node)
            for key, value in node.items():
                self._index(value, key)
        elif isinstance(node, list):
            for item in node:
                self._index(item, parent_key)

    # -- resolution ---------------------------------------------------------------------

    def _resolve(self, identifier: Any, refs: Any) -> str | None:
        if not isinstance(identifier, str):
            return None
        try:
            return self.sets.scope(refs).evaluate(identifier)
        except Unresolvable:
            return None

    def _signature(self, apply_: dict, refs: Any) -> tuple[str | None, Signature | None]:
        full = self._resolve(apply_.get("FunctionId"), refs)
        return full, signature(full)

    def kind(self, expr: Any, env: _Env, refs: Any) -> Kind:
        """The kind of an expression, or None when it cannot be determined statically."""
        if not isinstance(expr, dict) or len(expr) != 1:
            return None
        (key, body), = expr.items()
        if key == "Value":
            return SINGLE
        if key == "Function":
            return FUNCTION
        if _is_designator_or_selector(key):
            return BAG
        if key in _QUANTIFIERS:
            return _QUANTIFIERS[key]
        if key == "NamedArgument" and isinstance(body, dict):
            return self.kind(body.get("Expression"), env, refs)
        if key == "Apply" and isinstance(body, dict):
            _, sig = self._signature(body, refs)
            return sig.returns if sig else None
        if key == "VariableReference" and isinstance(body, dict):
            found = env.lookup(body.get("VariableId"))
            if found is None:
                return None
            how, what = found
            if how == "fixed":
                return what
            def_expr, def_env, def_refs = what
            return self._memoised(def_expr, lambda: self.kind(def_expr, def_env, def_refs))
        if key == "SharedVariableReference" and isinstance(body, dict):
            kinds = {self._shared_kind(d, r) for d, r in self.shared.get(body.get("Id"), [])}
            return kinds.pop() if len(kinds) == 1 else None
        return None

    def _memoised(self, expr: Any, compute: Callable[[], Kind]) -> Kind:
        key = id(expr)
        if key in self._memo:
            return self._memo[key]
        if key in self._resolving:
            return None  # a reference cycle; reported by its own rule
        self._resolving.add(key)
        try:
            result = compute()
        finally:
            self._resolving.discard(key)
        self._memo[key] = result
        return result

    def _shared_kind(self, definition: dict, refs: Any) -> Kind:
        expr = definition.get("Expression")
        env = self._parameter_env(definition, None)
        return self._memoised(expr, lambda: self.kind(expr, env, refs))

    @staticmethod
    def _parameter_env(owner: dict, parent: _Env | None) -> _Env:
        env = _Env(parent)
        for param in owner.get("Parameter") or []:
            if isinstance(param, dict) and isinstance(param.get("Name"), str):
                env.fixed[param["Name"]] = BAG if param.get("IsBag") is True else SINGLE
        return env

    @staticmethod
    def _add_definitions(owner: dict, env: _Env, refs: Any) -> None:
        for definition in owner.get("VariableDefinition") or []:
            if isinstance(definition, dict) and isinstance(definition.get("VariableId"), str):
                env.defined[definition["VariableId"]] = (definition.get("Expression"), env, refs)

    # -- reporting ----------------------------------------------------------------------

    def report(self, path: str, rule: str, message: str, spec: str) -> None:
        self.out.append(ValidationIssue(
            severity=Severity.ERROR, message=message, path=path,
            rule_id=f"acal:{rule}", spec_ref=spec,
        ))

    def expect(self, actual: Kind, expected: str, path: str, what: str, spec: str) -> None:
        """Report *actual* where *expected* is required; silent when either is unknown."""
        if actual is None or expected == EITHER and actual != FUNCTION or actual == expected:
            return
        if actual == FUNCTION:
            self.report(path, "function-argument-kind",
                        f"{what} is a Function object, which is only an argument of a "
                        f"higher-order function, in its first position.", spec)
        elif expected == FUNCTION:
            self.report(path, "function-argument-kind",
                        f"{what} must be a Function object naming a function, but it is "
                        f"{_KIND_TEXT[actual]}.", spec)
        elif expected == SINGLE:
            self.report(path, "no-bag-in-single-value-function",
                        f"{what} is a bag-valued expression, but a single value is "
                        f"required. Reduce the bag with <type>-one-and-only, or lift the "
                        f"comparison with <type>-is-in or a higher-order function such as "
                        f"any-of-any.", spec)
        else:
            self.report(path, "bag-argument-is-bag",
                        f"{what} is a single value, but a bag is required. Wrap it with "
                        f"<type>-bag, or use an attribute designator.", spec)

    # -- the walk -----------------------------------------------------------------------

    def walk(self, node: Any, path: str, env: _Env, refs: Any,
             parent_key: str | None = None) -> None:
        if isinstance(node, list):
            for i, item in enumerate(node):
                self.walk(item, f"{path}[{i}]", env, refs, parent_key)
            return
        if not isinstance(node, dict):
            return

        # Entering an object that opens a scope.
        if parent_key in SCOPE_KEYS:
            refs = node.get("ShortIdSetReference") or []
        if parent_key == "Policy":
            env = self._parameter_env(node, env)
            self._add_definitions(node, env, refs)
            self._check_parameter_defaults(node, path, env, refs)
        elif parent_key == "SharedVariableDefinition":
            env = self._parameter_env(node, None)
            self._check_parameter_defaults(node, path, env, refs)
        elif parent_key == "Rule":
            env = _Env(env)
            self._add_definitions(node, env, refs)

        for key, value in node.items():
            child = f"{path}.{key}" if path else key
            if key in _OPAQUE:
                continue
            if key == "Apply" and isinstance(value, dict):
                self._check_apply(value, child, env, refs)
            elif key in _QUANTIFIERS and isinstance(value, dict) and "Iterant" in value:
                self._check_quantified(key, value, child, env, refs)
                continue  # walked inside, with the quantified variable in scope
            elif key in _BOOLEAN_SLOTS:
                self.expect(self.kind(value, env, refs), SINGLE, child,
                            f"The {key}", _SPEC_CONDITION)
            elif key in ("SharedVariableReference", "PolicyReference") and isinstance(value, dict):
                self._check_reference_arguments(key, value, child, env, refs)
            self.walk(value, child, env, refs, key)

    def _check_apply(self, apply_: dict, path: str, env: _Env, refs: Any) -> None:
        full, sig = self._signature(apply_, refs)
        if sig is None:
            return
        name = local_name(full)
        arguments = apply_.get("Argument") or []
        if not isinstance(arguments, list):
            return
        count = len(arguments)
        if count < sig.min_args or (sig.max_args is not None and count > sig.max_args):
            self.report(path, "function-arity",
                        f"'{name}' takes {sig.arity_text()}, but is applied to {count}.",
                        _SPEC_FUNCTIONS)
        kinds = [self.kind(a, env, refs) for a in arguments]
        for index, (argument, actual) in enumerate(zip(arguments, kinds)):
            expected = sig.kind_at(index)
            if expected is None:
                continue
            self.expect(actual, expected, f"{path}.Argument[{index}]",
                        f"Argument {index} of '{name}'", _SPEC_FUNCTIONS)
            if expected == FUNCTION and actual == FUNCTION:
                self._check_named_function(name, sig, argument, count - 1,
                                           f"{path}.Argument[{index}]", refs)
        if sig.one_bag and count >= 2:
            rest = kinds[1:]
            bags = rest.count(BAG)
            if bags > 1 or (bags == 0 and None not in rest and FUNCTION not in rest):
                found = "none" if bags == 0 else str(bags)
                self.report(path, "higher-order-function-one-bag",
                            f"Of the arguments of '{name}' after the function, exactly one "
                            f"must be a bag and the rest single values; {found} "
                            f"{'is a bag' if bags == 1 else 'are bags'}."
                            + (" Use any-of-any to compare several bags." if bags > 1 else ""),
                            _SPEC_FUNCTIONS)

    def _check_named_function(self, outer: str, outer_sig: Signature, argument: dict,
                              arity: int, path: str, refs: Any) -> None:
        """The function a higher-order function applies must take *arity* single values."""
        full = self._resolve((argument.get("Function") or {}).get("Id"), refs)
        inner = signature(full)
        if inner is None:
            return
        name = local_name(full)
        if outer_sig.max_args is not None:  # all-of-any and friends: two values per call
            arity = 2
        too_few = arity < inner.min_args
        too_many = inner.max_args is not None and arity > inner.max_args
        takes_bags = any(inner.kind_at(i) not in (SINGLE, None) for i in range(arity))
        returns_bag = inner.returns != SINGLE
        if too_few or too_many or takes_bags or returns_bag:
            reason = (
                f"it takes {inner.arity_text()}, not {arity}" if too_few or too_many
                else "it takes a bag argument" if takes_bags
                else "it returns a bag"
            )
            self.report(path, "function-argument-kind",
                        f"'{outer}' applies '{name}' to {arity} single value"
                        f"{'s' if arity != 1 else ''} at a time and needs a single "
                        f"value back, but {reason}.", _SPEC_FUNCTIONS)

    def _check_quantified(self, key: str, body: dict, path: str, env: _Env, refs: Any) -> None:
        self.expect(self.kind(body.get("Domain"), env, refs), BAG, f"{path}.Domain",
                    f"The Domain of {key}", _SPEC_QUANTIFIED)
        self.walk(body.get("Domain"), f"{path}.Domain", env, refs, "Domain")
        inner = _Env(env)
        if isinstance(body.get("VariableId"), str):
            inner.fixed[body["VariableId"]] = SINGLE
        self.expect(self.kind(body.get("Iterant"), inner, refs), SINGLE, f"{path}.Iterant",
                    f"The Iterant of {key}", _SPEC_QUANTIFIED)
        self.walk(body.get("Iterant"), f"{path}.Iterant", inner, refs, "Iterant")

    def _check_parameter_defaults(self, owner: dict, path: str, env: _Env, refs: Any) -> None:
        for i, param in enumerate(owner.get("Parameter") or []):
            if not isinstance(param, dict) or "Expression" not in param:
                continue
            expected = BAG if param.get("IsBag") is True else SINGLE
            self._expect_parameter(self.kind(param["Expression"], _Env(), refs), expected,
                                   f"{path}.Parameter[{i}].Expression",
                                   f"The default of parameter {param.get('Name')!r}")

    def _check_reference_arguments(self, key: str, ref: dict, path: str, env: _Env,
                                   refs: Any) -> None:
        arguments = ref.get("Argument")
        if not isinstance(arguments, list):
            return
        if key == "SharedVariableReference":
            definitions = [d for d, _ in self.shared.get(ref.get("Id"), [])]
        else:
            definitions = self.policies.get(ref.get("Id"), [])
        param_lists = [d.get("Parameter") or [] for d in definitions]
        if len(param_lists) != 1:
            return  # unknown, or several versions that may differ
        params = [p for p in param_lists[0] if isinstance(p, dict)]
        by_name = {p.get("Name"): p for p in params}
        for i, argument in enumerate(arguments):
            if isinstance(argument, dict) and "NamedArgument" in argument:
                named = argument["NamedArgument"] or {}
                param = by_name.get(named.get("Name"))
            else:
                param = params[i] if i < len(params) else None
            if param is None:
                continue
            expected = BAG if param.get("IsBag") is True else SINGLE
            self._expect_parameter(self.kind(argument, env, refs), expected,
                                   f"{path}.Argument[{i}]",
                                   f"The argument for parameter {param.get('Name')!r}")

    def _expect_parameter(self, actual: Kind, expected: str, path: str, what: str) -> None:
        if actual is None or actual == expected:
            return
        if actual == FUNCTION:
            self.report(path, "function-argument-kind",
                        f"{what} is a Function object, which is not a value.", _SPEC_PARAMETER)
            return
        declared = "IsBag: true" if expected == BAG else "IsBag false (the default)"
        self.report(path, "parameter-bag-agreement",
                    f"{what} is {_KIND_TEXT[actual]}, but the parameter is declared "
                    f"{declared}.", _SPEC_PARAMETER)


def check_cardinality(document: Any, out: list[ValidationIssue],
                      context: dict | None = None) -> None:
    """Supplementary check: bag versus single value, everywhere it is decidable.

    Rules reported: ``no-bag-in-single-value-function`` (a bag where a single value is
    required, including a Condition and a quantified Iterant), ``bag-argument-is-bag``
    (the reverse, including a quantified Domain), ``function-arity``,
    ``function-argument-kind`` (a Function object out of place, or one a higher-order
    function cannot apply), ``higher-order-function-one-bag`` and
    ``parameter-bag-agreement``.
    """
    context = context or {}
    sets: ShortIdSets = context.get("shortids") or ShortIdSets()
    checker = _Checker(document, context.get("extra_docs") or [], sets, out)
    checker.walk(document, "", _Env(), None)
