"""Identifiers: XACML 1.0, 2.0 and 3.0 → ACAL 1.0, by what the specifications say is equivalent.

An XACML identifier is never moved into ACAL's namespace by pattern. It is classified:

``equivalent``
    ACAL's conformance tables list it as the deprecated identifier of an ACAL item
    (``_xacml_equivalents``, generated from the tables), or Annex D.2 names the ACAL category
    a translation must use. XACML 3.0 itself replaced some XACML
    1.0/2.0 identifiers with newer ones (XACML 3.0 §10.2.9); those are followed to their
    XACML 3.0 identifier first.
``redefined``
    ACAL keeps an item of the same name but does not list the XACML identifier, because it
    redefined the item. Mapped to the ACAL item; *note* says what changed. Where the difference
    shows only when evaluation errors (tier ``errors``: the combining algorithms, or/and/n-of)
    it is converted with a note; where it shows in normal evaluation (tier ``results``: the
    x500Name equality family, access-permitted) it is refused unless the conversion accepts
    semantic changes. Of the 14 functions whose arguments ACAL swapped (and xpath-node-match),
    the reader's reordering makes all but one exact, so they carry no note; the exception is
    x500Name-match, which ACAL also redefined through x500Name-equal and which is here.
``legacy``
    An XACML 1.0/1.1 combining algorithm that XACML 3.0 kept only for compatibility and ACAL
    removed. Mapped to its ACAL namesake, which combines Indeterminate children differently:
    a loss, reported, and refused under --strict.
``unsupported``
    A standard XACML function or combining algorithm with no ACAL item at all (for example
    only-one-applicable). Refused: there is nothing to convert it to.
``kept``
    Any other identifier, including XACML-namespace ones ACAL does not define (an attribute
    id from a test suite, say). It is already a URI, so it stays exactly as written; moving it
    into ACAL's reserved namespace would invent an identifier the spec does not define.
``acal``
    Already an ACAL identifier.
"""
from __future__ import annotations

from dataclasses import dataclass

from ._xacml_equivalents import EQUIVALENTS

_ACAL = "urn:oasis:names:tc:acal:1.0:"
_XACML = "urn:oasis:names:tc:xacml:"
_X1, _X2, _X3 = _XACML + "1.0:", _XACML + "2.0:", _XACML + "3.0:"
_ACAL_STRING_DT = _ACAL + "data-type:string"
_XQUERY = "http://www.w3.org/TR/2002/WD-xquery-operators-20020816#"
_XSD = "http://www.w3.org/2001/XMLSchema#"

# XACML 3.0 §10.2.9, "Identifiers planned for future deprecation": XACML 1.0/2.0 identifiers
# with newer XACML 3.0 alternatives. The XPath 1.0 functions have no ACAL form and are refused
# by the reader; uri-string-concatenate is rewritten by the reader (see xacml.py); the legacy
# combining algorithms are below.
_DURATION_FUNCTIONS = (
    "dayTimeDuration-equal", "yearMonthDuration-equal",
    "dateTime-add-dayTimeDuration", "dateTime-add-yearMonthDuration",
    "dateTime-subtract-dayTimeDuration", "dateTime-subtract-yearMonthDuration",
    "date-add-yearMonthDuration", "date-subtract-yearMonthDuration",
    *(f"{t}-{op}" for t in ("dayTimeDuration", "yearMonthDuration") for op in (
        "intersection", "at-least-one-member-of", "union", "subset", "set-equals",
        "one-and-only", "bag-size", "is-in", "bag")),
)
XACML3_REPLACEMENTS: dict[str, str] = {
    _XQUERY + "dayTimeDuration": _XSD + "dayTimeDuration",
    _XQUERY + "yearMonthDuration": _XSD + "yearMonthDuration",
    **{f"{_X1}function:{name}": f"{_X3}function:{name}" for name in _DURATION_FUNCTIONS},
    **{f"{_X1}function:{name}": f"{_X3}function:{name}"
       for name in ("any-of", "all-of", "any-of-any", "map")},
}

