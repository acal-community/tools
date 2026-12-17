"""Which ACAL serialization a file is written in, decided by its content.

Content first, extension only to break a tie (→ content-sniff-first-detection in the diary):
a `.json` file that holds XACML 4.0 is validated as XACML 4.0, not refused as JSON.
"""
from __future__ import annotations

from pathlib import Path

from acal_core.languages import EXT_TO_FORMAT, LANGUAGES, available
from acal_core.readers import detect_format_from_bytes

SERIALIZATIONS = ("yacal", "jacal", "xacml")

# Languages acal-core can recognise that are not ACAL serializations: the registry's optional
# importers that are present, by their short names (ALFA, Cedar).
_FOREIGN = {lang.name: lang.label.split(" (")[0] for lang in LANGUAGES
            if lang.name not in SERIALIZATIONS and available(lang.name)}


_BOM = b"\xef\xbb\xbf"


def _skip_c_comments(head: bytes) -> bytes:
    while head.startswith((b"//", b"/*")):
        if head.startswith(b"//"):
            _, _, head = head.partition(b"\n")
        else:
            _, found, head = head.partition(b"*/")
            if not found:
                return b"{"
        head = head.lstrip()
    return head


class DetectionError(ValueError):
    """The file is not one of the ACAL serializations this tool validates."""


def detect(path: Path) -> str:
    """Return "yacal", "jacal" or "xacml" for *path*, or raise DetectionError."""
    with open(path, "rb") as fh:
        head = fh.read(256)
    found = detect_format_from_bytes(head)
    # JSON written with leading // or /* */ comments (which YAML never uses) is still JSON:
    # the JSON validator reports the comments. acal-core's detection reads it as YAML.
    if found == "yacal" and _skip_c_comments(head.lstrip(_BOM).lstrip()).startswith((b"{", b"[")):
        found = "jacal"
    # YAML is only the sniffer's fallback: a .cedar or .alfa file whose leading comment runs
    # past the sniffed bytes is still that language.
    if found == "yacal":
        by_extension = EXT_TO_FORMAT.get(path.suffix.lower())
        if by_extension in _FOREIGN:
            found = by_extension
    if found is None:
        raise DetectionError(f"'{path.name}' is empty.")
    if found in _FOREIGN:
        raise DetectionError(
            f"'{path.name}' looks like {_FOREIGN[found]}, not an ACAL serialization. "
            "Convert it with acal-convert, then validate the YACAL or JACAL it produces."
        )
    # YAML is a superset of JSON, and a YACAL document may be written in JSON-compatible
    # syntax: a .yaml/.yml file that opens with '{' is YACAL.
    if found == "jacal" and path.suffix.lower() in (".yaml", ".yml"):
        return "yacal"
    if found not in SERIALIZATIONS:
        raise DetectionError(f"'{path.name}' is not a YACAL, JACAL or XACML 4.0 document.")
    return found
