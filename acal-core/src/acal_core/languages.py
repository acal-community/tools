"""Central registry of every policy language and dialect ACAL knows about.

ACAL 1.0 is a hub, not a dialect of XACML. The hub has three serializations of the same
neutral model — XACML 4.0 (XML), YACAL (YAML), and JACAL (JSON) — and every other policy
language is a spoke that imports into it: XACML 1.0 to 3.0, and, as optional importers outside
the XACML family, ALFA and Cedar.

Two tables, because a *format* and a *dialect* are different things:

``LANGUAGES``  what a file is encoded as. Drives extension mapping, reader/writer dispatch,
               and the ``--from`` / ``--to`` choices in acal-convert and acal-explain. Users
               say ``--from xacml``; they should not have to know which XACML they have.

``DIALECTS``   what a document actually *is*, resolved at load time. One format can carry
               several dialects: an .xml file may be XACML 2.0, 3.0, or 4.0, and those differ
               enormously — 4.0 is the hub itself and expresses all of ACAL, while 3.0 has no
               cross-policy variable sharing at all. Capability matrices therefore hang off
               dialects, not languages. Hanging them off languages produced a matrix asserting
               XACML "cannot express SharedVariableDefinition", which is false for 4.0.

Registering here is the only step needed to make a language visible everywhere; nothing
downstream keeps its own format list.

An optional importer (``optional=True``) is self-contained, and the core never imports it: its
reader module (``readers/<name>.py``, and any private module it loads, such as
``readers/_alfa_parser.py``), the extra holding its parser, its capability matrix, its fixtures and tests
(``tests/fixtures/<name>/``, ``tests/test_<name>*.py``), and its two entries here. The test
``test_optional_importers_are_separable`` checks that XACML and ACAL work with every optional
importer's module absent.
"""
from __future__ import annotations

import functools
import sys
from dataclasses import dataclass
from pathlib import Path

# Capability matrices live outside the package, next to the docs they formalize.
CAPABILITIES_DIR = Path(__file__).resolve().parents[2] / "capabilities"


@dataclass(frozen=True)
class Language:
    """A serialization format — what a file is encoded as."""

    name: str
    label: str
    extensions: tuple[str, ...]
    can_read: bool
    can_write: bool
    # The module under acal_core.readers that reads it.
    reader: str = ""
    # For a language told apart by content beyond XML/JSON/YAML: the reader module's function
    # that says whether the first bytes of a file look like this language.
    sniff: str | None = None
    # An optional importer: a language outside the XACML family and ACAL, read by a
    # self-contained module the core never needs. Present only if its module is.
    optional: bool = False
    # Loader options an optional importer takes beyond the core's ("include", "debug",
    # "fail_closed"). The CLIs offer an option only while a present importer takes it.
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class Dialect:
    """A source model — what a document actually is, resolved at load time."""

    id: str
    language: str
    label: str
    # True for the three serializations of ACAL 1.0 itself. A native dialect expresses the
    # whole model by construction, so it has no capability matrix: there is nothing it
    # cannot say. Foreign dialects are import-only and must declare their gaps.
    native: bool
    # Matrix filename under acal-core/capabilities/. Required for foreign dialects,
    # meaningless for native ones.
    capabilities: str | None = None
    # How a converted document's identifiers are given ACAL forms (readers/__init__.py):
    #   attribute_ids: "authored" (the source author chose them and requests send them, so a
    #     rewrite is reported, and refused under --strict), "invented" (the reader made them
    #     up: the mapping is kept, not reported as a loss), or None (never rewritten);
    #   policy_ids: the same, for policy ids;
    #   shared_ids: issuers, categories and notice ids are rewritten as content changes.
    attribute_ids: str | None = None
    policy_ids: str | None = None
    shared_ids: bool = False


LANGUAGES: tuple[Language, ...] = (
    # Reads XACML 1.0/1.1, 2.0, 3.0 and 4.0; writes XACML 4.0 only, the hub's XML serialization.
    # The earlier versions are spokes, never written.
    Language("xacml", "XACML (reads 1.x, 2.0, 3.0, 4.0; writes 4.0)", (".xml",), can_read=True, can_write=True,
             reader="xacml"),
    Language("yacal", "YACAL (YAML)", (".yaml", ".yml"), can_read=True, can_write=True, reader="yacal"),
    Language("jacal", "JACAL (JSON)", (".json",), can_read=True, can_write=True, reader="jacal"),
    # --- Optional importers: languages outside the XACML family and ACAL ---
    Language("alfa", "ALFA (Axiomatics PDP 7.x dialect)", (".alfa",), can_read=True, can_write=False,
             reader="alfa", sniff="_looks_like_alfa", optional=True,
             options=("include", "debug", "fail_closed")),
    Language("cedar", "Cedar (AWS)", (".cedar",), can_read=True, can_write=False,
             reader="cedar", sniff="looks_like_cedar", optional=True, options=("fail_closed",)),
)

