"""Evaluator for the ACAL v1.0 higher-order constraint catalog, shared by every validator.

Reads the machine-readable constraint catalog (acal-core-yaml-v1.0-constraints.yaml) and
evaluates each rule, plus the supplementary model checks, against a document in the ACAL
document model (the JACAL shape). YACAL and JACAL documents are that shape once parsed;
XACML 4.0 documents are read into it by acal-core's XACML 4.0 reader.

Rule ids are built with the prefix "acal" ("acal:", "acal-skip:", "acal-eval-error:") and spec
references with a "<SERIALIZATION>" placeholder; evaluate() renames both for its caller
(prefix "jacal" and serialization "JACAL", for example).

Path notation used by the catalog:
  $           document root
  .Property   access dict key
  []          iterate sequence items
  ..Property  every descendant property of that name, at any depth; a sequence value
              yields its items
A path without a leading '$' is relative: to the objects an ObjectLocations list
reaches, or to the node a rule is already examining.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

from .issues import Severity, ValidationIssue
from .shortids import IDENTIFIER_PROPERTIES, SCOPE_KEYS, ShortIdSets, Unresolvable, identifier_values

_yaml = YAML()
_yaml.preserve_quotes = True


# ---------------------------------------------------------------------------
# Catalog loading
# ---------------------------------------------------------------------------

def load_catalog(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return _yaml.load(f)


# ---------------------------------------------------------------------------
# Path evaluator
# ---------------------------------------------------------------------------

def eval_path(root: Any, path: str) -> list[tuple[str, Any]]:
    """Return [(path_string, value)] for all matches of the absolute *path* in *root*."""
    if not path.startswith("$"):
        raise ValueError(f"Path must start with '$': {path!r}")
    return _eval([("$", root)], _tokenize(path[1:]))


def eval_relative(node: Any, path: str, base: str) -> list[tuple[str, Any]]:
    """Evaluate a path that has no leading '$' against *node*, whose own path is *base*."""
    return _eval([(base, node)], _tokenize(path if path.startswith(".") else "." + path))


def _tokenize(path: str) -> list[tuple[str, str]]:
    """Split '.Foo[]..Bar.Baz' into [('key','Foo'), ('iter',''), ('desc','Bar'), ('key','Baz')]."""
    tokens: list[tuple[str, str]] = []
    i = 0
    while i < len(path):
        if path[i] == ".":
            kind = "key"
            i += 1
            if i < len(path) and path[i] == ".":
                kind = "desc"
                i += 1
            j = i
            while j < len(path) and path[j] not in (".", "["):
                j += 1
            if j == i:
                raise ValueError(f"Empty property name in path: {path!r}")
            tokens.append((kind, path[i:j]))
            i = j
        elif path[i:i+2] == "[]":
            tokens.append(("iter", ""))
            i += 2
        elif path[i] == "[":
            # Skip numeric index (not used in catalog paths)
            end = path.find("]", i)
            i = end + 1 if end != -1 else len(path)
        else:
            raise ValueError(f"Unexpected character {path[i]!r} in path: {path!r}")
    return tokens


def _eval(current: list[tuple[str, Any]], tokens: list[tuple[str, str]]) -> list[tuple[str, Any]]:
    for kind, name in tokens:
        nxt: list[tuple[str, Any]] = []
        for path_str, node in current:
            if kind == "iter":
                if isinstance(node, list):
                    for idx, item in enumerate(node):
                        nxt.append((f"{path_str}[{idx}]", item))
            elif kind == "desc":
                nxt.extend(_descendants(node, name, path_str))
            elif isinstance(node, dict) and name in node:
                nxt.append((f"{path_str}.{name}", node[name]))
        current = nxt
    return current


def _descendants(node: Any, key: str, path: str) -> list[tuple[str, Any]]:
    """The '..Key' step: every value of a property named *key* at any depth below *node*.

    Where such a value is a sequence its items are selected, as the catalog's path
    notation states; so `$..Policy` reaches a standalone Policy and every Policy in a
    Bundle alike. Matches nested inside a match are found too (a Policy within a Policy).
    """
    results: list[tuple[str, Any]] = []
    if isinstance(node, dict):
        for k, v in node.items():
            child = f"{path}.{k}"
            if k == key:
                if isinstance(v, list):
                    results.extend((f"{child}[{i}]", item) for i, item in enumerate(v))
                else:
                    results.append((child, v))
            results.extend(_descendants(v, key, child))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            results.extend(_descendants(item, key, f"{path}[{i}]"))
    return results


def _descend(root: Any, key: str, path: str) -> list[tuple[str, Any]]:
    """Find all values named *key* at any depth, without unpacking sequences."""
    results: list[tuple[str, Any]] = []
    if isinstance(root, dict):
        if key in root:
            results.append((f"{path}.{key}", root[key]))
        for k, v in root.items():
            results.extend(_descend(v, key, f"{path}.{k}"))
    elif isinstance(root, list):
        for i, item in enumerate(root):
            results.extend(_descend(item, key, f"{path}[{i}]"))
    return results


def _scoped(root: Any, applies_to: dict, path_key: str) -> list[tuple[str, Any]]:
    """Resolve an AppliesTo path that may be scoped by ObjectLocations.

    An absolute path ('$...') is evaluated against the document. A relative path is
    evaluated once per object that ObjectLocations reaches, so a rule such as
    "Parameter names within a PolicyType MUST be unique" is checked per Policy.
    """
    path = applies_to.get(path_key, "") or ""
    if path.startswith("$"):
        return eval_path(root, path)
    locations = applies_to.get("ObjectLocations") or []
    if not locations:
        raise ValueError(f"Relative {path_key} {path!r} has no ObjectLocations to scope it")
    results: list[tuple[str, Any]] = []
    for loc in locations:
        for obj_path, obj in eval_path(root, loc):
            results.extend(eval_relative(obj, path, obj_path))
    return results


def _resolve_relative(node: Any, rel_path: str) -> list[tuple[str, Any]]:
    """Evaluate a dot-separated relative path against *node*."""
    if not rel_path:
        return [("$", node)]
    return eval_relative(node, rel_path, "$")


# ---------------------------------------------------------------------------
# Constraint checkers
# ---------------------------------------------------------------------------

_DEFAULT_DATATYPE = "urn:oasis:names:tc:acal:1.0:data-type:string"
_PATH_STEP = re.compile(r"\.([^.\[]+)|\[(\d+)\]")
_VERSION = re.compile(r"^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*)){0,3}$")


def _scope_refs_at(document: Any, path: str | None) -> list:
    """The ShortIdSetReference of the nearest scope object enclosing *path*."""
    refs: list = []
    node, pending = document, False
    for key, index in _PATH_STEP.findall((path or "").lstrip("$")):
        if key:
            node = node.get(key) if isinstance(node, dict) else None
            pending = key in SCOPE_KEYS
        else:
            node = node[int(index)] if isinstance(node, list) and int(index) < len(node) else None
        if pending and isinstance(node, dict):
            refs = node.get("ShortIdSetReference") or []
            pending = False
    return refs


def _version_key(value: Any) -> Any:
    """ACAL Core 7.1.2.3.4: versions compare component by component; a missing component is 0."""
    if isinstance(value, str) and _VERSION.match(value):
        parts = [int(p) for p in value.split(".")]
        while len(parts) > 1 and parts[-1] == 0:
            parts.pop()
        return ("version", tuple(parts))
    return value


class _Identifiers:
    """Evaluates identifier values for comparison (ACAL Core 8.18), within one rule.

    A name that cannot be evaluated because a referenced set is unavailable is compared as
    written, and the rule is reported incomplete. A name that is simply undefined is
    compared as written too; short-identifier-resolves reports it.
    """

    def __init__(self, document: Any, context: dict | None) -> None:
        self.document = document
        self.sets: ShortIdSets = (context or {}).get("shortids") or ShortIdSets()
        self.undecidable: set[str] = set()

    def at(self, value: Any, path: str | None) -> Any:
        return self.with_refs(value, _scope_refs_at(self.document, path))

    def with_refs(self, value: Any, refs: Any, *, unresolved: Any = "as-written") -> Any:
        """Evaluate *value*. If it cannot be evaluated, return it as written, or return
        *unresolved* when the caller passes one (a comparison that must not run on it)."""
        if not isinstance(value, str):
            return value
        try:
            return self.sets.scope(refs).evaluate(value)
        except Unresolvable as exc:
            if exc.kind == "missing-set":
                self.undecidable.add(exc.name)
            return value if unresolved == "as-written" else unresolved

    def decided(self, value: Any, path: str | None) -> Any:
        """The evaluated value, or None when it cannot be evaluated: an equality test against
        a fixed or parent identifier is then skipped rather than reported as a mismatch."""
        return self.with_refs(value, _scope_refs_at(self.document, path), unresolved=None)

    def report(self, rule: dict, out: list[ValidationIssue]) -> None:
        if not self.undecidable:
            return
        names = ", ".join(sorted(self.undecidable))
        out.append(ValidationIssue(
            severity=Severity.WARNING,
            message=(
                f"Constraint '{rule['Id']}' compares identifiers that use short identifiers "
                f"({names}) from a referenced set that is not available; it was not fully "
                "evaluated."
            ),
            rule_id=f"acal-skip:{rule['Id']}",
            spec_ref=_provenance(rule),
        ))


def _provenance(rule: dict) -> str | None:
    prov = rule.get("Provenance", {}) or {}
    parts = []
    if "YACALSection" in prov:
        parts.append(f"<SERIALIZATION> §{prov['YACALSection']}")
    if "ACALSection" in prov:
        parts.append(f"ACAL §{prov['ACALSection']}")
    return " / ".join(parts) or None


def _unique_by_property(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    applies_to = rule.get("AppliesTo", {}) or {}
    keys = rule.get("KeyProperties", [])
    ignore_missing = bool(rule.get("IgnoreMissingKey", False))
    rule_id = rule["Id"]
    spec = _provenance(rule)

    ids = _Identifiers(root, context)

    def key_part(item: dict, key: str, item_path: str) -> Any:
        # Compared as ACAL compares them: identifiers after evaluation, an absent DataType
        # as its default, Versions by equivalence. An absent Issuer stays None, so it
        # equals another absent Issuer and no present one.
        value = item.get(key)
        if key in IDENTIFIER_PROPERTIES:
            if value is None and key == "DataType":
                value = _DEFAULT_DATATYPE
            return ids.at(value, item_path)
        if key == "Version":
            return _version_key(value)
        return value

    for coll_str, coll in _scoped(root, applies_to, "CollectionPath"):
        if not isinstance(coll, list):
            continue
        seen: dict[tuple, str] = {}
        for idx, item in enumerate(coll):
            if not isinstance(item, dict):
                continue
            if ignore_missing and not any(k in item for k in keys):
                continue
            item_path = f"{coll_str}[{idx}]"
            key_val = tuple(key_part(item, k, item_path) for k in keys)
            if key_val in seen:
                kv_str = ", ".join(f"{k}={item.get(k)!r}" for k in keys)
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=f"Duplicate value ({kv_str}) at {item_path}; first at {seen[key_val]}",
                    path=item_path,
                    rule_id=f"acal:{rule_id}",
                    spec_ref=spec,
                ))
            else:
                seen[key_val] = item_path
    ids.report(rule, out)


def _unique_by_value(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    """Values in a collection of primitive-typed values are unique by their own scalar value.

    Distinct from uniqueByProperty: the collection items *are* the keys, so there is
    no KeyProperties list to project through.
    """
    applies_to = rule.get("AppliesTo", {}) or {}
    rule_id = rule["Id"]
    spec = _provenance(rule)

    for coll_str, coll in _scoped(root, applies_to, "CollectionPath"):
        if not isinstance(coll, list):
            continue
        seen: dict[Any, str] = {}
        for idx, item in enumerate(coll):
            if isinstance(item, (dict, list)):
                continue
            item_path = f"{coll_str}[{idx}]"
            if item in seen:
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=f"Duplicate value {item!r} at {item_path}; first at {seen[item]}",
                    path=item_path,
                    rule_id=f"acal:{rule_id}",
                    spec_ref=spec,
                ))
            else:
                seen[item] = item_path


def _unique_by_concrete_subtype(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    applies_to = rule.get("AppliesTo", {}) or {}
    rule_id = rule["Id"]
    spec = _provenance(rule)

    for coll_str, coll in _scoped(root, applies_to, "CollectionPath"):
        if not isinstance(coll, list):
            continue
        seen: dict[str, int] = {}
        for idx, item in enumerate(coll):
            if not isinstance(item, dict):
                continue
            item_keys = [k for k in item if not k.startswith("$")]
            if len(item_keys) == 1:
                subtype = item_keys[0]
            else:
                continue
            if subtype in seen:
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=(
                        f"Duplicate concrete subtype '{subtype}' at "
                        f"{coll_str}[{idx}] (also at [{seen[subtype]}])"
                    ),
                    path=f"{coll_str}[{idx}]",
                    rule_id=f"acal:{rule_id}",
                    spec_ref=spec,
                ))
            else:
                seen[subtype] = idx


def _non_empty_when_present(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    applies_to = rule.get("AppliesTo", {}) or {}
    container_path = applies_to.get("ContainerPath", "")
    if_present = rule.get("IfPresentProperty")
    required = rule.get("RequiredNonEmptyCollectionProperty")
    rule_id = rule["Id"]
    spec = _provenance(rule)

    for path_str, container in eval_path(root, container_path):
        if not isinstance(container, dict):
            continue
        if if_present in container:
            val = container.get(required)
            if not val:
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=(
                        f"'{required}' must be present and non-empty when "
                        f"'{if_present}' is present (at {path_str})"
                    ),
                    path=path_str,
                    rule_id=f"acal:{rule_id}",
                    spec_ref=spec,
                ))


def _conditional_presence(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    applies_to = rule.get("AppliesTo", {}) or {}
    container_path = applies_to.get("ContainerPath", "")
    when = rule.get("WhenPropertyEquals", {}) or {}
    when_prop_path = when.get("PropertyPath", "")
    when_value = when.get("Value")
    forbidden = rule.get("ForbiddenProperty")
    allowed_statusdetail_keys = set(rule.get("AllowedStatusDetailKeys") or [])
    required_statusdetail_keys = set(rule.get("RequiredStatusDetailKeys") or [])
    rule_id = rule["Id"]
    spec = _provenance(rule)

    if not forbidden and not allowed_statusdetail_keys:
        return
    ids = _Identifiers(root, context)

    for path_str, container in eval_path(root, container_path):
        if not isinstance(container, dict):
            continue
        cond = _resolve_relative(container, when_prop_path)
        actual = ids.at(cond[0][1], path_str) if cond else None
        if actual == when_value and forbidden in container:
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(
                    f"'{forbidden}' MUST NOT be present when "
                    f"'{when_prop_path}' equals '{when_value}' (at {path_str})"
                ),
                path=path_str,
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))
        if actual != when_value or not allowed_statusdetail_keys:
            continue
        status_detail = container.get("StatusDetail")
        if status_detail is None:
            continue
        if not isinstance(status_detail, dict):
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(
                    "StatusDetail MUST be a mapping when "
                    f"'{when_prop_path}' equals '{when_value}'"
                ),
                path=f"{path_str}.StatusDetail",
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))
            continue
        invalid_keys = sorted(set(status_detail) - allowed_statusdetail_keys)
        if invalid_keys:
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(
                    "StatusDetail contains unsupported keys "
                    f"{invalid_keys!r} when '{when_prop_path}' equals '{when_value}'"
                ),
                path=f"{path_str}.StatusDetail",
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))
        missing_keys = sorted(required_statusdetail_keys - set(status_detail))
        if missing_keys:
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(
                    f"StatusDetail is present but lacks {missing_keys!r}, required when "
                    f"'{when_prop_path}' equals '{when_value}'"
                ),
                path=f"{path_str}.StatusDetail",
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))
    ids.report(rule, out)


def _merge_from_document(doc: Any, shared_vars: dict, policies: dict, refs: dict) -> None:
    """Extract SharedVariableDefinition and Policy entries from *doc* into the index maps.

    *refs* records each definition's ShortIdSetReference, under ("sv", Id) or ("policy",
    PolicyId): a parameter's DataType is evaluated in its own definition's scope.
    """
    if not isinstance(doc, dict):
        return

    def add_svd(svd: Any) -> None:
        if isinstance(svd, dict) and "Id" in svd:
            shared_vars[str(svd["Id"])] = list(svd.get("Parameter") or [])
            refs[("sv", str(svd["Id"]))] = svd.get("ShortIdSetReference") or []

    def add_policy(policy: Any) -> None:
        if isinstance(policy, dict) and "PolicyId" in policy:
            policies[str(policy["PolicyId"])] = list(policy.get("Parameter") or [])
            refs[("policy", str(policy["PolicyId"]))] = policy.get("ShortIdSetReference") or []

    bundle = doc.get("Bundle")
    if isinstance(bundle, dict):
        for svd in bundle.get("SharedVariableDefinition") or []:
            add_svd(svd)
        for policy in bundle.get("Policy") or []:
            add_policy(policy)
    # Standalone document forms: {Policy: {...}} and {SharedVariableDefinition: {...}}
    add_policy(doc.get("Policy"))
    add_svd(doc.get("SharedVariableDefinition"))


def _build_resolution_index(document: Any, extra_docs: list[Any] | None = None) -> dict:
    """Build indexes for within-document and include-file reference resolution.

    Scans the primary document plus any extra documents (from --include) and
    returns {"shared_vars": {Id: [ParameterType]}, "policies": {PolicyId: [ParameterType]}}.
    """
    shared_vars: dict[str, list] = {}
    policies: dict[str, list] = {}
    refs: dict[tuple[str, str], list] = {}
    _merge_from_document(document, shared_vars, policies, refs)
    for doc in (extra_docs or []):
        _merge_from_document(doc, shared_vars, policies, refs)
    return {"shared_vars": shared_vars, "policies": policies, "definition_refs": refs}


def _check_argument_datatype_agreement(
    ref: dict,
    params: list,
    ref_path: str,
    rule_id: str,
    spec: str | None,
    out: list[ValidationIssue],
    ids: "_Identifiers | None" = None,
    param_refs: Any = None,
) -> None:
    """Check that Value-typed arguments agree with the declared parameter DataTypes.

    Handles positional arguments (matched by index) and named arguments
    (NamedArgument.Name matched against Parameter.Name).
    Only fires when both the parameter declares DataType AND the argument
    supplies an explicit Value with DataType — as required by the spec.
    """
    if not params:
        return
    arguments = ref.get("Argument") or []
    if not isinstance(arguments, list):
        return

    param_by_name = {
        p["Name"]: p for p in params if isinstance(p, dict) and "Name" in p
    }

    for idx, arg_item in enumerate(arguments):
        if not isinstance(arg_item, dict):
            continue

        matched_param: dict | None = None
        arg_datatype: str | None = None

        if "NamedArgument" in arg_item:
            named = arg_item["NamedArgument"]
            if isinstance(named, dict):
                param_name = named.get("Name")
                matched_param = param_by_name.get(param_name) if param_name else None
                expr = named.get("Expression")
                if isinstance(expr, dict):
                    val = expr.get("Value")
                    if isinstance(val, dict):
                        arg_datatype = val.get("DataType")
        else:
            if idx < len(params) and isinstance(params[idx], dict):
                matched_param = params[idx]
            val = arg_item.get("Value")
            if isinstance(val, dict):
                arg_datatype = val.get("DataType")

        if matched_param is None or arg_datatype is None:
            continue

        param_datatype = matched_param.get("DataType")
        if param_datatype is None:
            continue

        arg_eval, param_eval = arg_datatype, param_datatype
        if ids is not None:
            arg_eval = ids.decided(arg_datatype, f"{ref_path}.Argument[{idx}]")
            param_eval = ids.with_refs(param_datatype, param_refs or [], unresolved=None)
            if arg_eval is None or param_eval is None:
                continue
        if str(arg_eval) != str(param_eval):
            param_name = matched_param.get("Name", str(idx))
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(
                    f"DataType mismatch at {ref_path}: argument {idx} "
                    f"specifies DataType={arg_datatype!r} but parameter "
                    f"{param_name!r} requires {param_datatype!r}"
                ),
                path=f"{ref_path}.Argument[{idx}]",
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))


def _property_agreement(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    rule_id = rule["Id"]
    spec = _provenance(rule)
    resolution = rule.get("Resolution", {}) or {}
    ids = _Identifiers(root, context)
    definition_refs = (context or {}).get("definition_refs", {})

    if resolution.get("RequiresReferencedSharedVariableLookup"):
        applies_to = rule.get("AppliesTo", {}) or {}
        shared_var_index = (context or {}).get("shared_vars", {})
        for loc in applies_to.get("ContainerLocations", []) or []:
            for ref_path, ref in eval_path(root, loc):
                if not isinstance(ref, dict):
                    continue
                ref_id = str(ref.get("Id", "")) if ref.get("Id") is not None else None
                if ref_id is None:
                    continue
                if ref_id not in shared_var_index:
                    out.append(ValidationIssue(
                        severity=Severity.WARNING,
                        message=(
                            f"Constraint '{rule_id}': SharedVariableReference {ref_id!r} at "
                            f"{ref_path} resolves to an external definition; "
                            "cross-document DataType agreement not checked. "
                            "Use --include to provide the definition file."
                        ),
                        rule_id=f"acal-skip:{rule_id}",
                        spec_ref=spec,
                    ))
                else:
                    _check_argument_datatype_agreement(
                        ref, shared_var_index[ref_id], ref_path, rule_id, spec, out,
                        ids, definition_refs.get(("sv", ref_id)),
                    )
        ids.report(rule, out)
        return

    if resolution.get("RequiresReferencedPolicyLookup"):
        applies_to = rule.get("AppliesTo", {}) or {}
        policy_index = (context or {}).get("policies", {})
        for loc in applies_to.get("ContainerLocations", []) or []:
            for ref_path, ref in eval_path(root, loc):
                if not isinstance(ref, dict):
                    continue
                ref_id = str(ref.get("Id", "")) if ref.get("Id") is not None else None
                if ref_id is None:
                    continue
                if ref_id not in policy_index:
                    out.append(ValidationIssue(
                        severity=Severity.WARNING,
                        message=(
                            f"Constraint '{rule_id}': PolicyReference {ref_id!r} at "
                            f"{ref_path} resolves to an external definition; "
                            "cross-document DataType agreement not checked. "
                            "Use --include to provide the definition file."
                        ),
                        rule_id=f"acal-skip:{rule_id}",
                        spec_ref=spec,
                    ))
                else:
                    _check_argument_datatype_agreement(
                        ref, policy_index[ref_id], ref_path, rule_id, spec, out,
                        ids, definition_refs.get(("policy", ref_id)),
                    )
        ids.report(rule, out)
        return

    applies_to = rule.get("AppliesTo", {}) or {}
    container_locations = applies_to.get("ContainerLocations", []) or []
    parent_prop = applies_to.get("ParentProperty")
    child_prop = applies_to.get("ChildProperty")
    child_coll = applies_to.get("ChildCollectionPath")
    child_expr = applies_to.get("ChildExpressionPath")

    if not (parent_prop and child_prop and (child_coll or child_expr)):
        out.append(ValidationIssue(
            severity=Severity.WARNING,
            message=(
                f"Constraint '{rule_id}' uses an unsupported propertyAgreement shape "
                "and was not evaluated."
            ),
            rule_id=f"acal-skip:{rule_id}",
            spec_ref=spec,
        ))
        return

    for loc in container_locations:
        for path_str, container in eval_path(root, loc):
            if not isinstance(container, dict):
                continue
            parent_val = container.get(parent_prop)
            if parent_val is None:
                continue
            parent_eval = ids.decided(parent_val, path_str)
            if parent_eval is None:
                continue

            if child_coll:
                children = container.get(child_coll, [])
                if not isinstance(children, list):
                    children = [children]
                for i, child in enumerate(children):
                    if not isinstance(child, dict):
                        continue
                    child_val = child.get(child_prop)
                    if child_val is not None and ids.decided(child_val, path_str) not in (None, parent_eval):
                        out.append(ValidationIssue(
                            severity=Severity.ERROR,
                            message=(
                                f"DataType mismatch at {path_str}: "
                                f"parent {parent_prop}={parent_val!r}, "
                                f"but {child_coll}[{i}].{child_prop}={child_val!r}"
                            ),
                            path=f"{path_str}.{child_coll}[{i}]",
                            rule_id=f"acal:{rule_id}",
                            spec_ref=spec,
                        ))
            elif child_expr:
                for child_path, child in eval_relative(container, child_expr, path_str):
                    if not isinstance(child, dict):
                        continue
                    child_val = child.get(child_prop)
                    if child_val is not None and ids.decided(child_val, child_path) not in (None, parent_eval):
                        out.append(ValidationIssue(
                            severity=Severity.ERROR,
                            message=(
                                f"DataType mismatch at {path_str}: "
                                f"parent {parent_prop}={parent_val!r}, "
                                f"but {child_expr}.{child_prop}={child_val!r}"
                            ),
                            path=f"{path_str}.{child_expr}",
                            rule_id=f"acal:{rule_id}",
                            spec_ref=spec,
                        ))
    ids.report(rule, out)


def _reference_must_resolve(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    rule_id = rule["Id"]
    spec = _provenance(rule)
    applies_to = rule.get("AppliesTo", {}) or {}
    ref_path = applies_to.get("ReferencePath", "")
    target_coll_path = applies_to.get("TargetCollectionPath", "")
    target_key = applies_to.get("TargetKeyProperty")

    if not (ref_path and target_coll_path and target_key):
        return

    valid: set[Any] = set()
    for _, targets in eval_path(root, target_coll_path):
        if isinstance(targets, list):
            for t in targets:
                if isinstance(t, dict) and target_key in t:
                    valid.add(t[target_key])
        elif isinstance(targets, dict) and target_key in targets:
            valid.add(targets[target_key])

    for ref_str, ref_val in eval_path(root, ref_path):
        if ref_val not in valid:
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=f"Reference {ref_val!r} at {ref_str} does not resolve to any {target_key}",
                path=ref_str,
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))


def _unique_by_derived_set(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    rule_id = rule["Id"]
    spec = _provenance(rule)
    applies_to = rule.get("AppliesTo", {}) or {}
    derived_path = applies_to.get("DerivedSetPath", "")

    for coll_str, coll in _scoped(root, applies_to, "CollectionPath"):
        if not isinstance(coll, list):
            continue
        seen_sets: list[tuple[frozenset, str]] = []
        for idx, item in enumerate(coll):
            if not isinstance(item, dict):
                continue
            vals: list[Any] = []
            for _, v in _resolve_relative(item, derived_path):
                if isinstance(v, list):
                    vals.extend(v)
                elif v is not None:
                    vals.append(v)
            derived = frozenset(vals)
            item_path = f"{coll_str}[{idx}]"
            for prev, prev_path in seen_sets:
                if derived == prev:
                    out.append(ValidationIssue(
                        severity=Severity.ERROR,
                        message=f"Duplicate derived set at {item_path} (same as {prev_path})",
                        path=item_path,
                        rule_id=f"acal:{rule_id}",
                        spec_ref=spec,
                    ))
                    break
            seen_sets.append((derived, item_path))


_QUANTIFIED_WRAPPER_KEYS = ("ForAny", "ForAll", "Select", "Map")


def _no_nested_expression_kind(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    rule_id = rule["Id"]
    spec = _provenance(rule)
    applies_to = rule.get("AppliesTo", {}) or {}
    prohibited = rule.get("ProhibitedWrapperKey")
    excepted = rule.get("ExceptReferenceTargets")

    if not prohibited:
        return

    if excepted and prohibited != "VariableReference":
        # ExceptReferenceTargets is prose. Its one meaning this evaluator knows is the
        # exception for VariableReference; any other must not be guessed at.
        out.append(ValidationIssue(
            severity=Severity.WARNING,
            message=(
                f"Constraint '{rule_id}' excepts reference targets for {prohibited!r}, "
                "which this validator does not know how to interpret; it was not evaluated."
            ),
            rule_id=f"acal-skip:{rule_id}",
            spec_ref=spec,
        ))
        return

    def flag(path: str) -> None:
        out.append(ValidationIssue(
            severity=Severity.ERROR,
            message=f"Prohibited expression type '{prohibited}' found at {path}",
            path=path,
            rule_id=f"acal:{rule_id}",
            spec_ref=spec,
        ))

    def walk(node: Any, path: str, allowed: frozenset) -> None:
        # A VariableReference may name a Parameter of the object the rule applies to, or
        # the variable of a quantified expression that encloses the reference.
        if isinstance(node, dict):
            for key, value in node.items():
                child = f"{path}.{key}"
                if key == prohibited:
                    target = value.get("VariableId") if isinstance(value, dict) else None
                    if not (excepted and target is not None and str(target) in allowed):
                        flag(child)
                bound = allowed
                if excepted and key in _QUANTIFIED_WRAPPER_KEYS and isinstance(value, dict):
                    if value.get("VariableId") is not None:
                        bound = allowed | {str(value["VariableId"])}
                walk(value, child, bound)
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]", allowed)

    expr_path = applies_to.get("ExpressionPath", "") or ""
    if expr_path.startswith("$"):
        for path_str, expr in eval_path(root, expr_path):
            walk(expr, path_str, frozenset())
        return
    for loc in applies_to.get("ObjectLocations") or []:
        for obj_path, obj in eval_path(root, loc):
            if not isinstance(obj, dict):
                continue
            params = frozenset(
                str(p["Name"]) for p in obj.get("Parameter") or []
                if isinstance(p, dict) and p.get("Name") is not None
            )
            for path_str, expr in eval_relative(obj, expr_path, obj_path):
                walk(expr, path_str, params)


def _property_fixed_value(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    """A property that is present must identify the stated constant (ACAL Core 8.18)."""
    rule_id = rule["Id"]
    spec = _provenance(rule)
    applies_to = rule.get("AppliesTo", {}) or {}
    child_expr = applies_to.get("ChildExpressionPath", "")
    child_prop = applies_to.get("ChildProperty")
    expected = applies_to.get("ExpectedValue")
    if not (child_expr and child_prop and expected):
        raise ValueError("propertyFixedValue needs ChildExpressionPath, ChildProperty and ExpectedValue")
    ids = _Identifiers(root, context)

    for loc in applies_to.get("ContainerLocations") or []:
        for path_str, container in eval_path(root, loc):
            if not isinstance(container, dict):
                continue
            for child_path, child in eval_relative(container, child_expr, path_str):
                if not isinstance(child, dict):
                    continue
                actual = child.get(child_prop)
                if actual is None:
                    continue
                evaluated = ids.decided(actual, child_path)
                if evaluated is None or evaluated == expected:
                    continue
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=(
                        f"{child_prop} at {child_path} is {actual!r}; it must identify "
                        f"{expected!r}"
                    ),
                    path=f"{child_path}.{child_prop}",
                    rule_id=f"acal:{rule_id}",
                    spec_ref=spec,
                ))
    ids.report(rule, out)


def _graph_acyclic(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    rule_id = rule["Id"]
    spec = _provenance(rule)
    applies = rule.get("AppliesTo", {}) or {}
    id_prop = applies.get("NodeIdentityProperty")
    ref_prop = applies.get("ReferencePath")
    ref_expr_path = applies.get("ReferenceExpressionPath")
    ref_wrapper_key = applies.get("ReferenceWrapperKey")
    ref_id_prop = applies.get("ReferenceIdProperty")
    locations = applies.get("ObjectLocations", []) or []

    if not (id_prop and locations and (ref_prop or (ref_expr_path and ref_wrapper_key and ref_id_prop))):
        return

    nodes: dict[Any, Any] = {}
    node_paths: dict[Any, str] = {}
    for loc in locations:
        for node_path, node in eval_path(root, loc):
            if isinstance(node, dict) and id_prop in node:
                nodes[node[id_prop]] = node
                node_paths[node[id_prop]] = node_path

    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[Any, int] = {nid: WHITE for nid in nodes}

    def refs_for(node: dict) -> list[Any]:
        if ref_prop:
            refs = node.get(ref_prop, [])
            if isinstance(refs, str):
                return [refs]
            return refs if isinstance(refs, list) else []

        refs: list[Any] = []
        for _, expr in _resolve_relative(node, ref_expr_path or ""):
            for _, ref in _descend(expr, ref_wrapper_key or "", "$"):
                if isinstance(ref, dict) and ref_id_prop in ref:
                    refs.append(ref[ref_id_prop])
        return refs

    def dfs(nid: Any) -> bool:
        color[nid] = GRAY
        node = nodes[nid]
        refs = refs_for(node)
        if isinstance(refs, list):
            for ref in refs:
                if ref not in color:
                    continue
                if color[ref] == GRAY:
                    return True
                if color[ref] == WHITE and dfs(ref):
                    return True
        color[nid] = BLACK
        return False

    for nid in list(nodes):
        if color[nid] == WHITE:
            if dfs(nid):
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=f"Cycle detected in {rule_id} graph involving '{nid}'",
                    path=node_paths[nid],
                    rule_id=f"acal:{rule_id}",
                    spec_ref=spec,
                ))


def _graph_no_repeat(
    root: Any, rule: dict, out: list[ValidationIssue], context: dict | None = None
) -> None:
    rule_id = rule["Id"]
    spec = _provenance(rule)
    applies = rule.get("AppliesTo", {}) or {}
    id_prop = applies.get("NodeIdentityProperty")
    ref_prop = applies.get("ReferencePath")
    locations = applies.get("ObjectLocations", []) or []

    if not (id_prop and ref_prop and locations):
        return

    nodes: dict[Any, Any] = {}
    node_paths: dict[Any, str] = {}
    for loc in locations:
        for node_path, node in eval_path(root, loc):
            if isinstance(node, dict) and id_prop in node:
                nodes[node[id_prop]] = node
                node_paths[node[id_prop]] = node_path

    def walk(nid: Any, visited: set) -> bool:
        node = nodes.get(nid)
        if not node:
            return False
        refs = node.get(ref_prop, [])
        if isinstance(refs, str):
            refs = [refs]
        if not isinstance(refs, list):
            return False
        for ref in refs:
            if ref in visited:
                return True
            visited.add(ref)
            if walk(ref, visited):
                return True
        return False

    for nid in nodes:
        refs = nodes[nid].get(ref_prop, [])
        if isinstance(refs, str):
            refs = [refs]
        if isinstance(refs, list) and len(refs) != len(set(refs)):
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=f"Node '{nid}' directly references another node more than once ({rule_id})",
                path=node_paths[nid],
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))
        if walk(nid, set()):
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=f"Node '{nid}' indirectly revisits a node in the {rule_id} graph",
                path=node_paths[nid],
                rule_id=f"acal:{rule_id}",
                spec_ref=spec,
            ))


_CHECKERS = {
    "uniqueByProperty": _unique_by_property,
    "uniqueByValue": _unique_by_value,
    "uniqueByConcreteSubtype": _unique_by_concrete_subtype,
    "nonEmptyWhenPresent": _non_empty_when_present,
    "conditionalPresence": _conditional_presence,
    "propertyAgreement": _property_agreement,
    "referenceMustResolve": _reference_must_resolve,
    "uniqueByDerivedSet": _unique_by_derived_set,
    "noNestedExpressionKind": _no_nested_expression_kind,
    "propertyFixedValue": _property_fixed_value,
    "graphMustBeAcyclic": _graph_acyclic,
    "graphMustNotRepeatNode": _graph_no_repeat,
}


# ---------------------------------------------------------------------------
# Supplementary checks (fill catalog gaps / fix catalog path bugs)
# ---------------------------------------------------------------------------

def _find_all(document: Any, key: str) -> list[tuple[str, Any]]:
    """Recursively collect all values at *key* anywhere in the document tree."""
    results: list[tuple[str, Any]] = []

    def _walk(obj: Any, path: str) -> None:
        if isinstance(obj, dict):
            if key in obj:
                results.append((f"{path}.{key}" if path else key, obj[key]))
            for k, v in obj.items():
                _walk(v, f"{path}.{k}" if path else k)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                _walk(item, f"{path}[{i}]")

    _walk(document, "")
    return results


def _check_rule_id_unique_within_policy(document: Any, out: list[ValidationIssue], context: dict | None = None) -> None:
    # Catalog gap: no constraint covers Rule.Id uniqueness within Policy.CombinerInput.
    # Rule IDs must be unique within each policy (they are used as identifiers in evaluation).
    spec = "<SERIALIZATION> §5.3.2 / ACAL §7.6"
    for policy_path, policy, _ in _walk_policies(document):
        combiner_input = policy.get("CombinerInput", [])
        if not isinstance(combiner_input, list):
            continue
        seen: dict[Any, str] = {}
        for idx, entry in enumerate(combiner_input):
            if not isinstance(entry, dict):
                continue
            rule = entry.get("Rule")
            if not isinstance(rule, dict):
                continue
            rule_id_val = rule.get("Id")
            if rule_id_val is None:
                continue
            item_path = f"{policy_path}.CombinerInput[{idx}].Rule"
            if rule_id_val in seen:
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=(
                        f"Duplicate Rule Id {rule_id_val!r} at {item_path}; "
                        f"first at {seen[rule_id_val]}"
                    ),
                    path=item_path,
                    rule_id="acal:rule-id-unique-within-policy",
                    spec_ref=spec,
                ))
            else:
                seen[rule_id_val] = item_path


def _walk_policies(document: Any) -> list[tuple[str, dict, list[str]]]:
    """Return (path, policy, ancestor_variable_ids) for every Policy object."""
    results: list[tuple[str, dict, list[str]]] = []

    def walk(policy: dict, path: str, ancestor_ids: list[str]) -> None:
        results.append((path, policy, ancestor_ids))
        local_ids = [
            str(vd.get("VariableId"))
            for vd in policy.get("VariableDefinition", [])
            if isinstance(vd, dict) and vd.get("VariableId") is not None
        ]
        next_ancestor_ids = ancestor_ids + local_ids
        for idx, entry in enumerate(policy.get("CombinerInput", []) or []):
            if not isinstance(entry, dict):
                continue
            nested = entry.get("Policy")
            if isinstance(nested, dict):
                walk(nested, f"{path}.CombinerInput[{idx}].Policy", next_ancestor_ids)

    # Top-level policies only: a standalone Policy, or each Policy in a Bundle. walk()
    # reaches the nested ones itself, carrying the variables in scope from their ancestors.
    if isinstance(document, dict):
        if isinstance(document.get("Policy"), dict):
            walk(document["Policy"], "Policy", [])
        bundle = document.get("Bundle")
        if isinstance(bundle, dict):
            for i, policy in enumerate(bundle.get("Policy") or []):
                if isinstance(policy, dict):
                    walk(policy, f"Bundle.Policy[{i}]", [])
    return results


def _check_policy_variable_scope(document: Any, out: list[ValidationIssue], context: dict | None = None) -> None:
    spec = "<SERIALIZATION> §5.12.2 / ACAL §7.13"
    for policy_path, policy, ancestor_ids in _walk_policies(document):
        seen_local: dict[str, str] = {}
        for idx, var_def in enumerate(policy.get("VariableDefinition", []) or []):
            if not isinstance(var_def, dict):
                continue
            var_id = var_def.get("VariableId")
            if var_id is None:
                continue
            item_path = f"{policy_path}.VariableDefinition[{idx}]"
            var_id_str = str(var_id)
            if var_id_str in seen_local:
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=(
                        f"Duplicate VariableDefinition VariableId {var_id_str!r} at {item_path}; "
                        f"first at {seen_local[var_id_str]}"
                    ),
                    path=item_path,
                    rule_id="acal:policy-variable-id-scoped-unique",
                    spec_ref=spec,
                ))
            elif var_id_str in ancestor_ids:
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=(
                        f"VariableDefinition VariableId {var_id_str!r} at {item_path} overrides "
                        "a VariableDefinition already in scope from an enclosing policy"
                    ),
                    path=item_path,
                    rule_id="acal:policy-variable-id-scoped-unique",
                    spec_ref=spec,
                ))
            else:
                seen_local[var_id_str] = item_path


def _check_rule_variable_scope(document: Any, out: list[ValidationIssue], context: dict | None = None) -> None:
    spec = "<SERIALIZATION> §5.12.2 / ACAL §7.13"
    for policy_path, policy, ancestor_ids in _walk_policies(document):
        policy_local_ids = {
            str(vd.get("VariableId"))
            for vd in policy.get("VariableDefinition", []) or []
            if isinstance(vd, dict) and vd.get("VariableId") is not None
        }
        in_scope = set(ancestor_ids) | policy_local_ids
        for entry_idx, entry in enumerate(policy.get("CombinerInput", []) or []):
            if not isinstance(entry, dict):
                continue
            rule = entry.get("Rule")
            if not isinstance(rule, dict):
                continue
            seen_local: dict[str, str] = {}
            for var_idx, var_def in enumerate(rule.get("VariableDefinition", []) or []):
                if not isinstance(var_def, dict):
                    continue
                var_id = var_def.get("VariableId")
                if var_id is None:
                    continue
                item_path = (
                    f"{policy_path}.CombinerInput[{entry_idx}].Rule.VariableDefinition[{var_idx}]"
                )
                var_id_str = str(var_id)
                if var_id_str in seen_local:
                    out.append(ValidationIssue(
                        severity=Severity.ERROR,
                        message=(
                            f"Duplicate Rule VariableDefinition VariableId {var_id_str!r} at "
                            f"{item_path}; first at {seen_local[var_id_str]}"
                        ),
                        path=item_path,
                        rule_id="acal:rule-variable-id-scoped-unique",
                        spec_ref=spec,
                    ))
                elif var_id_str in in_scope:
                    out.append(ValidationIssue(
                        severity=Severity.ERROR,
                        message=(
                            f"Rule VariableDefinition VariableId {var_id_str!r} at {item_path} "
                            "overrides a VariableDefinition already in scope from an enclosing policy"
                        ),
                        path=item_path,
                        rule_id="acal:rule-variable-id-scoped-unique",
                        spec_ref=spec,
                    ))
                else:
                    seen_local[var_id_str] = item_path


_ACAL_FN_PREFIX = "urn:oasis:names:tc:acal:1.0:function:"

# Function families that take single values in *every* argument position. Deliberately an
# allow-list: a document may name functions by short identifier, and this validator does
# not resolve ShortIdSets, so a name that is not recognised must be left alone rather than
# assumed. Each family below is one the spec states takes single-valued arguments — the
# comparisons, arithmetic ("SHALL take two arguments of the specified data type"), and the
# logical connectives ("zero or more arguments of data type boolean").
#
# Suffix matching is safe against the bag-consuming families: "-set-equals" does not end
# with "-equal", and "-one-and-only", "-bag-size", "-is-in", "-subset",
# "-at-least-one-member-of", "-union" and "-intersection" match nothing here.
_SINGLE_VALUE_FUNCTION_SUFFIXES = (
    "-equal", "-greater-than", "-less-than",
    "-greater-than-or-equal", "-less-than-or-equal",
    "-add", "-subtract", "-multiply", "-divide", "-mod", "-abs",
)
_SINGLE_VALUE_FUNCTION_NAMES = frozenset({"and", "or", "not", "n-of"})

# Functions that *return* a bag, so an Apply of one is itself a bag-valued expression.
# "<type>-bag-size" returns an integer and is deliberately not matched by "-bag".
_BAG_RETURNING_SUFFIXES = ("-bag", "-union", "-intersection")
_BAG_RETURNING_NAMES = frozenset({"map"})


def _function_local_name(fn_id: Any) -> str | None:
    """Local name of a function, from either a full ACAL URN or a short identifier.

    ``urn:oasis:names:tc:acal:1.0:function:string-equal`` and ``{string-equal}`` both give
    ``string-equal``. Anything else — a custom URN, or a short identifier this validator
    cannot interpret — gives None, and callers leave it alone.
    """
    if not isinstance(fn_id, str):
        return None
    if fn_id.startswith(_ACAL_FN_PREFIX):
        return fn_id[len(_ACAL_FN_PREFIX):]
    if fn_id.startswith("{") and fn_id.endswith("}") and "{" not in fn_id[1:-1]:
        return fn_id[1:-1]
    return None


def _takes_only_single_values(name: str) -> bool:
    return name in _SINGLE_VALUE_FUNCTION_NAMES or name.endswith(_SINGLE_VALUE_FUNCTION_SUFFIXES)


def _is_bag_valued_expression(node: Any) -> bool:
    """Whether an expression yields a bag rather than a single value."""
    if not isinstance(node, dict):
        return False
    # A designator, or a selector under any profile's wrapper key (XPathAttributeSelector,
    # JSONPathEntityAttributeSelector, ...), yields a bag.
    if any(key == "AttributeDesignator" or key.endswith("AttributeSelector") for key in node):
        return True
    if "Apply" in node and isinstance(node["Apply"], dict):
        name = _function_local_name(node["Apply"].get("FunctionId"))
        if name is None:
            return False
        return name in _BAG_RETURNING_NAMES or name.endswith(_BAG_RETURNING_SUFFIXES)
    return False


def _check_no_bag_in_single_value_function(document: Any, out: list[ValidationIssue], context: dict | None = None) -> None:
    """Catalog gap: nothing checks that a function's arguments have the right cardinality.

    An attribute designator yields a *bag*; the comparison, arithmetic and logical
    functions take *single* values. The two must be bridged explicitly — by reducing with
    `<type>-one-and-only`, or by lifting with `<type>-is-in` or a higher-order function
    such as `any-of-any`. Passing a bag straight into `string-equal` is a type error no PDP
    can evaluate, yet it is structurally well-formed: the schema admits it and every
    catalog rule passes it, so nothing else in the toolchain notices.

    Scope is an allow-list of function families known to take single values, so an
    unrecognised or custom function is never second-guessed. Two gaps remain, both
    deliberate rather than overlooked: a `VariableReference` is not resolved to its
    definition, and a short identifier is read as the ACAL core name without consulting the
    document's ShortIdSets.
    """
    spec = "ACAL §A.3 (function signatures)"
    for apply_path, apply_ in _find_all(document, "Apply"):
        if not isinstance(apply_, dict):
            continue
        name = _function_local_name(apply_.get("FunctionId"))
        if name is None or not _takes_only_single_values(name):
            continue
        arguments = apply_.get("Argument")
        if not isinstance(arguments, list):
            continue
        for index, argument in enumerate(arguments):
            if not _is_bag_valued_expression(argument):
                continue
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(
                    f"Argument {index} of '{name}' is a bag-valued expression, but "
                    f"'{name}' takes single values. Reduce the bag with "
                    f"<type>-one-and-only, or lift the comparison with <type>-is-in or a "
                    f"higher-order function such as any-of-any."
                ),
                path=f"{apply_path}.Argument[{index}]",
                rule_id="acal:no-bag-in-single-value-function",
                spec_ref=spec,
            ))


def _check_short_identifiers_resolve(
    document: Any, out: list[ValidationIssue], context: dict | None = None
) -> None:
    """Every short identifier name must belong to a set its containing object references.

    ACAL Core 7.1.2.3.8: a short identifier name "MUST be the name of a member of a short
    identifier set referenced by the containing policy, shared variable definition,
    request or response". An unknown name is an error. A name that might be defined in a
    referenced set this run does not have makes the result incomplete, once per set.
    """
    spec = "ACAL §7.1.2.3.8 / §8.3"
    sets: ShortIdSets = (context or {}).get("shortids") or ShortIdSets()
    predefined: dict[str, str] = (context or {}).get("predefined_set_files") or {}
    reported_missing: set[str] = set()
    for path, value, refs in identifier_values(document):
        try:
            sets.scope(refs).evaluate(value)
        except Unresolvable as exc:
            if exc.kind == "unknown-name":
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=f"{exc} (at {path})",
                    path=path,
                    rule_id="acal:short-identifier-resolves",
                    spec_ref=spec,
                ))
                continue
            for set_id in sorted(sets.scope(refs).missing_sets - reported_missing):
                reported_missing.add(set_id)
                if set_id in predefined:
                    hint = (
                        f"the predefined set file {predefined[set_id]} could not be loaded "
                        "from the schema source"
                    )
                else:
                    hint = "use --include to provide the document that defines it"
                out.append(ValidationIssue(
                    severity=Severity.WARNING,
                    message=(
                        f"Short identifier set {set_id!r} is referenced but not available, so "
                        f"short identifiers that may come from it were not checked: {hint}."
                    ),
                    path=path,
                    rule_id="acal-skip:short-identifier-resolves",
                    spec_ref=spec,
                ))


# ACAL XPath Profile, Section 6: the only XPath versions, each with a single identifier.
# The former XACML 3.0 XPath 2.0 identifier is deliberately not an alias.
_XPATH_VERSIONS = frozenset({
    "https://www.w3.org/TR/xpath20/",
    "https://www.w3.org/TR/xpath-30/",
    "https://www.w3.org/TR/xpath-31/",
})


def _check_xpath_version_supported(
    document: Any, out: list[ValidationIssue], context: dict | None = None
) -> None:
    """Every XPathVersion must evaluate to one of the supported XPath version identifiers.

    Catalog gap: the profile states this as a MUST and no catalog rule checks it. A value
    that cannot be evaluated is left to short-identifier-resolves.
    """
    spec = "ACAL XPath Profile §6"
    sets: ShortIdSets = (context or {}).get("shortids") or ShortIdSets()
    for path, value, refs in identifier_values(document):
        if not path.endswith(".XPathVersion"):
            continue
        try:
            evaluated = sets.scope(refs).evaluate(value)
        except Unresolvable:
            continue
        if evaluated not in _XPATH_VERSIONS:
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(
                    f"XPathVersion {value!r} at {path} is not a supported XPath version; it "
                    f"must identify one of {', '.join(sorted(_XPATH_VERSIONS))}"
                ),
                path=path,
                rule_id="acal:xpath-version-supported",
                spec_ref=spec,
            ))


# --- Bare values must denote the DataType they sit under -----------------------------------

_DT = "urn:oasis:names:tc:acal:1.0:data-type:"
_DT_STRING, _DT_BOOLEAN, _DT_INTEGER, _DT_DOUBLE = (
    _DT + "string", _DT + "boolean", _DT + "integer", _DT + "double",
)
_STANDARD_DATATYPES = frozenset(_DT + t for t in (
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
    "rfc822Name", "ipAddress", "dnsName", "xpathExpression",
))
_VALUE_REPRESENTATION_RULE = "value-representation-matches-datatype"


def _bare_value_contradiction(value: Any, data_type: str) -> str | None:
    """Why a bare *value* cannot denote a value of *data_type*, or None if it can.

    Only clear contradictions are reported. A bare boolean is always a Boolean; a bare number
    is an Integer or a Double (or a value of an extension numeric type); a bare string can be
    the lexical form of any type except the three that have their own native form.
    """
    if isinstance(value, bool):
        return None if data_type == _DT_BOOLEAN else "a boolean"
    if isinstance(value, (int, float)):
        if data_type in (_DT_INTEGER, _DT_DOUBLE) or data_type not in _STANDARD_DATATYPES:
            return None
        return "a number"
    if isinstance(value, str):
        if data_type in (_DT_BOOLEAN, _DT_INTEGER, _DT_DOUBLE):
            return "a string"
        return None
    return None


def _check_value_representation(
    document: Any, out: list[ValidationIssue], context: dict | None = None
) -> None:
    """A bare value must be able to denote a value of the DataType its parent declares.

    Catalog gap: the catalog's propertyAgreement rules compare a parent's DataType only with a
    child's explicit DataType, so a bare value is never compared at all. A string "42" under
    DataType integer, or true under DataType string, passed. The serialization's
    value-mapping rules forbid both: Boolean, Integer and Double values have their own native
    form, and a bare string never denotes one of them.

    The locations are the catalog's own: every propertyAgreement rule with a parent DataType
    and a child value path. The two rules that compare a reference's arguments with the
    referenced definition's parameters need a cross-document lookup and are left to their
    catalog rules. Only a parent DataType that is present and can be evaluated is checked; an
    absent one is left alone.
    """
    catalog = (context or {}).get("catalog") or {}
    ids = _Identifiers(document, context)
    for rule in catalog.get("Rule", []) or []:
        if rule.get("Kind") != "propertyAgreement" or rule.get("Resolution"):
            continue
        applies_to = rule.get("AppliesTo", {}) or {}
        parent_prop = applies_to.get("ParentProperty")
        child_coll = applies_to.get("ChildCollectionPath")
        child_expr = applies_to.get("ChildExpressionPath")
        if not parent_prop or not (child_coll or child_expr):
            continue
        for loc in applies_to.get("ContainerLocations", []) or []:
            for path_str, container in eval_path(document, loc):
                if not isinstance(container, dict) or container.get(parent_prop) is None:
                    continue
                data_type = ids.decided(container[parent_prop], path_str)
                if not isinstance(data_type, str):
                    continue
                if child_coll:
                    children = container.get(child_coll, [])
                    items = [
                        (f"{path_str}.{child_coll}[{i}]", child)
                        for i, child in enumerate(children if isinstance(children, list) else [children])
                    ]
                else:
                    parts = child_expr.split(".")
                    node: Any = container
                    for part in parts:
                        node = node.get(part) if isinstance(node, dict) else None
                    items = [(f"{path_str}.{child_expr}", node)] if node is not None else []
                for child_path, child in items:
                    if isinstance(child, dict):
                        continue  # the typed form; its explicit DataType is the catalog's to check
                    found = _bare_value_contradiction(child, data_type)
                    if found:
                        out.append(ValidationIssue(
                            severity=Severity.ERROR,
                            message=(
                                f"{child_path} is {found} ({child!r}), which cannot denote a "
                                f"value of DataType {container[parent_prop]!r}"
                            ),
                            path=child_path,
                            rule_id=f"acal:{_VALUE_REPRESENTATION_RULE}",
                            hint=(
                                "Write the value in the form its DataType takes: a native "
                                "boolean or number for Boolean, Integer and Double, or the "
                                "typed {DataType, Value} form."
                            ),
                        ))
    ids.report({"Id": _VALUE_REPRESENTATION_RULE}, out)


# --- URI-typed properties must be valid identifier URIs ------------------------------------

# Properties the ACAL model types as URI (not IdentifierType: no short identifiers here), by the
# key of the object that holds them. A test derives the list from the JSON schema.
URI_PROPERTIES: dict[str, tuple[str, ...]] = {
    "Policy": ("PolicyId", "ShortIdSetReference"),
    "Request": ("ShortIdSetReference",),
    "Response": ("ShortIdSetReference",),
    "SharedVariableDefinition": ("Id", "ShortIdSetReference"),
    "ShortIdSet": ("Id", "ShortIdSetReference"),
    "PolicyReference": ("Id",),
    "SharedVariableReference": ("Id",),
    "ApplicablePolicyReference": ("Id",),
}


def _check_uri_values_are_valid(
    document: Any, out: list[ValidationIssue], context: dict | None = None
) -> None:
    """Every URI-typed value must be a valid absolute identifier URI.

    Catalog gap: nothing checks it. The JSON schema marks these properties "format": "uri",
    which JSON Schema validators skip unless format checking is turned on, and accept even
    when it is on for URNs whose namespace identifier is malformed. The XACML 4.0 schema types
    them xs:anyURI, which admits relative references. So a PolicyId such as
    `axiomatics.demo.root` passed every validator. The rule is the readers' own
    (acal_rules.uris): an absolute URI, and for `urn:`, RFC 8141 syntax.
    """
    from .uris import is_valid_identifier_uri

    def visit(node: Any, key: str | None, path: str) -> None:
        if isinstance(node, list):
            for i, item in enumerate(node):
                visit(item, key, f"{path}[{i}]")
            return
        if not isinstance(node, dict):
            return
        for prop in URI_PROPERTIES.get(key or "", ()):
            if prop not in node:
                continue
            values = node[prop] if isinstance(node[prop], list) else [node[prop]]
            for i, value in enumerate(values):
                where = f"{path}.{prop}" + (f"[{i}]" if isinstance(node[prop], list) else "")
                if isinstance(value, str) and not is_valid_identifier_uri(value):
                    out.append(ValidationIssue(
                        severity=Severity.ERROR,
                        message=f"{prop} {value!r} at {where} is not a valid absolute URI",
                        path=where,
                        rule_id="acal:uri-values-are-valid",
                        hint=(
                            "Use an absolute URI, for example https://... or urn:<nid>:..., "
                            "with a URN namespace identifier of 2-32 letters, digits or hyphens."
                        ),
                    ))
        for child_key, child in node.items():
            visit(child, child_key, f"{path}.{child_key}" if path else child_key)

    visit(document, None, "")


_SUPPLEMENTARY_CHECKS = [
    _check_short_identifiers_resolve,
    _check_uri_values_are_valid,
    _check_value_representation,
    _check_xpath_version_supported,
    _check_no_bag_in_single_value_function,
    _check_rule_id_unique_within_policy,
    _check_policy_variable_scope,
    _check_rule_variable_scope,
]


def _bare_rule_id(rule_id: str | None) -> str:
    return (rule_id or "").split(":", 1)[-1]


def _norm_path(path: str | None) -> str:
    """Paths from the catalog start with '$.'; the supplementary checks' do not."""
    path = path or ""
    return path[2:] if path.startswith("$.") else path


