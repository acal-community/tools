"""Identifiers a spoke's policies share with its requests and PEPs, made writable in ACAL.

Three kinds of value in an XACML 2.0/3.0 policy are matched by equality against what a request
or a PEP says, and XACML allowed forms ACAL does not:

- **Issuer**: any string in XACML; an XML Name in ACAL (Core 7.1.2.3.11). A URL issuer such as
  ``http://www.medico.com/ca`` has ``/``, which a Name forbids. It is encoded: every character a
  Name forbids at its position becomes ``_xHHHH_`` (its code point in hex, eight digits above
  U+FFFF), and an ``_`` that would otherwise begin such a sequence is itself encoded, so the
  rule is one-to-one and reversible (``decode_issuer``).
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
from ._names import is_xml_name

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


def encode_issuer(value: str) -> str:
    """*value* as an XML Name, one-to-one: forbidden characters become ``_xHHHH_``."""
    if value == "":
        raise ValueError("An empty Issuer cannot be written as an XML Name.")
    out = []
    for i, ch in enumerate(value):
        allowed = _NAME_START if i == 0 else _NAME_CHAR
        if ch == "_" and _ESCAPE.match(value, i):
            out.append(_escape(ch))  # keep a literal "_xHHHH_" from reading as an escape
        elif allowed.fullmatch(ch):
            out.append(ch)
        else:
            out.append(_escape(ch))
    return "".join(out)


def decode_issuer(name: str) -> str:
    """The inverse of ``encode_issuer``."""
    return _ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), name)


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

    def rewrite(node, parent_key=None):
        if isinstance(node, dict):
            for key, value in list(node.items()):
                if not isinstance(value, str):
                    continue
                if key == "Issuer" and not is_xml_name(value):
                    node[key] = mapping["Issuer"].setdefault(value, encode_issuer(value))
                elif key in ("Category", "XPathCategory") and not is_valid_identifier_uri(value):
                    node[key] = mapping["Category"].setdefault(value, category_base + encode_name(value))
                elif key == "Id" and parent_key in ("NoticeExpression", "Notice") \
                        and not is_valid_identifier_uri(value):
                    node[key] = mapping["NoticeId"].setdefault(value, notice_id_base + encode_name(value))
            for key, child in node.items():
                rewrite(child, key)
        elif isinstance(node, list):
            for item in node:
                rewrite(item, parent_key)

    rewrite(doc)
    return doc, mapping
