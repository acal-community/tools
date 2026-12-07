"""ACAL local identifiers, and the one rewrite every reader uses to produce them.

A rule `Id` or a `VariableId` is a LocalIdentifierType: letter-led after optional underscores,
runs of letters, digits and underscores joined by `-` or `.`. Source languages are looser
(XACML 2.0/3.0 RuleIds are often URNs; a Cedar @id is free text), so a reader has to rewrite
some identifiers. Every reader does it the same way, so the same source id always becomes the
same ACAL id whichever language it came from.
"""
from __future__ import annotations

import re

LOCAL_ID_RE = re.compile(r"^_*[A-Za-z][A-Za-z_0-9]*([-.]_*[A-Za-z_0-9]*)*$")
_ILLEGAL_RE = re.compile(r"[^A-Za-z0-9_.-]")


def to_local_id(raw: str) -> str:
    """`raw` unchanged if it is already a local identifier, else its rewrite.

    Each forbidden character becomes `.`, so `urn:example:rules:permit` reads
    `urn.example.rules.permit`. If the result does not begin with a letter (after any
    underscores) it is prefixed with `id.`. The result is always legal: after the
    substitution only letters, digits, `_`, `-` and `.` remain, and the pattern accepts any
    run of those once it begins with a letter.
    """
    if LOCAL_ID_RE.match(raw):
        return raw
    rewritten = _ILLEGAL_RE.sub(".", raw)
    if not LOCAL_ID_RE.match(rewritten):
        rewritten = "id." + rewritten
    return rewritten
