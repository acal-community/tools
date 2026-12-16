import warnings
from pathlib import Path

from ..languages import EXT_TO_FORMAT, READ_FORMATS, detect_dialect
from ..report import CONTENT, LOSSY, ContentChangeWarning, ConversionReport
from ._attribute_ids import DEFAULT_ATTRIBUTE_ID_BASE, qualify_attribute_ids
from ._policy_ids import DEFAULT_POLICY_ID_BASE, qualify_policy_ids
from ._shared_ids import DEFAULT_CATEGORY_BASE, DEFAULT_NOTICE_ID_BASE, qualify_shared_ids

# Re-export language-specific errors so callers can catch them by name.
from .xacml import XACMLUnsupportedFeatureError as XACMLUnsupportedFeatureError  # noqa: E402
from .xacml import XACML4ConformanceError as XACML4ConformanceError  # noqa: E402
from .alfa import ALFAUnsupportedFeatureError as ALFAUnsupportedFeatureError  # noqa: E402
from .alfa import ALFANoPolicyError as ALFANoPolicyError  # noqa: E402
from .cedar import (  # noqa: E402
    CedarSyntaxError as CedarSyntaxError,
    CedarUnsupportedFeatureError as CedarUnsupportedFeatureError,
)

# UTF-8 BOM that some editors prepend; strip before inspecting the first byte.
_UTF8_BOM = b"\xef\xbb\xbf"


def detect_format_from_bytes(chunk: bytes) -> str | None:
    """Detect ACAL format from raw bytes (e.g. an HTTP request body).

    Detection order:
      '<'  → XACML  (XML declaration or root element)
      '{'  → JACAL  (JSON object)
      ALFA keyword heuristic → ALFA
      else → YACAL  (YAML: bare key, comment '#', or document marker '---')

    ALFA detection reads up to 256 bytes, strips C-style comments, and checks
    whether the first keyword token is 'namespace' or 'import' followed by
    something other than ':' (which would indicate a YAML key).

    Returns None only if chunk is empty after stripping BOM and whitespace.
    """
    stripped = chunk.lstrip(_UTF8_BOM).lstrip()
    if not stripped:
        return None
    first = chr(stripped[0])
    if first == "<":
        return "xacml"
    if first == "{":
        return "jacal"
    # Cedar opens with permit / forbid / @annotation — none of which collide with YACAL's
    # capitalized root keys or ALFA's namespace/import.
    from .cedar import looks_like_cedar
    if looks_like_cedar(chunk[:256]):
        return "cedar"
    # ALFA check — use the longer chunk (up to 256 bytes) for comment stripping.
    from .alfa import _looks_like_alfa
    if _looks_like_alfa(chunk[:256]):
        return "alfa"
    return "yacal"


def detect_format(path: str) -> str | None:
    """Detect format by inspecting file content, falling back to extension.

    YACAL is the content sniffer's fallback, not a positive signal: anything that is not
    XML, JSON, Cedar or ALFA in its first 256 bytes reads as YAML. So when the sniffer says
    YACAL and the extension names another readable language, the extension wins. A Cedar
    file whose leading comment runs past the sniffed bytes is still Cedar
    (→ content-sniff-first-detection: the extension breaks the tie when the content gives
    no clear signal).
    """
    by_extension = EXT_TO_FORMAT.get(Path(path).suffix.lower())
    try:
        with open(path, "rb") as fh:
            raw = fh.read(256)
        result = detect_format_from_bytes(raw)
        if result is not None:
            if result == "yacal" and by_extension not in (None, "yacal"):
                return by_extension
            return result
    except OSError:
        pass
    return by_extension


def load(
    path: str,
    fmt: str,
    strict: bool = False,
    include: tuple[str, ...] = (),
    debug: bool = False,
    fail_closed: bool = False,
    id_base: str = DEFAULT_ATTRIBUTE_ID_BASE,
    full_uris: bool = False,
    policy_id_base: str = DEFAULT_POLICY_ID_BASE,
    category_base: str = DEFAULT_CATEGORY_BASE,
    notice_id_base: str = DEFAULT_NOTICE_ID_BASE,
    accept_semantic_changes: bool = False,
) -> dict:
    doc = _load_source(
        path, fmt, strict=strict, include=include, debug=debug, fail_closed=fail_closed,
        accept_semantic_changes=accept_semantic_changes,
    )
    doc, _, _, _ = _qualify(
        doc, path, fmt, strict=strict, id_base=id_base, full_uris=full_uris,
        policy_id_base=policy_id_base, category_base=category_base,
        notice_id_base=notice_id_base,
    )
    return doc


