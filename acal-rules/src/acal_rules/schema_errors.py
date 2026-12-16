"""Schema errors a person can act on: the failing place and reason, not the whole document.

A JSON Schema validator reports a document that fails a choice (``anyOf``/``oneOf``: Policy,
Bundle, Request, …) as one error at the choice, whose message is the entire instance and "is not
valid under any of the given schemas". The actual causes are in the error's ``context``, one
group per alternative. ``explain`` finds them:

1. Of the alternatives, take the one the document meant: the one whose failures reach furthest
   into the document. A wrong alternative fails at the choice itself (its root property is not
   there); the meant one fails somewhere inside.
2. Descend through nested choices the same way, down to errors that are not choices.
3. Report each at its own location, with a message that quotes at most a short excerpt of the
   instance.

Where no alternative goes further than another, the choice itself is reported, naming the forms
it allows. Works on ``jsonschema.ValidationError`` objects; nothing here imports jsonschema.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

_EXCERPT = 60
_CHOICES = ("anyOf", "oneOf")


@dataclass(frozen=True)
class Explained:
    path: str  # JSONPath of the failing location, "$" for the root
    message: str
    rule: str  # the JSON Schema keyword that failed, as jsonschema:<keyword>


def json_path(parts) -> str:
    out = "$"
    for p in parts:
        out += f"[{p}]" if isinstance(p, int) else f".{p}"
    return out


def excerpt(value: Any) -> str:
    """A short repr of *value*: whole if short, else its kind and opening."""
    text = repr(value)
    if len(text) <= _EXCERPT:
        return text
    if isinstance(value, dict):
        keys = ", ".join(map(str, list(value)[:4]))
        return f"an object with {keys}{', …' if len(value) > 4 else ''}"
    if isinstance(value, list):
        return f"a list of {len(value)} items"
    return text[:_EXCERPT - 1] + "…"


def _depth(error) -> int:
    return len(error.absolute_path)


def _branches(error) -> dict[int, list]:
    """The choice's sub-errors, grouped by alternative."""
    groups: dict[int, list] = {}
    for sub in error.context or ():
        index = sub.relative_schema_path[0] if sub.relative_schema_path else 0
        groups.setdefault(index, []).append(sub)
    return groups


def _reach(errors: list) -> int:
    """How far an alternative got: the deepest place it failed, through nested choices."""
    best = 0
    for e in errors:
        best = max(best, _depth(e))
        if e.validator in _CHOICES and e.context:
            best = max(best, max(_reach(g) for g in _branches(e).values()))
    return best


def _readable(definition: str) -> str:
    """A schema definition's name as the document writes it: PolicyDocument -> Policy."""
    for suffix in ("TypeTree", "Document", "Type"):
        if definition.endswith(suffix) and len(definition) > len(suffix):
            return definition[: -len(suffix)]
    return definition


def _form_name(schema: Any) -> str:
    if isinstance(schema, dict):
        if "$ref" in schema:
            return _readable(schema["$ref"].rsplit("/", 1)[-1])
        if "required" in schema and schema["required"]:
            return "an object with " + ", ".join(schema["required"])
        if "type" in schema:
            return f"a {schema['type']}"
    return "an alternative"


def _choice_message(error) -> str:
    forms = [_form_name(s) for s in (error.validator_value or [])]
    where = excerpt(error.instance)
    if error.validator == "oneOf" and not error.context:
        return f"{where} matches more than one of: {', '.join(forms)}"
    return f"{where} matches none of the forms allowed here: {', '.join(forms)}"


def _leaf_message(error) -> str:
    keyword = error.validator
    if keyword in ("additionalProperties", "unevaluatedProperties"):
        allowed = error.schema.get("properties") if isinstance(error.schema, dict) else None
        unexpected = sorted(set(error.instance) - set(allowed or {})) if isinstance(error.instance, dict) else []
        if unexpected:
            names = ", ".join(repr(n) for n in unexpected)
            return f"unexpected propert{'y' if len(unexpected) == 1 else 'ies'} {names}"
        return error.message
    if keyword == "required":
        return error.message
    if keyword == "type":
        return f"{excerpt(error.instance)} is not of type {error.validator_value!r}"
    if keyword == "enum":
        return f"{excerpt(error.instance)} is not one of {error.validator_value!r}"
    if keyword == "const":
        return f"{excerpt(error.instance)} must be {error.validator_value!r}"
    if keyword in ("pattern", "format"):
        return f"{excerpt(error.instance)} does not match the {keyword} {error.validator_value!r}"
    if keyword == "uniqueItems" and isinstance(error.instance, list):
        seen, repeated = [], []
        for item in error.instance:
            if item in seen and item not in repeated:
                repeated.append(item)
            seen.append(item)
        return f"repeats {', '.join(excerpt(r) for r in repeated)}; each item must be unique"
    bounds = {
        "minItems": "must have at least {} item(s)", "maxItems": "must have at most {} item(s)",
        "minLength": "must be at least {} character(s) long",
        "maxLength": "must be at most {} character(s) long",
        "minimum": "must be at least {}", "maximum": "must be at most {}",
        "minProperties": "must have at least {} propert(ies)",
        "maxProperties": "must have at most {} propert(ies)",
    }
    if keyword in bounds:
        return f"{excerpt(error.instance)} {bounds[keyword].format(error.validator_value)}"
    message = error.message
    if len(message) > 200:
        message = f"{excerpt(error.instance)} fails {keyword}"
    return message


def explain(error) -> list[Explained]:
    """The actionable causes of one schema error."""
    if error.validator in _CHOICES and error.context:
        groups = _branches(error)
        reach = {i: _reach(g) for i, g in groups.items()}
        furthest = max(reach.values())
        chosen = [i for i, r in reach.items() if r == furthest]
        if furthest > _depth(error) and len(chosen) == 1:
            out: list[Explained] = []
            for sub in groups[chosen[0]]:
                for item in explain(sub):
                    if item not in out:
                        out.append(item)
            return out
        return [Explained(json_path(error.absolute_path), _choice_message(error),
                          f"jsonschema:{error.validator}")]
    if error.validator in _CHOICES:
        return [Explained(json_path(error.absolute_path), _choice_message(error),
                          f"jsonschema:{error.validator}")]
    return [Explained(json_path(error.absolute_path), _leaf_message(error),
                      f"jsonschema:{error.validator}")]
