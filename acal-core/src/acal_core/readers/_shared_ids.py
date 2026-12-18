"""Identifiers a spoke's policies share with its requests and PEPs, made writable in ACAL.

Three kinds of value in an XACML 2.0/3.0 policy are matched by equality against what a request
or a PEP says, and XACML allowed forms ACAL does not:

- **Issuer**: any string in XACML; an XML Name in ACAL (Core 7.1.2.3.11). A URL issuer such as
  ``http://www.medico.com/ca`` has ``/``, which a Name forbids. Every issuer is encoded, so
  that distinct issuers stay distinct in every document, converted together or apart:

  1. A URL's ``scheme://`` becomes ``scheme::`` (a Name allows ``:``), so
     ``https://idp.example`` becomes ``https::idp.example``. The scheme stays, so ``http`` and
     ``https`` issuers stay distinct.
  2. ``::`` is reserved for that marker. A ``:`` that the source follows with another ``:``,
     or that begins what follows a URL's ``//``, is written ``_x003A_``, so no other issuer can
     produce ``::`` (``https:idp.example`` stays as it is, distinct from ``https::idp.example``).
  3. Each other character a Name forbids at its position becomes ``_xHHHH_`` (its code point in
     hex, eight digits above U+FFFF), and an ``_`` that would otherwise begin such a sequence is
     itself encoded, so ``/`` and a literal ``_x002F_`` stay distinct.

  A Name with neither ``::`` nor a literal ``_xHHHH_`` sequence encodes to itself. The rule is
  one-to-one, and ``decode_issuer`` inverts it.
- **Category**: ``xs:anyURI`` in XACML, which admits a relative ``access-subject``; an absolute
  URI in ACAL. Qualified as ``<category base><name>``, percent-encoded as attribute ids are.
- **Notice id** (an ObligationId or AdviceId, the ``Id`` of an ACAL NoticeExpression): likewise
  relative in XACML; qualified as ``<notice base><name>``. The PEP recognises a notice by it.

Each rewrite is a loss: requests, and the PEP, must use the new value. The reader reports each
and ``--strict`` refuses it. The mapping is returned for the conversion report, and the request
converter applies the same rules, so converted policies and requests still match.
"""
from __future__ import annotations

import re

from acal_rules.uris import is_valid_identifier_uri

from ._attribute_ids import encode_name
from ._names import OPAQUE, xpath_values

DEFAULT_CATEGORY_BASE = "https://github.com/acal-community/tools/id/category/"
DEFAULT_NOTICE_ID_BASE = "https://github.com/acal-community/tools/id/notice/"

_NAME_START = re.compile(
    "[:A-Z_a-zÀ-ÖØ-öø-˿Ͱ-ͽͿ-῿"
    "‌-‍⁰-↏Ⰰ-⿯、-퟿豈-﷏ﷰ-�"
    "\U00010000-\U000EFFFF]")
_NAME_CHAR = re.compile(
    "[:A-Z_a-zÀ-ÖØ-öø-˿Ͱ-ͽͿ-῿"
    "‌-‍⁰-↏Ⰰ-⿯、-퟿豈-﷏ﷰ-�"
    "\U00010000-\U000EFFFF\\-.0-9·̀-ͯ‿-⁀]")
_ESCAPE = re.compile(r"_x([0-9A-F]{4}|[0-9A-F]{8})_")


def _escape(ch: str) -> str:
    code = ord(ch)
    return f"_x{code:04X}_" if code <= 0xFFFF else f"_x{code:08X}_"


# A URL's scheme and the "//" before its authority (RFC 3986 section 3).
_SCHEME_AUTHORITY = re.compile(r"([A-Za-z][A-Za-z0-9+.\-]*):\/\/")


# The marker a URL's "//" becomes. Nothing else an issuer encodes to contains it.
_URL_MARKER = "::"


def _encode_part(text: str, at_start: bool) -> str:
    """*text* with every character a Name forbids, every ``:`` that another ``:`` follows, and
    every ``_`` that would begin an escape written ``_xHHHH_``. *at_start*: *text* begins the
    Name, so its first character must be one a Name may start with."""
    out = []
    for i, ch in enumerate(text):
        allowed = _NAME_START if (at_start and i == 0) else _NAME_CHAR
        if ch == "_" and _ESCAPE.match(text, i):
            out.append(_escape(ch))  # keep a literal "_xHHHH_" from reading as an escape
        elif ch == ":" and text.startswith(":", i + 1):
            out.append(_escape(ch))  # "::" is reserved for the URL marker
        elif allowed.fullmatch(ch):
            out.append(ch)
        else:
            out.append(_escape(ch))
    return "".join(out)


