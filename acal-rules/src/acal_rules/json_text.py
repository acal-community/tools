"""Read JSON text, refusing an object that repeats a name.

JACAL 5.2: "A JSON processor SHALL reject a JSON object that represents an ACAL object and
repeats a name" (ACAL Core 7.1.1: "An ACAL object SHALL NOT have two properties with the same
name"); Core 7.36: "A JSON document, in any form, SHALL NOT have an object with duplicate names,
and a processor SHALL reject one". Python's ``json`` keeps the last of two members with one
name, silently. ``loads`` refuses every repeated name, in every object: an ACAL object, an
object that only wraps one under its type name, and JSON content alike. Names are compared
after their escapes are processed, so ``"Effect"`` and ``"Eff\\u0065ct"`` are the same name.

Every reader of JSON in this repository that can see a document from outside uses it, so that
none of them can take a different member from the others.
"""
from __future__ import annotations

import json
from typing import Any


class DuplicateName(ValueError):
    """A JSON object that repeats a name. *path* locates the object, JSONPath style."""

    def __init__(self, name: str, path: str) -> None:
        super().__init__(
            f"The JSON object at {path} repeats the name {name!r}; a JSON processor SHALL reject "
            "it (JACAL 5.2; ACAL Core 7.1.1 and 7.36).")
        self.name = name
        self.path = path


class _Repeated:
    """Stands in for an object that repeated a name, until the whole text is parsed and the
    object's place in it is known."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name


def _pairs(items: list[tuple[str, Any]]) -> Any:
    out: dict[str, Any] = {}
    for name, value in items:
        if name in out:
            return _Repeated(name)
        out[name] = value
    return out


def _find(document: Any) -> DuplicateName | None:
    """The first object that repeated a name, in document order; iterative, so it follows any
    nesting the parser itself could."""
    stack: list[tuple[Any, str]] = [(document, "$")]
    while stack:
        node, path = stack.pop()
        if isinstance(node, _Repeated):
            return DuplicateName(node.name, path)
        if isinstance(node, dict):
            stack.extend(reversed([
                (value, f"{path}.{key}" if key.isidentifier() else f"{path}[{key!r}]")
                for key, value in node.items()]))
        elif isinstance(node, list):
            stack.extend(reversed([(item, f"{path}[{i}]") for i, item in enumerate(node)]))
    return None


def loads(text: str, **options: Any) -> Any:
    """``json.loads(text, **options)``, but an object that repeats a name raises
    :class:`DuplicateName`. *options* are ``json.loads``'s, except ``object_pairs_hook`` and
    ``object_hook``, which this function supplies."""
    if "object_pairs_hook" in options or "object_hook" in options:
        raise TypeError("loads supplies its own object_pairs_hook")
    document = json.loads(text, object_pairs_hook=_pairs, **options)
    found = _find(document)
    if found is not None:
        raise found
    return document


__all__ = ["DuplicateName", "loads"]
