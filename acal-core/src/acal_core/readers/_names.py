"""The XSD ``Name`` type, which ACAL uses for ``Issuer`` (ACAL Core 7.1.2.3.11).

XACML 2.0 and 3.0 typed ``Issuer`` as any string, so an issuer such as a URL or an X.500
distinguished name is valid there and has no ACAL form. An issuer is matched by equality
against the issuer of each attribute in the request, so it cannot be rewritten the way an
attribute id can be qualified: every request would have to change with it.
"""
from __future__ import annotations

import re

# XML 1.0 (Fifth Edition) NameStartChar and NameChar, as the XSD Name type uses them.
_START = (
    ":A-Z_a-zÀ-ÖØ-öø-˿Ͱ-ͽͿ-῿"
    "‌-‍⁰-↏Ⰰ-⿯、-퟿豈-﷏ﷰ-�"
    "\U00010000-\U000EFFFF"
)
_REST = _START + r"\-.0-9·̀-ͯ‿-⁀"
_NAME = re.compile(f"[{_START}][{_REST}]*")


def is_xml_name(value: str) -> bool:
    return _NAME.fullmatch(value) is not None
