"""ACAL Core: readers and writers for ACAL policy formats.

Languages are registered once in `languages.py`; everything else derives its
format list from there.
"""

__version__ = "0.4.0.dev0"

from .languages import (
    DIALECTS,
    LANGUAGES,
    READ_FORMATS,
    WRITE_FORMATS,
    Dialect,
    Language,
    capabilities,
    detect_dialect,
    unexportable_features,
)
from .features import export_gaps, used_features
from .readers import detect_format, detect_format_from_bytes, load, load_with_report
from .report import ConversionNote, ConversionReport
from .writers import write, write_to_string


def convert(
    path: str,
    *,
    from_fmt: str | None = None,
    to_fmt: str,
    strict: bool = False,
    id_base: str | None = None,
    full_uris: bool = False,
    policy_id_base: str | None = None,
    accept_semantic_changes: bool = False,
) -> str:
    """Convert a policy file and return the serialized output as a string.

    Args:
        path: Path to the input file.
        from_fmt: Input format. Auto-detected if None. See `READ_FORMATS`.
        to_fmt: Output format. See `WRITE_FORMATS`.
        strict: If True, treat non-semantic deprecations as errors.
        id_base: Base URI for attribute ids a spoke cannot supply (Cedar, ALFA). None means
            the project default.
        full_uris: Write those ids out in full instead of as `{attr}<name>`.
        policy_id_base: Base URI for policy ids a spoke names rather than identifies (ALFA).
            None means the project default.
        accept_semantic_changes: Convert XACML constructs whose results differ in normal
            evaluation (reported), instead of refusing them.

    Returns:
        Serialized policy document as a string.
    """
    fmt = from_fmt or detect_format(path)
    if fmt is None:
        raise ValueError(
            "Cannot determine input format from file extension. "
            f"Use from_fmt= to specify one of: {sorted(READ_FORMATS)}."
        )
    kwargs = {"id_base": id_base} if id_base else {}
    if policy_id_base:
        kwargs["policy_id_base"] = policy_id_base
    data = load(path, fmt, strict=strict, full_uris=full_uris,
                accept_semantic_changes=accept_semantic_changes, **kwargs)
    # The source representation decides what an omitted MediaType meant (ACAL Core 7.36).
    return write_to_string(data, to_fmt, source=fmt if fmt in ("jacal", "yacal", "xacml") else None)