# XACML 1.0 identifiers that XACML 1.1 and 2.0 name differently, for the same item:
#   - regexp-string-match is string-regexp-match; XACML 1.0 A.14.13 and 2.0 A.3.13 define them in
#     the same words (first argument the regular expression, second the string);
#   - the duration types, which XACML 1.0 named by the undated XQuery operators URI and 1.1 and
#     2.0 by the dated working draft (the same XQuery types).
# Each becomes its later name, then converts as that does.
XACML1_RENAMES: dict[str, str] = {
    f"{_X1}function:regexp-string-match": f"{_X1}function:string-regexp-match",
    "http://www.w3.org/TR/xquery-operators#dayTimeDuration": _XQUERY + "dayTimeDuration",
    "http://www.w3.org/TR/xquery-operators#yearMonthDuration": _XQUERY + "yearMonthDuration",
}

# ACAL Annex D.2: "The following attribute category identifiers MUST be used when an XACML 3.0
# or earlier policy or request is translated into ACAL 1.0", for the attributes XACML placed in
# its Resource, Action and Environment sections. The conformance tables list the subject
# categories with their XACML identifiers, but not these three.
ANNEX_D2_CATEGORIES: dict[str, str] = {
    f"{_X3}attribute-category:{name}": f"{_ACAL}attribute-category:{name}"
    for name in ("resource", "action", "environment")
}

_ALGORITHM_NOTE = (
    "ACAL defines one combining algorithm where XACML had separate rule- and policy-combining "
    "ones (ACAL Annex E), and does not list the XACML identifier as equivalent; the decision "
    "can differ where a child evaluates to Indeterminate."
)
_LOGICAL_NOTE = (
    "ACAL's {name} may evaluate its arguments in any order (ACAL Annex C.3.5), where XACML "
    "evaluated them first to last: where an argument is Indeterminate the decision can differ "
    "(XACML or(Indeterminate, true) is Indeterminate; ACAL's is true)."
)
_X500_NOTE = (
    "ACAL's x500Name equality compares Relative Distinguished Names by RFC 5280 Section 7.1 "
    "after parsing by RFC 4514 Section 3 (ACAL Annex C.3.1), so {name} can give a different "
    "result for the same names."
)
_ACCESS_PERMITTED_NOTE = (
    "ACAL's access-permitted defines its result for a nested Deny, NotApplicable or "
    "Indeterminate decision (ACAL Annex C.3.16); XACML defined only Permit."
)
_LEGACY_NOTE = (
    "{name} is a legacy XACML 1.0/1.1 algorithm, which ACAL removed. It was converted to ACAL's "
    "{acal}, which combines Indeterminate children differently (XACML 3.0 Annex C.10 to C.13; "
    "ACAL Annex E): the decision can differ where a child evaluates to Indeterminate."
)

# XACML identifier -> (ACAL identifier, note or None). Every ACAL identifier here is one the
# spec lists with no XACML identifier (a test checks), and every XACML identifier one that
# XACML 3.0 defines.
REDEFINED: dict[str, tuple[str, str | None]] = {}
# The redefined items whose results differ in normal evaluation, not only on errors.
RESULTS_TIER: set[str] = set()
for _name in ("deny-overrides", "permit-overrides", "ordered-deny-overrides",
              "ordered-permit-overrides", "deny-unless-permit", "permit-unless-deny"):
    for _kind in ("rule", "policy"):
        REDEFINED[f"{_X3}{_kind}-combining-algorithm:{_name}"] = (
            f"{_ACAL}combining-algorithm:{_name}", _ALGORITHM_NOTE)
for _kind in ("rule", "policy"):
    REDEFINED[f"{_X1}{_kind}-combining-algorithm:first-applicable"] = (
        f"{_ACAL}combining-algorithm:first-applicable", _ALGORITHM_NOTE)
for _name in ("or", "and", "n-of"):
    REDEFINED[f"{_X1}function:{_name}"] = (f"{_ACAL}function:{_name}", _LOGICAL_NOTE.format(name=_name))
for _name in ("x500Name-equal", "x500Name-is-in", "x500Name-intersection",
              "x500Name-at-least-one-member-of", "x500Name-union", "x500Name-subset",
              "x500Name-set-equals", "x500Name-match"):
    REDEFINED[f"{_X1}function:{_name}"] = (f"{_ACAL}function:{_name}", _X500_NOTE.format(name=_name))
    RESULTS_TIER.add(f"{_X1}function:{_name}")