def encode_issuer(value: str) -> str:
    """*value* as an XML Name, one-to-one: a URL's ``scheme://`` becomes ``scheme::``, and
    characters a Name forbids, or that would read as the marker, become ``_xHHHH_``."""
    if value == "":
        raise ValueError("An empty Issuer cannot be written as an XML Name.")
    m = _SCHEME_AUTHORITY.match(value)
    if not m:
        return _encode_part(value, at_start=True)
    rest = value[m.end():]
    encoded_rest = _encode_part(rest, at_start=False)
    if encoded_rest.startswith(":"):
        # "https://:x" must not read "https:::x". (A leading "::" was already escaped.)
        encoded_rest = _escape(":") + encoded_rest[1:]
    return _encode_part(m.group(1), at_start=True) + _URL_MARKER + encoded_rest


def decode_issuer(name: str) -> str:
    """The inverse of ``encode_issuer``."""
    def unescape(text: str) -> str:
        return _ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)

    scheme, marker, rest = name.partition(_URL_MARKER)
    if not marker:
        return unescape(name)
    return f"{unescape(scheme)}://{unescape(rest)}"


def qualify_shared_ids(
    doc: dict, *, category_base: str = DEFAULT_CATEGORY_BASE,
    notice_id_base: str = DEFAULT_NOTICE_ID_BASE,
) -> tuple[dict, dict[str, dict[str, str]]]:
    """Rewrite issuers, categories and notice ids ACAL cannot hold as written.

    Returns the document and {"Issuer": {...}, "Category": {...}, "NoticeId": {...}}, each
    {source value: ACAL value}.
    """
    for base, what in ((category_base, "category"), (notice_id_base, "notice id")):
        if not is_valid_identifier_uri(base):
            raise ValueError(f"The {what} base {base!r} is not a valid absolute URI.")
    mapping: dict[str, dict[str, str]] = {"Issuer": {}, "Category": {}, "NoticeId": {}}
    # Absolute values already in use, per kind: a rewrite must not land on one of them.
    existing: dict[str, set[str]] = {"Category": set(), "NoticeId": set()}

    def collect(node, parent_key=None):
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, str) and is_valid_identifier_uri(value):
                    if key in ("Category", "XPathCategory"):
                        existing["Category"].add(value)
                    elif key == "Id" and parent_key in ("NoticeExpression", "Notice"):
                        existing["NoticeId"].add(value)
            for key, child in node.items():
                if key in OPAQUE:
                    for xpath in (xpath_values(child) if key == "Value" else []):
                        if is_valid_identifier_uri(xpath["XPathCategory"]):
                            existing["Category"].add(xpath["XPathCategory"])
                    continue  # data, which may hold any keys at all
                collect(child, key)
        elif isinstance(node, list):
            for item in node:
                collect(item, parent_key)

    collect(doc)

    def qualified(kind: str, value: str, base: str, option: str) -> str:
        new = base + encode_name(value)
        if new in existing[kind] and value not in mapping[kind]:
            raise ValueError(
                f"{'Category' if kind == 'Category' else 'Notice id'} {value!r} would become "
                f"{new!r}, which the document already uses; choose another {option}.")
        return mapping[kind].setdefault(value, new)

    def rewrite(node, parent_key=None):
        if isinstance(node, dict):
            for key, value in list(node.items()):
                if not isinstance(value, str):
                    continue
                if key == "Issuer":
                    # Every issuer goes through the encoding, not only those that are not
                    # Names: a Name such as "_x002F_" must not stay as it is while "/" becomes
                    # "_x002F_", or two issuers would merge. A plain Name encodes to itself.
                    if value == "":
                        raise ValueError(
                            "An empty Issuer cannot be written as an XML Name; give the issuer a "
                            "value in the source and in its requests.")
                    encoded = encode_issuer(value)
                    if encoded != value:
                        node[key] = mapping["Issuer"].setdefault(value, encoded)
                elif key in ("Category", "XPathCategory") and not is_valid_identifier_uri(value):
                    node[key] = qualified("Category", value, category_base, "--category-base")
                elif key == "Id" and parent_key in ("NoticeExpression", "Notice") \
                        and not is_valid_identifier_uri(value):
                    node[key] = qualified("NoticeId", value, notice_id_base, "--notice-id-base")
            for key, child in node.items():
                if key in OPAQUE:
                    for xpath in (xpath_values(child) if key == "Value" else []):
                        category = xpath["XPathCategory"]
                        if isinstance(category, str) and not is_valid_identifier_uri(category):
                            xpath["XPathCategory"] = qualified(
                                "Category", category, category_base, "--category-base")
                    continue  # data, which may hold any keys at all
                rewrite(child, key)
        elif isinstance(node, list):
            for item in node:
                rewrite(item, parent_key)

    rewrite(doc)
    return doc, mapping