# Spokes whose attribute ids may not be valid identifier URIs, and how a rewrite is reported:
# True means the source author chose the id (and requests sent it), so the rewrite is a loss;
# False means the reader made the id up, so it is not.
_QUALIFIED_SPOKES = {"cedar": False, "alfa": True,
                     "xacml-1.x": True, "xacml-2.0": True, "xacml-3.0": True}

# Spokes whose policies have names, not URIs, so the reader makes the PolicyId up: qualifying
# it is not a loss.
_POLICY_NAMED_SPOKES = frozenset({"alfa"})
# Spokes whose author chose the PolicyId, possibly a relative one (XACML typed it xs:anyURI):
# qualifying it is reported, and refused under --strict. No request carries a policy id, so it
# changes no decision; what changes is how other documents and responses name the policy.
_POLICY_ID_SPOKES = frozenset({"xacml-1.x", "xacml-2.0", "xacml-3.0"})


def _qualify(
    doc: dict, path: str, fmt: str, *, strict: bool, id_base: str, full_uris: bool,
    policy_id_base: str = DEFAULT_POLICY_ID_BASE,
    category_base: str = DEFAULT_CATEGORY_BASE,
    notice_id_base: str = DEFAULT_NOTICE_ID_BASE,
) -> tuple[dict, dict[str, str], dict[str, str], dict[str, dict[str, str]]]:
    """Give a spoke's invalid attribute ids, and its made-up policy ids, a base.

    Returns the document, the attribute id mapping and the policy id mapping. Policy ids are
    qualified for spokes whose policies have names, not ids (see _policy_ids); that is never a
    loss, since the reader made the id up. A relative XACML 2.0/3.0 policy id is qualified the
    same way and reported, since its author chose it.

    Where the source author chose the id (ALFA, XACML 2.0/3.0), requests sent it, so each
    rewrite is reported as a loss and refused under --strict. Cedar has no attribute ids to
    lose: the reader made the id up, so the mapping is returned (for the conversion report)
    but not reported as a loss. Hub input (XACML 4.0, YACAL, JACAL) is never rewritten.
    """
    key = fmt
    if fmt == "xacml":
        try:
            key = detect_dialect(path, fmt)
        except (ValueError, OSError):
            return doc, {}, {}, {}
    if key not in _QUALIFIED_SPOKES:
        return doc, {}, {}, {}
    policy_mapping: dict[str, str] = {}
    if key in _POLICY_NAMED_SPOKES or key in _POLICY_ID_SPOKES:
        doc, policy_mapping = qualify_policy_ids(doc, base=policy_id_base)
    if key in _POLICY_ID_SPOKES:
        for source, uri in policy_mapping.items():
            msg = (
                f"XACML policy id {source!r} is not a valid absolute URI; it was qualified as "
                f"{uri!r}, and every reference to it with it. A policy converted separately "
                "with the same --policy-id-base gets the same id, so references between files "
                "still resolve."
            )
            if strict:
                raise XACMLUnsupportedFeatureError(msg)
            warnings.warn(msg, ContentChangeWarning, stacklevel=3)
    shared: dict[str, dict[str, str]] = {}
    if key in _POLICY_ID_SPOKES:
        doc, shared = qualify_shared_ids(doc, category_base=category_base,
                                         notice_id_base=notice_id_base)
        what = {"Issuer": "Issuer", "Category": "category", "NoticeId": "notice id"}
        why = {
            "Issuer": "ACAL types Issuer as an XML Name; XACML allowed any string",
            "Category": "ACAL identifiers are absolute URIs; XACML allowed a relative one",
            "NoticeId": "ACAL identifiers are absolute URIs; XACML allowed a relative one",
        }
        for kind, rewrites in shared.items():
            for source, new in rewrites.items():
                msg = (f"XACML {what[kind]} {source!r} was written as {new!r} ({why[kind]}). "
                       "Requests, and the PEP, must use the new value.")
                if strict:
                    raise XACMLUnsupportedFeatureError(msg)
                warnings.warn(msg, ContentChangeWarning, stacklevel=3)
    doc, mapping = qualify_attribute_ids(doc, base=id_base, full_uris=full_uris)
    if _QUALIFIED_SPOKES[key]:
        error = XACMLUnsupportedFeatureError if fmt == "xacml" else ALFAUnsupportedFeatureError
        language = "XACML" if fmt == "xacml" else "ALFA"
        for source, uri in mapping.items():
            msg = (
                f"{language} attribute id {source!r} is not a valid absolute URI; it was "
                f"qualified as {uri!r}. Requests for the converted policy must send the new id."
            )
            if strict:
                raise error(msg)
            warnings.warn(msg, ContentChangeWarning, stacklevel=3)
    return doc, mapping, policy_mapping, shared


