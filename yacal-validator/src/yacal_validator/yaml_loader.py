"""Read YACAL text as YAML 1.2.2 under the Core Schema (YACAL Sections 5.1 and 5.4.11).

The document is built from the parser's event stream rather than by a YAML library's own
constructor, for three reasons:

- **Resolution.** YACAL fixes the YAML 1.2.2 Core Schema (5.1.2). A general-purpose loader adds
  resolutions that schema does not have (timestamps, YAML 1.1 merge keys), so an unquoted
  ``2026-03-23`` would arrive as a date. Here a plain scalar resolves by the Core Schema's
  regular expressions and nothing else; a quoted or block scalar is always a string.
- **Key identity.** Two mapping keys are the same key when they are the same YAML node value:
  same resolved type and same value. A Python dict compares ``1`` and ``True`` as equal, which
  would report two distinct keys of a native ``Body`` as a duplicate.
- **Presentation.** The YACAL rules on tags, anchors, aliases, merge keys, nulls and quoting are
  about how the document is written, which a constructed value no longer shows. They are
  checked here, where each node's tag, anchor and scalar style are visible, and where it is
  known whether the node lies below the root of a native ``Body`` (5.4.11: there a null and a
  non-string key are content, and a key spelled ``<<`` is an ordinary string key).

Two presentation facts survive into the constructed value, because later rules need them: a
string written as a plain scalar is a :class:`PlainStr` (URIs and versions MUST be quoted, 5.1.3,
5.3.3), and an integer written in base 8 or 16 is a :class:`NonDecimalInt` (such a scalar SHALL NOT
be used where the data type is the standard ACAL Double, 5.4.4.3). Both behave exactly as ``str``
and ``int`` everywhere else.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from io import StringIO
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml import events as ev

from acal_rules.issues import Severity, ValidationIssue

_SPEC = "YACAL §5.1"
_BODY_SPEC = "YACAL §5.4.11"


class PlainStr(str):
    """A string that was written as a plain (unquoted) YAML scalar."""

    yaml_plain = True


class NonDecimalInt(int):
    """An integer that was written as an octal (``0o``) or hexadecimal (``0x``) YAML scalar."""

    yaml_base: int

    def __new__(cls, value: int, base: int) -> "NonDecimalInt":
        obj = super().__new__(cls, value)
        obj.yaml_base = base
        return obj


# YAML 1.2.2 Section 10.3.2, the Core Schema's resolution of a plain scalar, in this order.
_NULL = re.compile(r"null|Null|NULL|~|")
_TRUE = re.compile(r"true|True|TRUE")
_FALSE = re.compile(r"false|False|FALSE")
_INT10 = re.compile(r"[-+]?[0-9]+")
_INT8 = re.compile(r"0o[0-7]+")
_INT16 = re.compile(r"0x[0-9a-fA-F]+")
_FLOAT = re.compile(r"[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?")
_INF = re.compile(r"[-+]?(\.inf|\.Inf|\.INF)")
_NAN = re.compile(r"\.nan|\.NaN|\.NAN")

_ABSENT = object()


class _Oversize(Exception):
    def __init__(self, digits: int) -> None:
        super().__init__(digits)
        self.digits = digits


def _resolve_plain(text: str) -> Any:
    """The Core Schema value of a plain scalar's text."""
    if _NULL.fullmatch(text):
        return None
    if _TRUE.fullmatch(text):
        return True
    if _FALSE.fullmatch(text):
        return False
    if _INT10.fullmatch(text):
        try:
            return int(text)
        except ValueError:
            # CPython refuses to convert a decimal string of more than a few thousand digits
            # (a guard against quadratic conversion). That is a limit of this validator, not
            # a fault of the document.
            raise _Oversize(len(text.lstrip("+-"))) from None
    if _INT8.fullmatch(text):
        return NonDecimalInt(int(text[2:], 8), 8)
    if _INT16.fullmatch(text):
        return NonDecimalInt(int(text[2:], 16), 16)
    if _FLOAT.fullmatch(text):
        return float(text)
    if _INF.fullmatch(text):
        return -math.inf if text.startswith("-") else math.inf
    if _NAN.fullmatch(text):
        return math.nan
    return PlainStr(text)


