"""The rules on a Content Body (ACAL 7.36), for the media types ACAL itself defines.

For application/json, application/yaml and application/xml, a Body takes the form the
representation's column of the 7.36 table gives, or is Base64 data with Encoding base64; the
Base64 data decodes to the UTF-8 encoding of the document text; Encoding has no other value;
an XML document carried as text declares no encoding other than UTF-8; and "A JSON document,
in any form, SHALL NOT have an object with duplicate names, and a processor SHALL reject one".
A YAML document's mapping keys are unique (YAML 1.2.2 Section 3.2.1.1), compared as the YACAL
reader compares a native YAML document's keys, so a key a YAML text repeats is refused too.
The document must also be what the media type says: a JSON object or array, a YAML mapping or
sequence, an XML document.

Other media types are a profile's to define and are left alone. Embedded YAML text is only
parsed into events, never constructed, so an alias is never expanded; embedded XML is parsed by
expat, which refuses exponential entity expansion.
"""

from __future__ import annotations

import base64
import binascii
import re
import xml.etree.ElementTree as ET
from io import StringIO
from typing import Any

from . import json_text, yaml_core
from .issues import Severity, ValidationIssue

_DEFAULT_MEDIA = {"jacal": "application/json", "yacal": "application/yaml",
                  "xacml": "application/xml"}
# The native Body form, per representation (the 7.36 table); every other cell is text.
_NATIVE = {("jacal", "application/json"), ("yacal", "application/yaml"),
           ("xacml", "application/xml")}
_KNOWN = ("application/json", "application/yaml", "application/xml")
_XML_DECL = re.compile(r"""\A\s*<\?xml[^>]*?\bencoding\s*=\s*["']([^"']+)["']""")
_SPEC = "ACAL §7.36"


def _media(content: dict, serialization: str) -> str | None:
    raw = content.get("MediaType")
    if raw is None:
        return _DEFAULT_MEDIA.get(serialization)
    return str(raw).split(";", 1)[0].strip().lower() if isinstance(raw, str) else None


def _json_problem(text: str) -> str | None:
    def no_constant(token):
        raise ValueError(f"{token} is not JSON")

    try:
        doc = json_text.loads(text, parse_constant=no_constant)
    except json_text.DuplicateName as exc:
        return f"has an object with the duplicate name {exc.name!r} (at {exc.path})"
    except ValueError as exc:
        return f"is not a JSON text ({exc})"
    if not isinstance(doc, (dict, list)):
        return "is JSON text, but not of an object or an array"
    return None


def _yaml_problem(text: str) -> str | None:
    from ruamel.yaml import YAML
    from ruamel.yaml import events as ev

    try:
        events = list(YAML(typ="rt").parse(StringIO(text)))
    except Exception as exc:  # noqa: BLE001 - any parser failure
        return f"is not a YAML text ({str(exc).splitlines()[0]})"
    starts = [i for i, e in enumerate(events) if isinstance(e, ev.DocumentStartEvent)]
    if len(starts) != 1:
        return "is not a single YAML document"
    root = events[starts[0] + 1]
    if isinstance(root, ev.AliasEvent) or not isinstance(
            root, (ev.MappingStartEvent, ev.SequenceStartEvent)):
        return "is YAML text, but not of a mapping or a sequence"
    # YAML 1.2.2 3.2.1.1: the keys of a mapping are unique, compared as the YACAL reader
    # compares them (yaml_core).
    repeated = yaml_core.repeated_key(events)
    if repeated is not None:
        return f"has a mapping that repeats the key {repeated!r} (YAML 1.2.2 Section 3.2.1.1)"
    return None


def _xml_problem(text: str) -> str | None:
    declared = _XML_DECL.match(text)
    if declared and declared.group(1).strip().lower() not in ("utf-8", "utf8"):
        return f"declares the encoding {declared.group(1)!r}; an XML document here is UTF-8"
    try:
        # A str carries no octets: drop a declaration so expat does not re-decode it.
        ET.fromstring(text[declared.end():].split("?>", 1)[-1] if declared else text)
    except ET.ParseError as exc:
        return f"is not a well-formed XML document ({exc})"
    return None


_TEXT_CHECKS = {"application/json": _json_problem, "application/yaml": _yaml_problem,
                "application/xml": _xml_problem}


def _contents(node: Any, path: str):
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{path}.{key}" if path else key
            if key == "Content" and isinstance(value, dict):
                yield child, value
                continue  # a Body is content, not a document to search
            yield from _contents(value, child)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from _contents(item, f"{path}[{i}]")


def content_body_problems(content: dict, serialization: str) -> list[tuple[str, str]]:
    """What is wrong with one Content object's Body in *serialization*: a list of (the property,
    ``Body`` or ``Encoding``, and the message). Empty when nothing is, and for a media type this
    module does not define."""
    media = _media(content, serialization)
    if media not in _KNOWN or "Body" not in content:
        return []
    body = content["Body"]
    encoding = content.get("Encoding")
    if encoding is not None:
        if encoding != "base64":
            return [("Encoding", f"Encoding {encoding!r} is not allowed for {media}; "
                                 "the only value is base64.")]
        if not isinstance(body, str):
            return [("Body", "With Encoding base64 the Body is a string of Base64 data.")]
        try:
            octets = base64.b64decode("".join(body.split()), validate=True)
        except (binascii.Error, ValueError):
            return [("Body", "The Body is not Base64 data.")]
        try:
            text = octets.decode("utf-8")
        except UnicodeDecodeError:
            return [("Body", "The Base64 data does not decode to UTF-8; a processor SHALL "
                             "reject it.")]
    else:
        native = (serialization, media) in _NATIVE
        if native and serialization != "xacml":
            if not isinstance(body, (dict, list)):
                form = "a JSON object or array" if media == "application/json" else \
                    "a YAML mapping or sequence"
                return [("Body", f"In this representation the Body of {media} content is "
                                 f"{form} itself, not a {type(body).__name__}.")]
            return []  # the parser already applied the representation's own rules
        if native:
            return []  # XML content in XACML 4.0: the child element, read by the reader
        if not isinstance(body, str):
            return [("Body", f"In this representation the Body of {media} content is a "
                             "string holding the document text.")]
        text = body
    problem = _TEXT_CHECKS[media](text)
    return [("Body", f"The {media} document of this Content {problem}.")] if problem else []


def check_content_bodies(document: Any, out: list[ValidationIssue],
                         context: dict | None = None) -> None:
    serialization = (context or {}).get("serialization")
    if serialization not in _DEFAULT_MEDIA:
        return
    for path, content in _contents(document, ""):
        for prop, message in content_body_problems(content, serialization):
            out.append(ValidationIssue(severity=Severity.ERROR, message=message,
                                       path=f"{path}.{prop}", rule_id="acal:content-body",
                                       spec_ref=_SPEC))
