"""The rules on a Content Body (ACAL 7.36), for the media types ACAL itself defines.

For application/json, application/yaml and application/xml, a Body takes the form the
representation's column of the 7.36 table gives, or is Base64 data with Encoding base64; the
Base64 data decodes to the UTF-8 encoding of the document text; Encoding has no other value;
an XML document carried as text declares no encoding other than UTF-8; and "A JSON document,
in any form, SHALL NOT have an object with duplicate names, and a processor SHALL reject one".
The document must also be what the media type says: a JSON object or array, a YAML mapping or
sequence, an XML document.

Other media types are a profile's to define and are left alone. Embedded YAML text is only
parsed into events, never constructed, so an alias is never expanded; embedded XML is parsed by
expat, which refuses exponential entity expansion.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import xml.etree.ElementTree as ET
from io import StringIO
from typing import Any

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
    dupes: list[str] = []

    def pairs(items):
        seen: dict = {}
        for k, v in items:
            if k in seen:
                dupes.append(k)
            seen[k] = v
        return seen

    def no_constant(token):
        raise ValueError(f"{token} is not JSON")

    try:
        doc = json.loads(text, object_pairs_hook=pairs, parse_constant=no_constant)
    except ValueError as exc:
        return f"is not a JSON text ({exc})"
    if dupes:
        return f"has an object with the duplicate name {dupes[0]!r}"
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


def check_content_bodies(document: Any, out: list[ValidationIssue],
                         context: dict | None = None) -> None:
    serialization = (context or {}).get("serialization")
    if serialization not in _DEFAULT_MEDIA:
        return

    def report(path: str, message: str) -> None:
        out.append(ValidationIssue(severity=Severity.ERROR, message=message, path=path,
                                   rule_id="acal:content-body", spec_ref=_SPEC))

    for path, content in _contents(document, ""):
        media = _media(content, serialization)
        if media not in _KNOWN or "Body" not in content:
            continue
        body = content["Body"]
        where = f"{path}.Body"
        encoding = content.get("Encoding")
        if encoding is not None:
            if encoding != "base64":
                report(f"{path}.Encoding", f"Encoding {encoding!r} is not allowed for {media}; "
                                           "the only value is base64.")
                continue
            if not isinstance(body, str):
                report(where, "With Encoding base64 the Body is a string of Base64 data.")
                continue
            try:
                octets = base64.b64decode("".join(body.split()), validate=True)
            except (binascii.Error, ValueError):
                report(where, "The Body is not Base64 data.")
                continue
            try:
                text = octets.decode("utf-8")
            except UnicodeDecodeError:
                report(where, "The Base64 data does not decode to UTF-8; a processor SHALL "
                              "reject it.")
                continue
        else:
            native = (serialization, media) in _NATIVE
            if native and serialization != "xacml":
                if not isinstance(body, (dict, list)):
                    form = "a JSON object or array" if media == "application/json" else \
                        "a YAML mapping or sequence"
                    report(where, f"In this representation the Body of {media} content is "
                                  f"{form} itself, not a {type(body).__name__}.")
                continue  # the parser already applied the representation's own rules
            if native:
                continue  # XML content in XACML 4.0: the child element, read by the reader
            if not isinstance(body, str):
                report(where, f"In this representation the Body of {media} content is a "
                              "string holding the document text.")
                continue
            text = body
        problem = _TEXT_CHECKS[media](text)
        if problem:
            report(where, f"The {media} document of this Content {problem}.")