def _key_identity(value: Any) -> tuple:
    """Two mapping keys are the same key when they are the same Core Schema value."""
    if value is None:
        return ("null",)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, int):
        return ("int", int(value))
    if isinstance(value, float):
        return ("float", "nan" if math.isnan(value) else value)
    if isinstance(value, str):
        return ("str", str(value))
    return ("node", id(value))


@dataclass
class Loaded:
    """The constructed document, the presentation issues found while reading it, and the
    places where a value exceeded what this validator can represent."""

    document: Any = None
    issues: list[ValidationIssue] = field(default_factory=list)
    oversize: list[str] = field(default_factory=list)
    fatal: bool = False


def _below_body_root(segments: list[str]) -> bool:
    """True below the root of a native ``Body`` (a ``Body`` property of a ``Content`` mapping)."""
    for i in range(1, len(segments) - 1):
        if segments[i] == "Body" and segments[i - 1] == "Content":
            return True
    return False


def _path(segments: list[str]) -> str:
    out = "$"
    for seg in segments:
        out += seg if seg.startswith("[") else f".{seg}"
    return out


class _Builder:
    def __init__(self, loaded: Loaded) -> None:
        self.loaded = loaded
        self.anchors: dict[str, Any] = {}

    def error(self, message: str, segments: list[str], rule: str, spec: str = _SPEC) -> None:
        self.loaded.issues.append(ValidationIssue(
            severity=Severity.ERROR, message=message, path=_path(segments),
            rule_id=rule, spec_ref=spec,
        ))

    def _node_features(self, event: Any, segments: list[str]) -> None:
        if getattr(event, "tag", None) is not None:
            self.error(f"YAML tags are not allowed in YACAL documents ({event.tag}).",
                       segments, "yaml:disallowed-tag")
        if getattr(event, "anchor", None) is not None:
            self.error("YAML anchors and aliases are not allowed in YACAL documents.",
                       segments, "yaml:disallowed-anchor")

    def node(self, events: Any, event: Any, segments: list[str]) -> Any:
        """Build the node that starts with *event*; consume its events."""
        if isinstance(event, ev.AliasEvent):
            self.error("YAML anchors and aliases are not allowed in YACAL documents.",
                       segments, "yaml:disallowed-anchor")
            return self.anchors.get(event.anchor)
        self._node_features(event, segments)
        if isinstance(event, ev.ScalarEvent):
            value = self.scalar(event, segments)
        elif isinstance(event, ev.SequenceStartEvent):
            value = []
            for child in events:
                if isinstance(child, ev.SequenceEndEvent):
                    break
                value.append(self.node(events, child, segments + [f"[{len(value)}]"]))
        elif isinstance(event, ev.MappingStartEvent):
            value = self.mapping(events, segments)
        else:  # pragma: no cover - the parser yields nothing else inside a document
            raise ValueError(f"unexpected YAML event {type(event).__name__}")
        if getattr(event, "anchor", None) is not None:
            self.anchors[event.anchor] = value
        return value

    def scalar(self, event: Any, segments: list[str]) -> Any:
        # A quoted or block scalar, or any scalar with an explicit tag (already reported), is
        # a string; only a plain, untagged scalar is resolved by the Core Schema.
        if event.style is not None or event.tag is not None:
            # ruamel marks the fold points of a folded (>) scalar with BEL in the event text;
            # its own constructor removes them, and so must this one.
            return event.value.replace("\a", "") if event.style == ">" else event.value
        try:
            value = _resolve_plain(event.value)
        except _Oversize as exc:
            self.loaded.oversize.append(_path(segments))
            self.loaded.issues.append(ValidationIssue(
                severity=Severity.WARNING,
                message=(
                    f"An integer of {exc.digits} decimal digits exceeds what this validator "
                    "can convert; the document was not fully validated. ACAL lets an "
                    "implementation document such an input acceptance limit (Annex C.2.6)."
                ),
                path=_path(segments), rule_id="yaml:integer-not-evaluated",
                spec_ref="ACAL Core Annex C.2.6",
            ))
            return 0
        if value is None and not _below_body_root(segments):
            self.error("YAML null values are not allowed in YACAL documents.",
                       segments, "yaml:null-value")
        return value

    def mapping(self, events: Any, segments: list[str]) -> dict:
        in_body = _below_body_root(segments + ["?"])
        out: dict = {}
        seen: dict[tuple, str] = {}
        while True:
            key_event = next(events)
            if isinstance(key_event, ev.MappingEndEvent):
                return out
            key = self.node(events, key_event, segments + ["?"])
            if isinstance(key, (dict, list)):
                if not in_body:
                    self.error("A YACAL mapping key must be a scalar.", segments, "yaml:complex-key")
                key = repr(key)
            ident = _key_identity(key)
            # The text under which the key is stored in the constructed mapping, which JSON
            # Schema and the model rules read as names.
            if isinstance(key, str):
                name = str(key)
            else:
                name = (key_event.value if isinstance(key_event, ev.ScalarEvent) else repr(key))
                if not in_body:
                    self.error(f"The key {name!r} is not a string; a non-string key is allowed "
                               "only below the root of a native Body.",
                               segments, "yaml:non-string-key", _BODY_SPEC)
            if (isinstance(key_event, ev.ScalarEvent) and key_event.style is None
                    and key_event.value == "<<" and not in_body):
                self.error("YAML merge keys are not allowed in YACAL documents.",
                           segments, "yaml:disallowed-merge-key")
            child_segments = segments + [name]
            value = self.node(events, next(events), child_segments)
            if ident in seen:
                self.error(f"The mapping repeats the key {name!r}.", segments, "yaml:duplicate-key")
                continue
            seen[ident] = name
            if name in out:
                # Distinct YAML keys with the same text (only possible below a Body root, for
                # example 1 and "1"): the Body is opaque here, so the later one is dropped.
                continue
            out[name] = value


