"""Short-identifier evaluation (ACAL Core 8.3) for the constraint checks.

An IdentifierType value is one of:
  - an absolute URI, which evaluates to itself;
  - a short identifier name, which evaluates to that short identifier's expanded value;
  - text containing one or more '{name}' references, each replaced by the expanded value.

A short identifier name must belong to a set referenced by the *containing* Policy,
SharedVariableDefinition, Request or Response through its ShortIdSetReference. There is
no inheritance: a Policy nested in another Policy declares its own references. Sets are
found in the document itself (a standalone ShortIdSet, or a Bundle's sets), in documents
supplied with --include, and in the predefined sets the specification ships, which apply
only where a document references them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SHORT_NAME = re.compile(r"^[A-Za-z][0-9A-Za-z]*(-[0-9A-Za-z]+)*$")
BRACED_NAME = re.compile(r"\{([A-Za-z][0-9A-Za-z]*(?:-[0-9A-Za-z]+)*)\}")

# The objects whose ShortIdSetReference governs the identifiers inside them.
SCOPE_KEYS = ("Policy", "SharedVariableDefinition", "Request", "Response")

# Identifier-typed properties (IdentifierType in the core and profile structure schemas).
# These names are identifiers wherever they occur; two more are identifiers only under a
# particular parent.
IDENTIFIER_PROPERTIES = frozenset({
    "AttributeId", "Category", "CombiningAlgId", "DataType", "FunctionId",
    # XPath profile
    "ContextSelectorId", "XPathCategory", "XPathVersion",
})
IDENTIFIER_PROPERTIES_BY_PARENT = {
    "Id": frozenset({"Function", "NoticeExpression", "Notice"}),
    "Value": frozenset({"StatusCode"}),
}

_MAX_DEPTH = 32


class Unresolvable(Exception):
    """A value cannot be evaluated.

    kind is 'unknown-name' (the name is in none of the available referenced sets: the
    document is wrong) or 'missing-set' (a referenced set is not available, so whether the
    name is defined cannot be known: the check is incomplete).
    """

    def __init__(self, kind: str, name: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind
        self.name = name


@dataclass
class _Set:
    names: dict[str, str]
    refs: list[str]


@dataclass
class Scope:
    names: dict[str, str] = field(default_factory=dict)
    missing_sets: set[str] = field(default_factory=set)
    conflicts: dict[str, set[str]] = field(default_factory=dict)

    def evaluate(self, value: str) -> str:
        """Evaluate an IdentifierType value to an absolute URI, or raise Unresolvable."""
        return self._evaluate(value, 0)

    def _evaluate(self, value: str, depth: int) -> str:
        if "{" in value:
            return BRACED_NAME.sub(lambda m: self._expand(m.group(1), depth), value)
        if SHORT_NAME.match(value):
            return self._expand(value, depth)
        return value

    def _expand(self, name: str, depth: int) -> str:
        if depth > _MAX_DEPTH:
            raise Unresolvable("unknown-name", name, f"short identifier {name!r} expands recursively without end")
        if name in self.conflicts:
            values = ", ".join(sorted(self.conflicts[name]))
            raise Unresolvable("unknown-name", name, f"short identifier {name!r} is defined differently in two referenced sets ({values})")
        if name not in self.names:
            if self.missing_sets:
                sets = ", ".join(sorted(self.missing_sets))
                raise Unresolvable("missing-set", name, f"short identifier {name!r} may be defined in a referenced set that is not available ({sets})")
            raise Unresolvable("unknown-name", name, f"short identifier {name!r} is not defined in any referenced short identifier set")
        return self._evaluate(self.names[name], depth + 1)


def _as_set(obj: Any) -> tuple[str, _Set] | None:
    """Read a ShortIdSet mapping. Accepts the {ShortIdSet: {...}} wrapper and a bare set."""
    if isinstance(obj, dict) and isinstance(obj.get("ShortIdSet"), dict):
        obj = obj["ShortIdSet"]
    if not isinstance(obj, dict) or not isinstance(obj.get("Id"), str):
        return None
    entries = obj.get("ShortId", obj.get("ShortIdentifier")) or []
    names = {
        str(e["Name"]): str(e["Value"])
        for e in entries
        if isinstance(e, dict) and "Name" in e and "Value" in e
    }
    refs = obj.get("ShortIdSetReference") or []
    return obj["Id"], _Set(names=names, refs=[str(r) for r in refs] if isinstance(refs, list) else [])


class ShortIdSets:
    """Every short identifier set available while validating one document."""

    def __init__(self) -> None:
        self._sets: dict[str, _Set] = {}
        self.unreadable_files: list[str] = []

    def add_document(self, doc: Any) -> None:
        if not isinstance(doc, dict):
            return
        found = _as_set(doc.get("ShortIdSet")) if isinstance(doc.get("ShortIdSet"), dict) else None
        if found:
            self._sets.setdefault(*found)
        bundle = doc.get("Bundle")
        if isinstance(bundle, dict):
            for s in bundle.get("ShortIdSet") or []:
                found = _as_set(s)
                if found:
                    self._sets.setdefault(*found)

    def add_predefined(self, path: Path, loader) -> None:
        try:
            found = _as_set(loader(path))
        except Exception:
            found = None
        if found is None:
            self.unreadable_files.append(path.name)
            return
        self._sets.setdefault(*found)

    def scope(self, refs: Any) -> Scope:
        """The names visible through *refs*, followed recursively."""
        scope = Scope()
        seen: set[str] = set()
        pending = [str(r) for r in refs] if isinstance(refs, list) else []
        while pending:
            set_id = pending.pop(0)
            if set_id in seen:
                continue
            seen.add(set_id)
            s = self._sets.get(set_id)
            if s is None:
                scope.missing_sets.add(set_id)
                continue
            for name, value in s.names.items():
                if name in scope.names and scope.names[name] != value:
                    scope.conflicts.setdefault(name, {scope.names[name]}).add(value)
                scope.names.setdefault(name, value)
            pending.extend(s.refs)
        return scope


def identifier_values(document: Any):
    """Yield (path, value, scope_refs) for every identifier-typed string in *document*.

    scope_refs is the ShortIdSetReference of the nearest containing scope object, or None
    when the value sits in no such object.
    """
    def walk(node: Any, parent_key: str | None, path: str, refs: Any):
        if isinstance(node, dict):
            for key, value in node.items():
                child = f"{path}.{key}"
                if key == "ShortIdSet":
                    continue  # set definitions hold ShortIdValueType, not identifiers
                if isinstance(value, str) and (
                    key in IDENTIFIER_PROPERTIES
                    or parent_key in IDENTIFIER_PROPERTIES_BY_PARENT.get(key, ())
                ):
                    yield child, value, refs
                if key in SCOPE_KEYS:
                    if isinstance(value, dict):
                        yield from walk(value, key, child, value.get("ShortIdSetReference") or [])
                    elif isinstance(value, list):
                        for i, item in enumerate(value):
                            item_refs = (item.get("ShortIdSetReference") or []) if isinstance(item, dict) else []
                            yield from walk(item, key, f"{child}[{i}]", item_refs)
                    continue
                yield from walk(value, key, child, refs)
        elif isinstance(node, list):
            for i, item in enumerate(node):
                yield from walk(item, parent_key, f"{path}[{i}]", refs)

    yield from walk(document, None, "$", None)
