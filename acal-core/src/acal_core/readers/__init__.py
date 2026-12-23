import warnings
from pathlib import Path

import importlib
import inspect

from ..languages import EXT_TO_FORMAT, LANGUAGES, READ_FORMATS, available, detect_dialect, get, get_dialect
from ..report import CONTENT, LOSSY, ContentChangeWarning, ConversionReport
from ._attribute_ids import DEFAULT_ATTRIBUTE_ID_BASE, qualify_attribute_ids
from ._policy_ids import DEFAULT_POLICY_ID_BASE, qualify_policy_ids
from ._shared_ids import DEFAULT_CATEGORY_BASE, DEFAULT_NOTICE_ID_BASE, qualify_shared_ids

# Re-export language-specific errors so callers can catch them by name.
from .xacml import XACMLUnsupportedFeatureError as XACMLUnsupportedFeatureError  # noqa: E402
from .xacml import XACML4ConformanceError as XACML4ConformanceError  # noqa: E402

# The optional importers' errors are re-exported lazily, so that nothing here imports an
# optional importer: the core reads XACML and ACAL with those modules absent.
_OPTIONAL_ERRORS = {
    "ALFAUnsupportedFeatureError": "alfa", "ALFANoPolicyError": "alfa",
    "CedarSyntaxError": "cedar", "CedarUnsupportedFeatureError": "cedar",
}


def __getattr__(name: str):
    module = _OPTIONAL_ERRORS.get(name)
    if module is None or not available(module):
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(f"{__name__}.{module}"), name)


def _reader(language: str):
    """The reader module for a language, imported when first needed."""
    return importlib.import_module(f"{__name__}.{get(language).reader}")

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
    # A language told apart by content beyond XML/JSON/YAML says so through its registered
    # sniffer (Cedar opens with permit / forbid / @annotation, ALFA with namespace / import;
    # none collides with YACAL's capitalized root keys). Only present readers are asked.
    for lang in LANGUAGES:
        if lang.sniff and available(lang.name):
            if getattr(_reader(lang.name), lang.sniff)(chunk[:256]):
                return lang.name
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
    try:
        dialect = get_dialect(detect_dialect(path, fmt))
    except (ValueError, OSError):
        return doc, {}, {}, {}
    if dialect.attribute_ids is None:
        return doc, {}, {}, {}
    policy_mapping: dict[str, str] = {}
    if dialect.policy_ids is not None:
        doc, policy_mapping = qualify_policy_ids(doc, base=policy_id_base)
    if dialect.policy_ids == "authored":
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
    if dialect.shared_ids:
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
    if dialect.attribute_ids == "authored":
        error = _reader(fmt).UnsupportedFeatureError
        language = get(fmt).label.split(" (")[0]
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
        return _checked_content(yacal.load(path), "yacal")
    if fmt == "jacal":
        from . import jacal
        return _checked_content(jacal.load(path), "jacal")
    # An optional importer: passed the options its load() takes.
    load_fn = _reader(fmt).load
    options = {"strict": strict, "include": include, "debug": debug, "fail_closed": fail_closed}
    accepted = inspect.signature(load_fn).parameters
    return load_fn(path, **{k: v for k, v in options.items() if k in accepted})


class InvalidContentError(ValueError):
    """A Content object whose Body ACAL Core 7.36 does not allow: a JSON document that repeats a
    name, a YAML document that repeats a key, Base64 data that is not UTF-8, and the like."""


def _checked_content(doc: dict, fmt: str) -> dict:
    """*doc*, once every Content in it holds a Body that ACAL Core 7.36 allows in *fmt*: the
    check the validators make (acal_rules.content_rules), so that what a validator rejects is
    never converted. The XACML 4.0 reader makes the same check as it reads each Content."""
    from acal_rules.content_rules import check_content_bodies
    from ..content import NativeYaml
    issues: list = []
    check_content_bodies(_native_yaml_as_mapping(doc, NativeYaml), issues, {"serialization": fmt})
    if issues:
        raise InvalidContentError("; ".join(f"{i.path}: {i.message.rstrip('.')}" for i in issues)
                                  + " (ACAL Core 7.36).")
    return doc


def _native_yaml_as_mapping(node, native):
    """*node* with each native YAML Body (kept as text, and checked by the YACAL reader) shown to
    the content check as the mapping it is."""
    if isinstance(node, dict):
        return {k: ({} if k == "Body" and isinstance(v, native) else _native_yaml_as_mapping(v, native))
                for k, v in node.items()}
    if isinstance(node, list):
        return [_native_yaml_as_mapping(v, native) for v in node]
    return node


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
    reader = _reader(fmt) if get(fmt).optional else None
    if reader is not None and hasattr(reader, "load_with_symbols"):
        # An importer that consumes declarations the document cannot hold (ALFA) returns them
        # through its own entry point, rather than distorting `load` for every other format.
        doc, report.source_symbols = reader.load_with_symbols(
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