DIALECTS: tuple[Dialect, ...] = (
    # --- The hub: ACAL 1.0, in its three serializations ---
    Dialect("xacml-4.0", "xacml", "XACML 4.0 (the XML serialization of ACAL 1.0)", native=True),
    Dialect("yacal-1.0", "yacal", "YACAL 1.0 (YAML)", native=True),
    Dialect("jacal-1.0", "jacal", "JACAL 1.0 (JSON)", native=True),

    # --- Spokes: foreign dialects, import-only ---
    Dialect("xacml-1.x", "xacml", "XACML 1.0 and 1.1", native=False, capabilities="xacml-1.x.yaml",
            attribute_ids="authored", policy_ids="authored", shared_ids=True),
    Dialect("xacml-2.0", "xacml", "XACML 2.0", native=False, capabilities="xacml-2.0.yaml",
            attribute_ids="authored", policy_ids="authored", shared_ids=True),
    Dialect("xacml-3.0", "xacml", "XACML 3.0", native=False, capabilities="xacml-3.0.yaml",
            attribute_ids="authored", policy_ids="authored", shared_ids=True),
    # Optional importers (their languages above).
    Dialect("alfa", "alfa", "ALFA (Axiomatics PDP 7.x)", native=False, capabilities="alfa.yaml",
            attribute_ids="authored", policy_ids="invented"),
    Dialect("cedar", "cedar", "Cedar (AWS)", native=False, capabilities="cedar.yaml",
            attribute_ids="invented"),
)

_BY_NAME: dict[str, Language] = {lang.name: lang for lang in LANGUAGES}
_BY_DIALECT: dict[str, Dialect] = {d.id: d for d in DIALECTS}


_READERS_DIR = Path(__file__).resolve().parent / "readers"


def _present(lang: Language) -> bool:
    """Whether a language's reader module is there, found without importing anything.

    (Importing would be circular: the readers package imports this registry.) A module set to
    None in sys.modules, as the separability test does, counts as absent.
    """
    if not lang.optional:
        return True
    module = f"acal_core.readers.{lang.reader}"
    if module in sys.modules and sys.modules[module] is None:
        return False
    return (_READERS_DIR / f"{lang.reader}.py").is_file()


def available(name: str) -> bool:
    """Whether a language is known and its reader is present."""
    lang = _BY_NAME.get(name)
    return lang is not None and _present(lang)


def importer_options() -> frozenset[str]:
    """The loader options some present optional importer takes."""
    return frozenset(o for lang in LANGUAGES if lang.optional and _present(lang) for o in lang.options)


def takes_option(name: str, option: str) -> bool:
    """Whether the reader for language *name* takes loader option *option*."""
    lang = _BY_NAME.get(name)
    return lang is not None and option in lang.options


READ_FORMATS: tuple[str, ...] = tuple(l.name for l in LANGUAGES if l.can_read and _present(l))
WRITE_FORMATS: tuple[str, ...] = tuple(l.name for l in LANGUAGES if l.can_write)

EXT_TO_FORMAT: dict[str, str] = {
    ext: lang.name for lang in LANGUAGES if _present(lang) for ext in lang.extensions
}


def get(name: str) -> Language:
    try:
        return _BY_NAME[name]
    except KeyError:
        raise ValueError(
            f"Unknown language: {name!r}. Known languages: {sorted(_BY_NAME)}"
        ) from None


def label(name: str) -> str:
    lang = _BY_NAME.get(name)
    return lang.label if lang else name


def get_dialect(dialect_id: str) -> Dialect:
    try:
        return _BY_DIALECT[dialect_id]
    except KeyError:
        raise ValueError(
            f"Unknown dialect: {dialect_id!r}. Known dialects: {sorted(_BY_DIALECT)}"
        ) from None


def dialects_of(language: str) -> tuple[Dialect, ...]:
    return tuple(d for d in DIALECTS if d.language == language)


def detect_dialect(path: str, fmt: str) -> str:
    """Resolve which dialect a document is actually written in.

    Only XACML carries more than one dialect per format, and its version is decided by the
    root namespace. Everything else is one-to-one.
    """
    if fmt == "xacml":
        from .readers.xacml import detect_version
        return f"xacml-{detect_version(path).value}"
    candidates = dialects_of(fmt)
    if len(candidates) != 1:
        raise ValueError(f"Cannot resolve a single dialect for format {fmt!r}")
    return candidates[0].id


@functools.lru_cache(maxsize=None)
def capabilities(dialect_id: str) -> dict:
    """Which ACAL features a dialect can express.

    Answers the export-direction question ("what can this dialect say *about* ACAL?"), which
    the reader's own code cannot answer. Returns {} for native dialects — they are the ACAL
    model itself and can express all of it.
    """
    dialect = get_dialect(dialect_id)
    if dialect.capabilities is None:
        return {}

    import ruamel.yaml

    with open(CAPABILITIES_DIR / dialect.capabilities, encoding="utf-8") as fh:
        return ruamel.yaml.YAML(typ="safe").load(fh)


def unexportable_features(dialect_id: str) -> dict[str, str]:
    """ACAL features this dialect cannot express, mapped to why. Empty for native dialects."""
    matrix = capabilities(dialect_id)
    return {
        feature: spec.get("note", "")
        for feature, spec in matrix.get("acal_features", {}).items()
        if spec.get("exportable") is False
    }
