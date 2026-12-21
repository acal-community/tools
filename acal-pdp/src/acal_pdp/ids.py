"""Identifiers the evaluator acts on (ACAL Core Annex D)."""
from __future__ import annotations

ACAL = "urn:oasis:names:tc:acal:1.0:"
DATA_TYPE = ACAL + "data-type:"
FUNCTION = ACAL + "function:"
ALGORITHM = ACAL + "combining-algorithm:"

# Annex D.8
STATUS_OK = ACAL + "status:ok"
STATUS_MISSING_ATTRIBUTE = ACAL + "status:missing-attribute"
STATUS_SYNTAX_ERROR = ACAL + "status:syntax-error"
STATUS_PROCESSING_ERROR = ACAL + "status:processing-error"

# Annex D.2 and D.7
ENVIRONMENT_CATEGORY = ACAL + "attribute-category:environment"
CURRENT_TIME = ACAL + "environment:current-time"
CURRENT_DATE = ACAL + "environment:current-date"
CURRENT_DATETIME = ACAL + "environment:current-dateTime"

# Annex C.2 and Section 11.2.7: every data type this implementation evaluates.
DATA_TYPES = (
    "string", "boolean", "integer", "double", "time", "date", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration", "x500Name",
    "rfc822Name", "ipAddress", "dnsName", "entity",
)

# Annex D.9 and Annex E
DENY_OVERRIDES = ALGORITHM + "deny-overrides"
PERMIT_OVERRIDES = ALGORITHM + "permit-overrides"
FIRST_APPLICABLE = ALGORITHM + "first-applicable"
ORDERED_DENY_OVERRIDES = ALGORITHM + "ordered-deny-overrides"
ORDERED_PERMIT_OVERRIDES = ALGORITHM + "ordered-permit-overrides"
DENY_UNLESS_PERMIT = ALGORITHM + "deny-unless-permit"
PERMIT_UNLESS_DENY = ALGORITHM + "permit-unless-deny"


def type_name(identifier: str) -> str | None:
    """``urn:...:data-type:integer`` → ``integer``; None for a data type this PDP lacks."""
    if identifier.startswith(DATA_TYPE):
        name = identifier[len(DATA_TYPE):]
        if name in DATA_TYPES:
            return name
    return None


def type_uri(name: str) -> str:
    return DATA_TYPE + name