def load(content: str) -> Loaded:
    """Read *content* as one YACAL document."""
    loaded = Loaded()
    try:
        events = iter(list(YAML(typ="rt").parse(StringIO(content))))
    except Exception as exc:  # noqa: BLE001 - any parser failure is a syntax error
        loaded.issues.append(ValidationIssue(
            severity=Severity.ERROR, message=f"YAML parse error: {exc}", path="$",
            rule_id="parse:yaml-syntax",
        ))
        loaded.fatal = True
        return loaded

    builder = _Builder(loaded)
    documents: list[Any] = []
    for event in events:
        if isinstance(event, ev.DocumentStartEvent):
            root_event = next(events)
            if isinstance(root_event, ev.DocumentEndEvent):
                documents.append(_ABSENT)
                continue
            try:
                documents.append(builder.node(events, root_event, []))
            except RecursionError:
                loaded.issues = [ValidationIssue(
                    severity=Severity.WARNING,
                    message="The document nests deeper than this validator can read; it was "
                            "not validated.",
                    path="$", rule_id="yaml:nesting-not-evaluated",
                )]
                loaded.fatal = True
                loaded.oversize.append("$")
                return loaded
            next(events)  # DocumentEndEvent

    if len(documents) > 1:
        loaded.issues = [ValidationIssue(
            severity=Severity.ERROR,
            message="YACAL documents MUST NOT use YAML multi-document streams.",
            path="$", rule_id="yaml:multi-document-stream", spec_ref="YACAL §5.1.4 / §7.4",
        )]
        loaded.fatal = True
        return loaded
    if not documents or documents[0] is _ABSENT or documents[0] is None:
        loaded.issues = [ValidationIssue(
            severity=Severity.ERROR, message="Document is empty.", path="$", rule_id="parse:empty",
        )]
        loaded.fatal = True
        return loaded
    loaded.document = documents[0]
    return loaded
