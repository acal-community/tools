"""The rules on short identifier definitions and on reaching sets (ACAL 7.2, 7.3, 7.4, 7.14).

The constraint catalog checks a set's own names for uniqueness and a set's references for
cycles and repeats. It does not check what a ShortId's Value may reference, a name that repeats
one a referenced set supplies, or how often a Policy or SharedVariableDefinition reaches a set.
"""

from __future__ import annotations

import re
from typing import Any

from .issues import Severity, ValidationIssue
from .shortids import BRACED_NAME, ShortIdSets

_RULE = "short-identifier-definitions"
_REACH_RULE = "short-identifier-set-reached-once"
_SPEC = "ACAL §7.2, §7.3"
_URI_CHAR = r"[!#-;=?-\[\]_a-z~]"
_NAME = r"[A-Za-z][0-9A-Za-z]*(?:-[0-9A-Za-z]+)*"
# ACAL 7.3: "a character string with only characters allowed in a URI (curly brackets are not
# allowed)", or such characters around bracketed short identifier names.
_VALUE_FORM = re.compile(rf"{_URI_CHAR}*(\{{{_NAME}\}}{_URI_CHAR}*)*")


def _document_sets(document: Any):
    """(path, set object) for the short identifier sets this document defines."""
    if not isinstance(document, dict):
        return
    if isinstance(document.get("ShortIdSet"), dict):
        yield "ShortIdSet", document["ShortIdSet"]
    bundle = document.get("Bundle")
    if isinstance(bundle, dict):
        for i, s in enumerate(bundle.get("ShortIdSet") or []):
            if isinstance(s, dict):
                yield f"Bundle.ShortIdSet[{i}]", s


def _reached(sets: ShortIdSets, refs: list) -> tuple[dict[str, int], bool]:
    """How many times each set is reached through *refs*, following references; and whether
    some set on the way is not available (so the count may be incomplete)."""
    counts: dict[str, int] = {}
    missing = False
    stack = [str(r) for r in refs]
    guard = 0
    while stack and guard < 10_000:
        guard += 1
        set_id = stack.pop()
        counts[set_id] = counts.get(set_id, 0) + 1
        if counts[set_id] > 1:
            continue  # reported; do not walk a repeated (or cyclic) branch again
        found = sets._sets.get(set_id)
        if found is None:
            missing = True
            continue
        stack.extend(found.refs)
    return counts, missing


def _included(sets: ShortIdSets, refs: list) -> tuple[dict[str, set[str]], bool]:
    """name -> the ids of the referenced sets (recursively) that define it."""
    out: dict[str, set[str]] = {}
    seen: set[str] = set()
    missing = False
    stack = [str(r) for r in refs]
    while stack:
        set_id = stack.pop()
        if set_id in seen:
            continue
        seen.add(set_id)
        found = sets._sets.get(set_id)
        if found is None:
            missing = True
            continue
        for name in found.names:
            out.setdefault(name, set()).add(set_id)
        stack.extend(found.refs)
    return out, missing


def check_short_identifier_definitions(document: Any, out: list[ValidationIssue],
                                       context: dict | None = None) -> None:
    sets: ShortIdSets = (context or {}).get("shortids") or ShortIdSets()

    def error(path: str, message: str, rule: str = _RULE, spec: str = _SPEC) -> None:
        out.append(ValidationIssue(severity=Severity.ERROR, message=message, path=path,
                                   rule_id=f"acal:{rule}", spec_ref=spec))

    for path, obj in _document_sets(document):
        refs = obj.get("ShortIdSetReference") or []
        refs = refs if isinstance(refs, list) else []
        included, missing = _included(sets, refs)
        # 7.2: the referenced sets' identifiers "are included in this set"; 7.3: a name "MUST
        # NOT be the same as the name of any other short identifier in the same short
        # identifier set". Two referenced sets defining one name put two of it in this set.
        for name, defining in sorted(included.items()):
            if len(defining) > 1:
                error(path, f"The short identifier set {obj.get('Id')!r} includes the name "
                            f"{name!r} from more than one referenced set "
                            f"({', '.join(sorted(defining))}).")
        entries = [e for e in (obj.get("ShortId") or []) if isinstance(e, dict)]
        names = [e.get("Name") for e in entries]
        for i, entry in enumerate(entries):
            name, value = entry.get("Name"), entry.get("Value")
            where = f"{path}.ShortId[{i}]"
            if name in included:
                error(where, f"The short identifier {name!r} repeats a name defined in a "
                             f"referenced set ({', '.join(sorted(included[name]))}).")
            if not isinstance(value, str):
                continue
            if not _VALUE_FORM.fullmatch(value):
                error(f"{where}.Value", f"The Value {value!r} of short identifier {name!r} has "
                                        "characters a URI does not allow, or curly brackets "
                                        "that do not enclose a short identifier name.")
            for ref in BRACED_NAME.findall(value):
                if ref == name:
                    error(f"{where}.Value", f"Short identifier {name!r} references itself.")
                elif ref in names[:i] or ref in included:
                    continue
                elif ref in names[i + 1:]:
                    error(f"{where}.Value", f"Short identifier {name!r} references {ref!r}, which "
                                            "is defined after it in the same set; a referenced "
                                            "short identifier must precede it.")
                elif not missing:
                    error(f"{where}.Value", f"Short identifier {name!r} references {ref!r}, which "
                                            "is defined neither before it in this set nor in a "
                                            "set this set references.")

    # 7.4, 7.14: a Policy or SharedVariableDefinition "SHALL NOT directly or indirectly
    # reference any short identifier set more than once".
    def walk(node: Any, path: str, key: str | None) -> None:
        if isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]", key)
            return
        if not isinstance(node, dict):
            return
        if key in ("Policy", "SharedVariableDefinition"):
            refs = node.get("ShortIdSetReference")
            if isinstance(refs, list) and refs:
                counts, _ = _reached(sets, refs)
                for set_id, n in sorted(counts.items()):
                    if n > 1:
                        error(f"{path}.ShortIdSetReference",
                              f"The {key} reaches the short identifier set {set_id!r} more than "
                              "once through its references.", _REACH_RULE, "ACAL §7.4, §7.14")
        for k, v in node.items():
            if k == "Content":
                continue
            walk(v, f"{path}.{k}" if path else k, k)

    walk(document, "", None)
