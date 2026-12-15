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
from .values import DATATYPE_PREFIX, bare_value_contradiction
_STRING = "string"
from .issues import Severity, ValidationIssue
from .shortids import SCOPE_KEYS, ShortIdSets, Unresolvable

_SPEC_FUNCTIONS = "ACAL Annex C.3 (function signatures)"
_SPEC_QUANTIFIED = "ACAL §7.27 (QuantifiedExpressionType)"
_SPEC_CONDITION = "ACAL §7.7, §8.7, §8.9 (a Boolean expression evaluating to true or false)"
_SPEC_PARAMETER = "ACAL §7.6 / §7.26 (Parameter IsBag)"
_SPEC_VARIABLES = "ACAL §7.25, §8.8 (VariableReference)"
_SPEC_POLICY_REFERENCES = "ACAL §8.13 (PolicyReference evaluation)"
_SPEC_TYPES = "ACAL §7.15 (expected data types), Annex C.3 (function signatures)"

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

    def __init__(self, parent: "_Env | None" = None, shared: bool = False) -> None:
        self.parent = parent
        self.fixed: dict[str, Kind] = {}
        self.types: dict[str, str | None] = {}  # data types of the fixed entries
        self.defined: dict[str, tuple[Any, "_Env", Any]] = {}
        # Inside a SharedVariableDefinition, where only parameters may be referenced; a
        # reference to anything else is the catalog's shared-variable-definition-no-variable-
        # reference, not reported twice here.
        self.shared = shared or (parent.shared if parent else False)

    def lookup(self, name: str):
        env: _Env | None = self
        while env is not None:
            if name in env.fixed:
                return ("fixed", env.fixed[name], env.types.get(name))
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
        self._type_memo: dict[int, str | None] = {}
        self._type_resolving: set[int] = set()
        self._enclosing: list[Any] = []  # PolicyIds of the policies around the current node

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
            how, what = found[0], found[1]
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
        env = self._parameter_env(definition, None, refs=refs)
        return self._memoised(expr, lambda: self.kind(expr, env, refs))

    def _parameter_env(self, owner: dict, parent: _Env | None, shared: bool = False,
                       refs: Any = None) -> _Env:
        env = _Env(parent, shared=shared)
        for param in owner.get("Parameter") or []:
            if isinstance(param, dict) and isinstance(param.get("Name"), str):
                env.fixed[param["Name"]] = BAG if param.get("IsBag") is True else SINGLE
                env.types[param["Name"]] = self._parameter_type(param, refs)
        return env

    def _parameter_type(self, param: dict, refs: Any) -> str | None:
        """A parameter's data type: its DataType, which defaults to string (§7.6)."""
        if "DataType" not in param:
            return _STRING
        return self._type_name(param.get("DataType"), refs)

    def _type_name(self, identifier: Any, refs: Any) -> str | None:
        """A DataType identifier as a type name: ``integer`` for ACAL's, the URI otherwise."""
        full = self._resolve(identifier, refs)
        if full is None:
            return None
        return full[len(DATATYPE_PREFIX):] if full.startswith(DATATYPE_PREFIX) else full

    def dtype(self, expr: Any, env: _Env, refs: Any) -> str | None:
        """The data type of an expression where the document states it, else None.

        Only stated types count: an omitted DataType takes the expected type from its
        context (§7.15 rule 2), so it can never disagree with it.
        """
        if not isinstance(expr, dict) or len(expr) != 1:
            return None
        (key, body), = expr.items()
        if key == "Value" or _is_designator_or_selector(key):
            if isinstance(body, dict) and "DataType" in body:
                return self._type_name(body["DataType"], refs)
            return None
        if key == "NamedArgument" and isinstance(body, dict):
            return self.dtype(body.get("Expression"), env, refs)
        if key in ("ForAny", "ForAll"):
            return "boolean"
        if key == "Select" and isinstance(body, dict):
            return self.dtype(body.get("Domain"), env, refs)
        if key == "Map" and isinstance(body, dict):
            return self.dtype(body.get("Iterant"), self._quantified_env(body, env, refs), refs)
        if key == "Apply" and isinstance(body, dict):
            full, sig = self._signature(body, refs)
            if sig is None:
                return None
            if sig.return_type is None and local_name(full) == "map":
                inner = self._applied_signature(body, refs)
                return inner.return_type if inner else None
            return sig.return_type
        if key == "VariableReference" and isinstance(body, dict):
            found = env.lookup(body.get("VariableId"))
            if found is None:
                return None
            if found[0] == "fixed":
                return found[2]
            def_expr, def_env, def_refs = found[1]
            return self._type_memoised(def_expr, lambda: self.dtype(def_expr, def_env, def_refs))
        if key == "SharedVariableReference" and isinstance(body, dict):
            types = set()
            for definition, def_refs in self.shared.get(body.get("Id"), []):
                d_env = self._parameter_env(definition, None, refs=def_refs)
                d_expr = definition.get("Expression")
                types.add(self._type_memoised(
                    d_expr, lambda: self.dtype(d_expr, d_env, def_refs)))
            return types.pop() if len(types) == 1 else None
        return None

    def _type_memoised(self, expr: Any, compute: Callable[[], str | None]) -> str | None:
        key = id(expr)
        if key in self._type_memo:
            return self._type_memo[key]
        if key in self._type_resolving:
            return None
        self._type_resolving.add(key)
        try:
            result = compute()
        finally:
            self._type_resolving.discard(key)
        self._type_memo[key] = result
        return result

    def _applied_signature(self, apply_: dict, refs: Any) -> Signature | None:
        """The signature of the function a higher-order Apply names in its first argument."""
        arguments = apply_.get("Argument") or []
        if not arguments or not isinstance(arguments[0], dict) or "Function" not in arguments[0]:
            return None
        return signature(self._resolve((arguments[0]["Function"] or {}).get("Id"), refs))

    def _quantified_env(self, body: dict, env: _Env, refs: Any) -> _Env:
        """The scope of a quantified expression's Iterant: the variable is one Domain value."""
        inner = _Env(env)
        if isinstance(body.get("VariableId"), str):
            inner.fixed[body["VariableId"]] = SINGLE
            inner.types[body["VariableId"]] = self.dtype(body.get("Domain"), env, refs)
        return inner

    def expect_representation(self, expr: Any, expected: str | None, path: str,
                              what: str) -> None:
        """A bare value must be writable as the type it takes from its context.

        A function argument, a quantified Iterant and a parameter's argument each inherit an
        expected type, and a bare value takes that type; the serializations forbid a bare
        string for Integer, Double or Boolean, and a native number or Boolean for anything
        else. (Where the catalog names the parent DataType, the same rule runs over the
        catalog's locations instead.)
        """
        if expected is None or not isinstance(expr, dict) or set(expr) != {"Value"}:
            return
        value = expr["Value"]
        if isinstance(value, (dict, list)):
            return  # the typed form, or structured content
        full = expected if ":" in expected else DATATYPE_PREFIX + expected
        found = bare_value_contradiction(value, full)
        if found:
            self.out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=f"{what} is {found} ({value!r}), which cannot denote a value of data "
                        f"type {expected}, the type it takes here.",
                path=path, rule_id="acal:value-representation-matches-datatype",
                spec_ref=_SPEC_TYPES,
                hint="Write the value in the form its type takes: a native boolean or number "
                     "for Boolean, Integer and Double, or the typed {DataType, Value} form.",
            ))

    def expect_type(self, actual: str | None, expected: str | None, path: str, what: str,
                    rule: str = "function-argument-datatype") -> None:
        """Report a stated type that contradicts the expected one; silent when either is open."""
        if actual is None or expected is None or actual == expected:
            return
        self.report(path, rule, f"{what} has data type {actual}, but {expected} is required.",
                    _SPEC_TYPES)

    def _add_definitions(self, owner: dict, env: _Env, refs: Any, path: str) -> None:
        added = []
        for i, definition in enumerate(owner.get("VariableDefinition") or []):
            if isinstance(definition, dict) and isinstance(definition.get("VariableId"), str):
                env.defined[definition["VariableId"]] = (definition.get("Expression"), env, refs)
                added.append((definition["VariableId"], f"{path}.VariableDefinition[{i}]"))
        for name, def_path in added:
            if self._on_a_cycle(name, env):
                self.report(def_path, "variable-reference-acyclic",
                            f"VariableDefinition {name!r} refers to itself, directly or through "
                            f"other variables; circular references are invalid.", _SPEC_VARIABLES)

    def _on_a_cycle(self, name: str, env: _Env) -> bool:
        """Whether following *name*'s references, through definitions in scope, returns to it."""
        start = env.lookup(name)
        if start is None or start[0] != "defined":
            return False
        target = id(start[1][0])
        seen: set[int] = set()
        stack = [start[1]]
        while stack:
            expr, def_env, _ = stack.pop()
            for ref in _variable_references(expr):
                found = def_env.lookup(ref)
                if found is None or found[0] != "defined":
                    continue
                key = id(found[1][0])
                if key == target:
                    return True
                if key not in seen:
                    seen.add(key)
                    stack.append(found[1])
        return False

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
            env = self._parameter_env(node, env, refs=refs)
            self._add_definitions(node, env, refs, path)
            self._check_parameter_defaults(node, path, env, refs)
        elif parent_key == "SharedVariableDefinition":
            env = self._parameter_env(node, None, shared=True, refs=refs)
            self._check_parameter_defaults(node, path, env, refs)
        elif parent_key == "Rule":
            env = _Env(env)
            self._add_definitions(node, env, refs, path)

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
                self.expect_type(self.dtype(value, env, refs), "boolean", child,
                                 f"The {key}", rule="boolean-expression-datatype")
            elif key in ("SharedVariableReference", "PolicyReference") and isinstance(value, dict):
                self._check_reference_arguments(key, value, child, env, refs)
                if key == "PolicyReference":
                    self._check_policy_reference_cycle(value, child)
            elif key == "VariableReference" and isinstance(value, dict):
                name = value.get("VariableId")
                if isinstance(name, str) and env.lookup(name) is None and not env.shared:
                    self.report(child, "variable-reference-resolves",
                                f"VariableReference {name!r} names no VariableDefinition of an "
                                f"enclosing Rule or Policy, no parameter, and no quantified "
                                f"variable whose Iterant contains it.", _SPEC_VARIABLES)
            if key == "Policy" and isinstance(value, dict):
                self._enclosing.append(value.get("PolicyId"))
                try:
                    self.walk(value, child, env, refs, key)
                finally:
                    self._enclosing.pop()
                continue
            if key == "Policy" and isinstance(value, list):
                for i, item in enumerate(value):
                    self._enclosing.append(item.get("PolicyId") if isinstance(item, dict) else None)
                    try:
                        self.walk(item, f"{child}[{i}]", env, refs, key)
                    finally:
                        self._enclosing.pop()
                continue
            self.walk(value, child, env, refs, key)

    def _check_policy_reference_cycle(self, ref: dict, path: str) -> None:
        """A reference that leads into a cycle of references, wherever the cycle lies.

        Evaluating the reference follows it into the cycle and never returns (§8.13), whether
        the cycle passes back through the policy holding the reference or lies wholly among
        the policies it references. Followed through the document and its includes; a policy
        id with several versions is not followed, since which one is meant is not known here.
        """
        target = ref.get("Id")
        if not isinstance(target, str):
            return
        enclosing = [p for p in self._enclosing if isinstance(p, str)]
        cycle = self._reference_cycle(target, enclosing)
        if cycle:
            self.report(path, "policy-reference-acyclic",
                        f"PolicyReference {target!r} leads into a cycle of policy references "
                        f"({' -> '.join(cycle)}); circular policy references are invalid.",
                        _SPEC_POLICY_REFERENCES)

    def _reference_cycle(self, start: str, enclosing: list[str]) -> list[str] | None:
        """The first cycle reachable from *start*, as the ids around it, or None.

        The policies enclosing the reference count as already on the path, so a reference back
        to one of them is a cycle too.
        """
        path: list[str] = list(enclosing)
        on_path = set(path)
        done: set[str] = set()

        def visit(node: str) -> list[str] | None:
            if node in on_path:
                return path[path.index(node):] + [node]
            if node in done:
                return None
            definitions = self.policies.get(node, [])
            if len(definitions) != 1:
                done.add(node)
                return None
            path.append(node)
            on_path.add(node)
            try:
                for nxt in _policy_references(definitions[0]):
                    found = visit(nxt)
                    if found:
                        return found
            finally:
                path.pop()
                on_path.discard(node)
            done.add(node)
            return None

        return visit(start)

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
        applied = self._applied_signature(apply_, refs) if sig.kind_at(0) == FUNCTION else None
        for index, argument in enumerate(arguments):
            expected_type = sig.type_at(index)
            if sig.kind_at(0) == FUNCTION and index > 0 and applied is not None:
                # A higher-order function hands each value after the function to the applied
                # function, in order: any-of(f, a, b) calls f(a, b) for each bag value.
                expected_type = applied.type_at(index - 1)
            self.expect_type(self.dtype(argument, env, refs), expected_type,
                             f"{path}.Argument[{index}]", f"Argument {index} of '{name}'")
            self.expect_representation(argument, expected_type, f"{path}.Argument[{index}]",
                                       f"Argument {index} of '{name}'")
        if applied is not None and local_name(full) != "map" and applied.return_type \
                and applied.return_type != "boolean":
            self.report(f"{path}.Argument[0]", "function-argument-datatype",
                        f"'{name}' needs a Boolean function, but the function it applies "
                        f"returns {applied.return_type}.", _SPEC_TYPES)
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
        inner = self._quantified_env(body, env, refs)
        self.expect(self.kind(body.get("Iterant"), inner, refs), SINGLE, f"{path}.Iterant",
                    f"The Iterant of {key}", _SPEC_QUANTIFIED)
        iterant = body.get("Iterant")
        # A Value Iterant's DataType is the catalog's quantified-iterant-valuetype-datatype-
        # boolean; any other expression is checked here.
        if key != "Map" and not (isinstance(iterant, dict) and "Value" in iterant):
            self.expect_type(self.dtype(iterant, inner, refs), "boolean", f"{path}.Iterant",
                             f"The Iterant of {key}", rule="boolean-expression-datatype")
        if key != "Map":
            self.expect_representation(iterant, "boolean", f"{path}.Iterant",
                                       f"The Iterant of {key}")
        self.walk(body.get("Iterant"), f"{path}.Iterant", inner, refs, "Iterant")

    def _check_parameter_defaults(self, owner: dict, path: str, env: _Env, refs: Any) -> None:
        for i, param in enumerate(owner.get("Parameter") or []):
            if not isinstance(param, dict) or "Expression" not in param:
                continue
            expected = BAG if param.get("IsBag") is True else SINGLE
            self._expect_parameter(self.kind(param["Expression"], _Env(), refs), expected,
                                   f"{path}.Parameter[{i}].Expression",
                                   f"The default of parameter {param.get('Name')!r}")
            if "Value" not in param["Expression"]:
                self.expect_type(self.dtype(param["Expression"], _Env(), refs),
                                 self._parameter_type(param, refs),
                                 f"{path}.Parameter[{i}].Expression",
                                 f"The default of parameter {param.get('Name')!r}",
                                 rule="parameter-datatype-agreement")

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
            expression = argument.get("NamedArgument", {}).get("Expression") \
                if isinstance(argument, dict) and "NamedArgument" in argument else argument
            self.expect_representation(expression, self._parameter_type(param, refs),
                                       f"{path}.Argument[{i}]",
                                       f"The argument for parameter {param.get('Name')!r}")
            # A Value argument's DataType is the catalog's argument-datatype-agreement rules.
            if not (isinstance(expression, dict) and "Value" in expression):
                self.expect_type(self.dtype(argument, env, refs),
                                 self._parameter_type(param, refs), f"{path}.Argument[{i}]",
                                 f"The argument for parameter {param.get('Name')!r}",
                                 rule="parameter-datatype-agreement")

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


def _variable_references(expr: Any) -> list[str]:
    """Every VariableId referenced inside an expression (values are data, not searched)."""
    found: list[str] = []
    def visit(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in _OPAQUE:
                    continue
                if key == "VariableReference" and isinstance(value, dict) \
                        and isinstance(value.get("VariableId"), str):
                    found.append(value["VariableId"])
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)
    visit(expr)
    return found


def _policy_references(policy: dict) -> list[str]:
    """The Ids of every PolicyReference inside a policy, nested policies included."""
    found: list[str] = []
    def visit(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "PolicyReference" and isinstance(value, dict) \
                        and isinstance(value.get("Id"), str):
                    found.append(value["Id"])
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)
    visit(policy)
    return found


def check_expressions(document: Any, out: list[ValidationIssue],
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