REDEFINED[f"{_X3}function:access-permitted"] = (f"{_ACAL}function:access-permitted", _ACCESS_PERMITTED_NOTE)
RESULTS_TIER.add(f"{_X3}function:access-permitted")
# Swapped arguments: exact once the reader reorders them, so no note.
for _xacml_id in (
    f"{_X3}function:string-starts-with", f"{_X3}function:anyURI-starts-with",
    f"{_X3}function:string-ends-with", f"{_X3}function:anyURI-ends-with",
    f"{_X3}function:string-contains", f"{_X3}function:anyURI-contains",
    f"{_X1}function:rfc822Name-match", f"{_X1}function:string-regexp-match",
    f"{_X2}function:anyURI-regexp-match", f"{_X2}function:ipAddress-regexp-match",
    f"{_X2}function:dnsName-regexp-match", f"{_X2}function:rfc822Name-regexp-match",
    f"{_X2}function:x500Name-regexp-match", f"{_X3}function:xpath-node-match",
):
    REDEFINED[_xacml_id] = (_ACAL + "function:" + _xacml_id.rsplit(":", 1)[-1], None)

LEGACY: dict[str, str] = {
    f"{_X1}rule-combining-algorithm:deny-overrides": f"{_ACAL}combining-algorithm:deny-overrides",
    f"{_X1}policy-combining-algorithm:deny-overrides": f"{_ACAL}combining-algorithm:deny-overrides",
    f"{_X1}rule-combining-algorithm:permit-overrides": f"{_ACAL}combining-algorithm:permit-overrides",
    f"{_X1}policy-combining-algorithm:permit-overrides": f"{_ACAL}combining-algorithm:permit-overrides",
    f"{_XACML}1.1:rule-combining-algorithm:ordered-deny-overrides":
        f"{_ACAL}combining-algorithm:ordered-deny-overrides",
    f"{_XACML}1.1:policy-combining-algorithm:ordered-deny-overrides":
        f"{_ACAL}combining-algorithm:ordered-deny-overrides",
    f"{_XACML}1.1:rule-combining-algorithm:ordered-permit-overrides":
        f"{_ACAL}combining-algorithm:ordered-permit-overrides",
    f"{_XACML}1.1:policy-combining-algorithm:ordered-permit-overrides":
        f"{_ACAL}combining-algorithm:ordered-permit-overrides",
}


# How a redefined or legacy mapping can change a decision:
#   "errors"  - only where a rule, policy or argument evaluates to Indeterminate (an error);
#               converted by default, with a note.
#   "results" - in normal evaluation; refused unless the conversion accepts semantic changes
#               (acal-convert --accept-semantic-changes), and then reported.
ERRORS, RESULTS = "errors", "results"


@dataclass(frozen=True)
class Mapping:
    kind: str  # equivalent, redefined, legacy, unsupported, kept, acal
    value: str
    note: str | None = None
    tier: str | None = None  # ERRORS or RESULTS, for redefined and legacy mappings with a note


def _is_standard_operation(identifier: str) -> bool:
    """A standard XACML function or combining algorithm (one ACAL must define to convert)."""
    return identifier.startswith(_XACML) and (
        ":function:" in identifier or "combining-algorithm:" in identifier)


def classify(value: str) -> Mapping:
    """How an XACML identifier converts to ACAL."""
    if value.startswith(_ACAL):
        return Mapping("acal", value)
    current = XACML1_RENAMES.get(value, value)
    current = XACML3_REPLACEMENTS.get(current, current)
    if current in EQUIVALENTS:
        return Mapping("equivalent", EQUIVALENTS[current])
    if current in ANNEX_D2_CATEGORIES:
        return Mapping("equivalent", ANNEX_D2_CATEGORIES[current])
    if current in REDEFINED:
        acal, note = REDEFINED[current]
        tier = (RESULTS if current in RESULTS_TIER else ERRORS) if note else None
        return Mapping("redefined", acal, note, tier)
    if value in LEGACY:
        acal = LEGACY[value]
        return Mapping("legacy", acal, _LEGACY_NOTE.format(
            name=value.rsplit(":", 1)[-1], acal=acal.rsplit(":", 1)[-1]), ERRORS)
    if _is_standard_operation(value):
        return Mapping("unsupported", value)
    return Mapping("kept", value)


def remap_identifier(value: str | None) -> str | None:
    """The ACAL identifier for an XACML one, by ``classify``; unsupported ones unchanged."""
    if not value:
        return value
    return classify(value).value


def optional_datatype(raw_dt: str | None) -> str | None:
    """Remap a DataType and return None when the result is the ACAL default (string)."""
    if not raw_dt:
        return None
    remapped = remap_identifier(raw_dt)
    if remapped == _ACAL_STRING_DT:
        return None
    return remapped