def _load_source(
    path: str,
    fmt: str,
    strict: bool = False,
    include: tuple[str, ...] = (),
    debug: bool = False,
    fail_closed: bool = False,
    accept_semantic_changes: bool = False,
) -> dict:
    if fmt not in READ_FORMATS:
        raise ValueError(
            f"Unknown input format: {fmt!r}. Expected one of: {sorted(READ_FORMATS)}"
        )
    if fmt == "xacml":
        from . import xacml
        return xacml.load(path, strict=strict, accept_semantic_changes=accept_semantic_changes)
    if fmt == "yacal":
        from . import yacal
        return yacal.load(path)
    if fmt == "alfa":
        from . import alfa
        return alfa.load(path, strict=strict, include=include, debug=debug, fail_closed=fail_closed)
    if fmt == "cedar":
        from . import cedar
        return cedar.load(path, strict=strict, fail_closed=fail_closed)
    from . import jacal
    return jacal.load(path)


def load_with_report(
    path: str,
    fmt: str,
    strict: bool = False,
    include: tuple[str, ...] = (),
    debug: bool = False,
    fail_closed: bool = False,
    id_base: str = DEFAULT_ATTRIBUTE_ID_BASE,
    full_uris: bool = False,
    policy_id_base: str = DEFAULT_POLICY_ID_BASE,
    category_base: str = DEFAULT_CATEGORY_BASE,
    notice_id_base: str = DEFAULT_NOTICE_ID_BASE,
    accept_semantic_changes: bool = False,
) -> tuple[dict, ConversionReport]:
    """Load a policy and report what the reader had to compromise on.

    Same contract as `load`, but the fidelity warnings the reader would have
    printed to stderr are returned as structured notes instead. Warnings that
    are not about conversion fidelity are re-emitted so nothing is swallowed.
    """
    try:
        dialect = detect_dialect(path, fmt)
    except (ValueError, OSError):
        dialect = None
    report = ConversionReport(source_format=fmt, source_dialect=dialect, strict=strict)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            doc = _read_and_qualify(
                path, fmt, report, strict=strict, include=include, debug=debug,
                fail_closed=fail_closed, id_base=id_base, full_uris=full_uris,
                policy_id_base=policy_id_base, category_base=category_base,
                notice_id_base=notice_id_base, accept_semantic_changes=accept_semantic_changes,
            )
    except Exception as exc:
        # The conversion failed partway: what it noted before failing must not vanish with it.
        # The notes travel on the exception, for the caller to show beside the refusal; any
        # other warning is re-emitted.
        exc.conversion_notes = [str(e.message) for e in caught  # type: ignore[attr-defined]
                                if issubclass(e.category, UserWarning)]
        for entry in caught:
            if not issubclass(entry.category, UserWarning):
                warnings.warn_explicit(entry.message, entry.category, entry.filename,
                                       entry.lineno)
        raise

    for entry in caught:
        if issubclass(entry.category, ContentChangeWarning):
            report.add(CONTENT, str(entry.message))
            change = entry.message
            if getattr(change, "kind", None):
                report.content.append((change.kind, change.old, change.new))
        elif issubclass(entry.category, UserWarning):
            report.add(LOSSY, str(entry.message))
        else:
            warnings.warn_explicit(
                entry.message, entry.category, entry.filename, entry.lineno
            )

    return doc, report


def _read_and_qualify(
    path: str, fmt: str, report: ConversionReport, *, strict: bool, include: tuple[str, ...],
    debug: bool, fail_closed: bool, id_base: str, full_uris: bool, policy_id_base: str,
    category_base: str, notice_id_base: str, accept_semantic_changes: bool = False,
) -> dict:
    """Read the source and give its identifiers ACAL forms, filling in *report*'s mappings."""
    if fmt == "alfa":
        # ALFA is the one reader that consumes declarations the document cannot hold.
        # Collecting them needs a wider return type, so it gets its own entry point
        # rather than distorting `load` for every other format.
        from . import alfa
        doc, report.source_symbols = alfa.load_with_symbols(
            path, strict=strict, include=include, debug=debug, fail_closed=fail_closed
        )
    else:
        doc = _load_source(
            path, fmt, strict=strict, include=include, debug=debug, fail_closed=fail_closed,
            accept_semantic_changes=accept_semantic_changes,
        )
    doc, report.attribute_ids, report.policy_ids, shared = _qualify(
        doc, path, fmt, strict=strict, id_base=id_base, full_uris=full_uris,
        policy_id_base=policy_id_base, category_base=category_base,
        notice_id_base=notice_id_base,
    )
    report.issuers = shared.get("Issuer", {})
    report.category_ids = shared.get("Category", {})
    report.notice_ids = shared.get("NoticeId", {})
    return doc
