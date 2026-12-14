"""What counts as a valid identifier URI: one rule, for the readers and every validator.

An absolute URI (RFC 3986), and if its scheme is ``urn``, one whose namespace identifier has
RFC 8141 syntax (2-32 letters, digits and hyphens, not starting or ending with a hyphen) and a
non-empty namespace-specific string. Registration is not checked
(→ spoke-identifiers-stay-if-valid-and-are-qualified-otherwise).
"""
from __future__ import annotations

import re

_ABSOLUTE_URI_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# RFC 8141: "urn:" NID ":" NSS, the NID 2-32 characters of letters, digits and hyphens that
# neither starts nor ends with a hyphen. The NSS must be non-empty.
_URN_RE = re.compile(r"^urn:[A-Za-z0-9][A-Za-z0-9-]{0,30}[A-Za-z0-9]:.+", re.IGNORECASE)


def is_absolute_uri(value: str) -> bool:
    return bool(_ABSOLUTE_URI_RE.match(value))


def is_valid_identifier_uri(value: str) -> bool:
    """An absolute URI, and if its scheme is `urn`, a syntactically valid URN."""
    if not is_absolute_uri(value):
        return False
    if value[:4].lower() == "urn:":
        return bool(_URN_RE.match(value))
    return True
