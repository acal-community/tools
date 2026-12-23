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


class JsonNumber(str):
    """A JSON number kept as its token text, so that it keeps its exact value through a
    conversion (ACAL Core 7.36: "numbers with the same exact value"). ``loads`` makes one when
    asked (``parse_int=JsonNumber, parse_float=JsonNumber``); ``dumps`` writes it as it came."""

    __slots__ = ()


# Characters a JSON text written into XML could not carry raw: XML 1.0 has no U+FFFE, U+FFFF or
# surrogate code points. json already escapes the C0 controls; these are escaped too, so that a
# JSON text written by ``dumps`` can always go into XML character content.
_NOT_XML = {cp: f"\\u{cp:04x}" for cp in (0xFFFE, 0xFFFF)}


def _string(text: str, ensure_ascii: bool) -> str:
    out = json.dumps(text, ensure_ascii=ensure_ascii)
    if not ensure_ascii:
        out = "".join(f"\\u{ord(c):04x}" if 0xD800 <= ord(c) <= 0xDFFF else c for c in out)
        out = out.translate(_NOT_XML)
    return out


def _key(key: Any) -> str:
    if isinstance(key, str):
        return key
    if key is True:
        return "true"
    if key is False:
        return "false"
    if key is None:
        return "null"
    if isinstance(key, (int, float)):
        return json.dumps(key)
    raise TypeError(f"keys must be str, int, float, bool or None, not {type(key).__name__}")


def dumps(obj: Any, *, indent: int | None = None, ensure_ascii: bool = True) -> str:
    """JSON text for *obj*, exactly as ``json.dumps(obj, indent=indent, ensure_ascii=...)`` writes
    it, except that a :class:`JsonNumber` is written as its own text. With ``ensure_ascii=False``
    the characters XML cannot hold (U+FFFE, U+FFFF, surrogates) are still escaped."""
    parts: list[str] = []

    def write(node: Any, level: int) -> None:
        if isinstance(node, JsonNumber):
            parts.append(str.__str__(node))
        elif isinstance(node, str):
            parts.append(_string(node, ensure_ascii))
        elif node is None or isinstance(node, (bool, int, float)):
            parts.append(json.dumps(node))
        elif isinstance(node, dict):
            if not node:
                parts.append("{}")
                return
            items = list(node.items())
            if indent is None:
                parts.append("{")
                for i, (key, value) in enumerate(items):
                    parts.append(("" if i == 0 else ", ") + _string(_key(key), ensure_ascii) + ": ")
                    write(value, level + 1)
                parts.append("}")
            else:
                inner, outer = "\n" + " " * (indent * (level + 1)), "\n" + " " * (indent * level)
                parts.append("{")
                for i, (key, value) in enumerate(items):
                    parts.append(("" if i == 0 else ",") + inner + _string(_key(key), ensure_ascii) + ": ")
                    write(value, level + 1)
                parts.append(outer + "}")
        elif isinstance(node, (list, tuple)):
            if not node:
                parts.append("[]")
                return
            if indent is None:
                parts.append("[")
                for i, item in enumerate(node):
                    if i:
                        parts.append(", ")
                    write(item, level + 1)
                parts.append("]")
            else:
                inner, outer = "\n" + " " * (indent * (level + 1)), "\n" + " " * (indent * level)
                parts.append("[")
                for i, item in enumerate(node):
                    parts.append(("" if i == 0 else ",") + inner)
                    write(item, level + 1)
                parts.append(outer + "]")
        else:
            raise TypeError(f"Object of type {type(node).__name__} is not JSON serializable")

    write(obj, 0)
    return "".join(parts)


def exact_numbers(node: Any) -> Any:
    """*node* with every :class:`JsonNumber` replaced by the int or float ``json`` would have
    made of it: for the parts of a document that are not content."""
    if isinstance(node, JsonNumber):
        text = str.__str__(node)
        return int(text) if not any(c in text for c in ".eE") else float(text)
    if isinstance(node, dict):
        return {k: exact_numbers(v) for k, v in node.items()}
    if isinstance(node, list):
        return [exact_numbers(v) for v in node]
    return node


__all__ = ["DuplicateName", "JsonNumber", "dumps", "exact_numbers", "loads"]
