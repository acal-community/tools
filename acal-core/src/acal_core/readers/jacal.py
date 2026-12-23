from typing import Any

from acal_rules import json_text
from acal_rules.json_text import JsonNumber, exact_numbers


def load(path: str, strict: bool = False) -> dict:
    """Load a JACAL document. An object that repeats a name is refused (JACAL 5.2, ACAL Core
    7.1.1 and 7.36): ``json_text.DuplicateName`` names it. A number inside a Content Body keeps
    its exact text (a :class:`JsonNumber`, ACAL Core 7.36); every other number reads as ``json``
    reads it. The strict parameter is accepted for API compatibility with the XACML reader but is
    currently a no-op.
    """
    with open(path, encoding="utf-8") as fh:
        document = json_text.loads(fh.read(), parse_float=JsonNumber, parse_int=JsonNumber)
    return _numbers(document)


def _numbers(node: Any) -> Any:
    """Numbers as ``json`` reads them, except inside a Content Body."""
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            if key == "Content" and isinstance(value, dict):
                out[key] = _content(value)
            elif key == "Content" and isinstance(value, list):  # StatusDetail's Content array
                out[key] = [_content(v) if isinstance(v, dict) else exact_numbers(v) for v in value]
            else:
                out[key] = _numbers(value)
        return out
    if isinstance(node, list):
        return [_numbers(v) for v in node]
    return exact_numbers(node)


def _content(content: dict) -> dict:
    return {k: (v if k == "Body" else exact_numbers(v)) for k, v in content.items()}
