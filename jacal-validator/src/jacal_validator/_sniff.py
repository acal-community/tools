"""Which ACAL serialization a file holds, decided by its content (extension breaks a tie).

Kept identical in yacal-validator, jacal-validator and xacml-validator, so that each refuses a
document meant for another the same way; it belongs in the shared model package once that
exists. acal-validate makes the same decision through acal-core.
"""
from __future__ import annotations

from pathlib import Path

_BOM = b"\xef\xbb\xbf"

# The serialization's display name and the command that validates it.
SERIALIZATIONS = {
    "yacal": ("YACAL (YAML)", "yacal-validate"),
    "jacal": ("JACAL (JSON)", "jacal-validate"),
    "xacml": ("XACML 4.0 (XML)", "xacml-validate"),
}


def sniff(path: Path) -> str | None:
    """"xacml", "jacal" or "yacal" for *path*; None for an empty or unreadable file.

    Content first: '<' opens XML, '{' or '[' opens JSON, anything else is YAML. YAML is a
    superset of JSON and YACAL may be written in JSON-compatible syntax, so a .yaml or .yml
    file that opens with '{' is YACAL.
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(256)
    except OSError:
        return None
    head = head.lstrip(_BOM).lstrip()
    if not head:
        return None
    first = head[:1]
    if first == b"<":
        return "xacml"
    if first in (b"{", b"["):
        return "yacal" if path.suffix.lower() in (".yaml", ".yml") else "jacal"
    return "yacal"


def refusal(path: Path, found: str, own: str) -> str:
    """The message for a document that belongs to another validator."""
    found_name, command = SERIALIZATIONS[found]
    own_name, _ = SERIALIZATIONS[own]
    return (
        f"error: '{path.name}' holds {found_name}, judged by its content. This tool validates "
        f"{own_name} policies. Use {command}, or acal-validate for any serialization."
    )