def evaluate(
    document: Any,
    catalog: dict,
    extra_docs: list[Any] | None = None,
    shortid_sets: ShortIdSets | None = None,
    predefined_set_files: dict[str, str] | None = None,
    prefix: str = "acal",
    serialization: str = "ACAL",
) -> tuple[list[ValidationIssue], int, int, int]:
    """Run every rule in *catalog* against *document*, plus supplementary checks.

    Returns (issues, total, evaluated, skipped).
    - total:     every catalog rule, plus the supplementary checks
    - evaluated: rules/checks that ran to completion
    - skipped:   rules that did not: a rule kind this validator does not implement, a rule
                 that raised, or a rule that emitted an acal-skip issue (a cross-document
                 dependency). Any of these makes the result incomplete, never a clean pass.
    """
    issues: list[ValidationIssue] = []
    total = 0
    evaluated = 0
    skipped = 0

    context = _build_resolution_index(document, extra_docs)
    if shortid_sets is None:
        shortid_sets = ShortIdSets()
        shortid_sets.add_document(document)
        for doc in extra_docs or []:
            shortid_sets.add_document(doc)
    context["shortids"] = shortid_sets
    context["predefined_set_files"] = predefined_set_files or {}
    context["catalog"] = catalog

    for rule in catalog.get("Rule", []) or []:
        kind = rule.get("Kind")
        checker = _CHECKERS.get(kind)
        total += 1
        if not checker:
            # A rule this validator cannot evaluate is reported, never dropped: an
            # unrecognised kind is how an upstream catalog change first shows up.
            issues.append(ValidationIssue(
                severity=Severity.WARNING,
                message=(
                    f"Constraint '{rule.get('Id', '?')}' uses rule kind {kind!r}, which this "
                    "validator does not implement; it was not evaluated."
                ),
                rule_id=f"acal-skip:{rule.get('Id', '?')}",
            ))
            skipped += 1
            continue
        before = len(issues)
        try:
            checker(document, rule, issues, context=context)
        except Exception as exc:
            issues.append(ValidationIssue(
                severity=Severity.WARNING,
                message=f"Constraint '{rule.get('Id', '?')}' could not be evaluated: {exc}",
                rule_id=f"acal-eval-error:{rule.get('Id', '?')}",
            ))
        new_issues = issues[before:]
        if any((i.rule_id or "").startswith(("acal-skip:", "acal-eval-error:")) for i in new_issues):
            skipped += 1
        else:
            evaluated += 1

    catalog_found = {
        (_bare_rule_id(i.rule_id), _norm_path(i.path)) for i in issues if i.path
    }
    provenance = {
        rule.get("Id"): _provenance(rule) for rule in catalog.get("Rule", []) or []
    }
    for check in _SUPPLEMENTARY_CHECKS:
        total += 1
        try:
            found: list[ValidationIssue] = []
            check(document, found, context)
            for issue in found:
                bare = _bare_rule_id(issue.rule_id)
                # A supplementary check may overlap a catalog rule (the variable-scope checks
                # also catch the duplicates the catalog's uniqueness rules catch). Where both
                # reach the same node, the catalog's finding is the one kept.
                if (bare, _norm_path(issue.path)) in catalog_found:
                    continue
                if provenance.get(bare):
                    issue.spec_ref = provenance[bare]
                issues.append(issue)
            if any((i.rule_id or "").startswith("acal-skip:") for i in found):
                skipped += 1
                continue
        except Exception as exc:
            issues.append(ValidationIssue(
                severity=Severity.WARNING,
                message=f"Supplementary check '{check.__name__}' could not be evaluated: {exc}",
                rule_id=f"acal-eval-error:{check.__name__}",
            ))
            skipped += 1
            continue
        evaluated += 1

    return _for_caller(issues, prefix, serialization), total, evaluated, skipped


def _for_caller(issues: list[ValidationIssue], prefix: str, serialization: str) -> list[ValidationIssue]:
    """Rename the engine's neutral rule-id prefix and spec placeholder for the caller."""
    for issue in issues:
        rule_id = issue.rule_id or ""
        for neutral, named in (("acal-skip:", f"{prefix}-skip:"),
                               ("acal-eval-error:", f"{prefix}-eval-error:"),
                               ("acal:", f"{prefix}:")):
            if rule_id.startswith(neutral):
                issue.rule_id = named + rule_id[len(neutral):]
                break
        if issue.spec_ref:
            issue.spec_ref = issue.spec_ref.replace("<SERIALIZATION>", serialization)
    return issues
