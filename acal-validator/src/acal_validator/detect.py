"""Which ACAL serialization a file is written in, decided by its content.

Content first, extension only to break a tie (→ content-sniff-first-detection in the diary):
a `.json` file that holds XACML 4.0 is validated as XACML 4.0, not refused as JSON.
"""
from __future__ import annotations

from pathlib import Path

from acal_core.readers import detect_format_from_bytes

SERIALIZATIONS = ("yacal", "jacal", "xacml")

# Languages acal-core can recognise that are not ACAL serializations.
_FOREIGN = {"cedar": "Cedar", "alfa": "ALFA"}


class DetectionError(ValueError):
    """The file is not one of the ACAL serializations this tool validates."""


def detect(path: Path) -> str:
    """Return "yacal", "jacal" or "xacml" for *path*, or raise DetectionError."""
    with open(path, "rb") as fh:
        head = fh.read(256)
    found = detect_format_from_bytes(head)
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
