"""
XACML reader — converts an XACML document to a neutral ACAL dict.

load() detects the version from the namespace. XACML 4.0, the XML serialization of ACAL 1.0,
is read by xacml4.Reader, the exact inverse of the XACML 4.0 writer. XACML 1.0/1.1, 2.0 and
3.0 are foreign languages, converted here with structural mapping and identifier remapping.

XACMLVersion enum drives namespace detection, remapping behavior, and
unsupported-feature checks. The internal ACAL dict is version-agnostic; the source dialect
is recorded in the conversion report.

Unsupported constructs raise XACMLUnsupportedFeatureError. This is deliberate
to avoid silent data loss.
"""

from __future__ import annotations

import functools
import warnings
import re
import xml.etree.ElementTree as ET
from enum import Enum
from typing import Any

from acal_rules.lexical import lexical_problem

from ._attribute_ids import is_valid_identifier_uri
from ._local_ids import LOCAL_ID_RE, to_local_id

from ..report import ContentChangeWarning
from ._x500 import legacy_to_rfc4514
from ._regex_blocks import SupersededBlockError, leftover_note, note as block_note, rewrite_policy
from ._swapped import SWAPPED_FUNCTIONS
from ._xacml_identifiers import ERRORS, RESULTS, classify, optional_datatype, remap_identifier


class XACMLVersion(Enum):
    """XACML versions supported as input.

    Used to drive namespace detection, identifier remapping, and feature
    compatibility checks. Future ACAL versions may introduce XACMLVersion.V5_0
    or similar.
    """
    V1_X = "1.x"  # 1.0 and 1.1, which share a namespace
    V2_0 = "2.0"
    V3_0 = "3.0"
    V4_0 = "4.0"


# XACML 2.0 split its schema: policies in one namespace, the request context (Request,
# Response) in another. Both are XACML 2.0.
XACML1_NS = "urn:oasis:names:tc:xacml:1.0:policy"  # XACML 1.0 and 1.1
XACML1_CONTEXT_NS = "urn:oasis:names:tc:xacml:1.0:context"
XACML2_NS = "urn:oasis:names:tc:xacml:2.0:policy:schema:os"
XACML2_CONTEXT_NS = "urn:oasis:names:tc:xacml:2.0:context:schema:os"
XACML3_NS = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
XACML4_NS = "urn:oasis:names:tc:xacml:4.0:core:schema"

# XPath version identifiers. XACML 3.0 named XPath 2.0 by its W3C Recommendation URL; the ACAL
# XPath profile names it differently and states no equivalence, so translation substitutes it.
# XPath 1.0 is not a supported XPath version in ACAL at all.
_XACML_XPATH20 = "http://www.w3.org/TR/2007/REC-xpath20-20070123"
_XPATH10 = "http://www.w3.org/TR/1999/REC-xpath-19991116"
# XPath 1.0 as XACML names it: the W3C identifier (`REC-`, XACML 3.0) and the spelling XACML 1.0
# and 2.0 wrote in their specifications and conformance tests (`Rec-`). Both mean XPath 1.0.
_XPATH10_IDS = frozenset({_XPATH10, "http://www.w3.org/TR/1999/Rec-xpath-19991116"})
_ACAL_XPATH20 = "https://www.w3.org/TR/xpath20/"

_ACAL_XPATH_EXPRESSION_DT = "urn:oasis:names:tc:acal:1.0:data-type:xpathExpression"
_ACAL_ENTITY_DT = "urn:oasis:names:tc:acal:1.0:data-type:entity"
_ACAL_FN_PREFIX = "urn:oasis:names:tc:acal:1.0:function:"
_ACAL_ANYURI_DT = "urn:oasis:names:tc:acal:1.0:data-type:anyURI"

# XACML 3.0 Related and Nested Entities Profile (CS02), which ACAL Core incorporates: its
# quantified expressions are ACAL's (Section 7.27), and its attribute-designator and
# attribute-selector functions became the EntityAttributeDesignator and (XPath profile)
# XPathEntityAttributeSelector expressions (ACAL Core, Appendix 2).
_QUANTIFIERS = ("ForAny", "ForAll", "Map", "Select")
_ENTITIES_ATTRIBUTE_DESIGNATOR = "urn:oasis:names:tc:xacml:3.0:function:attribute-designator"
_ENTITIES_ATTRIBUTE_SELECTOR = "urn:oasis:names:tc:xacml:3.0:function:attribute-selector"
_XSD = "http://www.w3.org/2001/XMLSchema#"
_XACML3_XPATH_EXPRESSION_DT = "urn:oasis:names:tc:xacml:3.0:data-type:xpathExpression"
_XACML3_ENTITY_DT = "urn:oasis:names:tc:xacml:3.0:data-type:entity"
_ENTITY_VALUE_REFUSAL = (
    "ACAL defines entity values (EntityType), but the CSD-02 YACAL and JACAL schemas give an "
    "entity-typed value no form, so a document holding one could not be written in every ACAL "
    "serialization. It is refused; policies that read entities from the request convert.")

# XACML 3.0's xpath-node-match took its arguments ancestor first; the ACAL function of the same
# name takes the candidate first. The generic identifier remap would carry the 3.0 call across
# with its arguments in the old order, inverting what it tests.
_XACML3_XPATH_NODE_MATCH = "urn:oasis:names:tc:xacml:3.0:function:xpath-node-match"
# Functions whose arguments ACAL swapped relative to XACML (ACAL Core 1.0, changes from XACML
# 3.0): the candidate comes first and the pattern second. The XACML identifiers remap to the
# ACAL ones, so without a swap the converted call tests the opposite thing; for the
# string-to-string ones nothing else would notice.
# A function or combining algorithm in a vendor's own namespace (not XACML's, not ACAL's) is carried
# across as written: ACAL allows extension identifiers. Its meaning in ACAL is then whatever the
# deployment defines, so the conversion rests on an assumption, which is noted, never silent.
_EXTENSION_NOTE = (
    "is not an XACML or ACAL identifier. It was carried across as written (ACAL allows extension "
    "identifiers), which assumes the deployment defines it the same way for ACAL as it did for "
    "XACML; nothing in the conversion checks that."
)

# The list is shared with the other readers that write these functions in XACML's order.
_SWAPPED_FUNCTIONS = SWAPPED_FUNCTIONS
# Higher-order functions that treat their two value arguments symmetrically: swapping the
# arguments of the function they apply is the same as swapping their own two value
# arguments. all-of-any and any-of-all are not symmetric.
_SYMMETRIC_HIGHER_ORDER = frozenset(
    f"urn:oasis:names:tc:acal:1.0:function:{name}"
    for name in ("any-of", "all-of", "any-of-any", "all-of-all", "map")
)
_ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"
_XACML2_URI_STRING_CONCATENATE = "urn:oasis:names:tc:xacml:2.0:function:uri-string-concatenate"
_ACAL_ALL_OF_ANY = "urn:oasis:names:tc:acal:1.0:function:all-of-any"
_ACAL_ANY_OF_ALL = "urn:oasis:names:tc:acal:1.0:function:any-of-all"


def _arguments_swapped(raw_fn: str | None) -> bool:
    """Whether an XACML function's ACAL namesake takes its two arguments the other way round."""
    if not raw_fn or not raw_fn.startswith("urn:oasis:names:tc:xacml:"):
        return False
    return raw_fn == _XACML3_XPATH_NODE_MATCH or remap_identifier(raw_fn) in _SWAPPED_FUNCTIONS


_XACML3_XPATH_FUNCTIONS = frozenset(
    f"urn:oasis:names:tc:xacml:3.0:function:{name}"
    for name in ("xpath-node-count", "xpath-node-equal", "xpath-node-match")
)
# XACML 1.0/2.0's XPath functions take XPath 1.0 expressions as plain strings, evaluated over
# the whole request context. ACAL has no equivalent.
_XACML1_XPATH_FUNCTIONS = frozenset(
    f"urn:oasis:names:tc:xacml:1.0:function:{name}"
    for name in ("xpath-node-count", "xpath-node-equal", "xpath-node-match")
)

_ACAL_OR = "urn:oasis:names:tc:acal:1.0:function:or"
_ACAL_AND = "urn:oasis:names:tc:acal:1.0:function:and"

# XACML 2.0 uses specialized AttributeDesignator element names; the implied
# ACAL category URN is fixed per element type.  Subject category comes from
# the SubjectCategory attribute (or the XACML 1.0 default) and is remapped.
_ACAL_CAT_BASE = "urn:oasis:names:tc:acal:1.0:attribute-category"
# Request values ACAL's profiles no longer allow (→ profile-request-values-convert-to-what-acal-allows).
_ACAL_SCOPE = "urn:oasis:names:tc:acal:1.0:resource:scope"
_ISSUERLESS_ATTRIBUTES = frozenset({
    "urn:oasis:names:tc:acal:1.0:content-selector",  # ACAL XPath Profile, Annex D.3
    "urn:oasis:names:tc:acal:1.0:profile:multiple:content-selector",  # ACAL Multiple Decision 5.2
})
# The RBAC HasPrivilegesOfRole action value: a deprecated value, not an equivalent identifier,
# and of another data type (→ rbac-has-privileges-of-role-converts-in-known-forms).
_XACML_HAS_PRIVILEGES = "urn:oasis:names:tc:xacml:2.0:actions:hasPrivilegesOfRole"
_ACAL_HAS_PRIVILEGES = "urn:oasis:names:tc:acal:1.0:action:has-privileges-of-role"
_ACAL_ACTION_ID = "urn:oasis:names:tc:acal:1.0:action:action-id"
_ACAL_ACTION_CATEGORY = _ACAL_CAT_BASE + ":action"
_HAS_PRIVILEGES_NOTE = (
    f"The RBAC action value {_XACML_HAS_PRIVILEGES} (anyURI) became ACAL's "
    f"{_ACAL_HAS_PRIVILEGES} (string), as the ACAL RBAC Profile replaces it")
# The request-context namespaces a 1.0/2.0 selector path names the request's own elements in.
_CONTEXT_NAMESPACES = frozenset({XACML1_CONTEXT_NS, XACML2_CONTEXT_NS})
# Versions read by the XACML 2.0 structure: 1.x differs from 2.0 only by constructs the 2.0 code
# already reads (AnySubject and the like add no constraint; a Condition carrying FunctionId is an
# implicit Apply) and by a few identifiers (XACML1_RENAMES).
_BEFORE_3 = frozenset({XACMLVersion.V1_X, XACMLVersion.V2_0})
_XACML2_DESIG_CATEGORY: dict[str, str] = {
    "ResourceAttributeDesignator": f"{_ACAL_CAT_BASE}:resource",
    "ActionAttributeDesignator": f"{_ACAL_CAT_BASE}:action",
    "EnvironmentAttributeDesignator": f"{_ACAL_CAT_BASE}:environment",
}
_XACML2_SUBJECT_DEFAULT = "urn:oasis:names:tc:xacml:1.0:subject-category:access-subject"

# All four XACML 2.0 Target section configurations.
_XACML2_SECTIONS = [
    ("Subjects",     "Subject",     "SubjectMatch"),
    ("Resources",    "Resource",    "ResourceMatch"),
    ("Actions",      "Action",      "ActionMatch"),
    ("Environments", "Environment", "EnvironmentMatch"),
]


class XACMLUnsupportedFeatureError(ValueError):
    """Raised when an XACML construct has no ACAL 1.0 equivalent."""



# The refusal error under the name every reader gives it (readers/__init__.py looks it up).
UnsupportedFeatureError = XACMLUnsupportedFeatureError

class XACML4ConformanceError(ValueError):
    """Raised when an XACML 4.0 document uses an element that XACML 4.0 does not have.

    XACML 4.0 is the hub, read faithfully: a construct from XACML 2.0 or 3.0 inside an
    XACML 4.0 document is invalid input, not something to convert. Its meaning in 4.0 is
    undefined, so accepting it would guess at the author's intent.
    """


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_ns(elem: ET.Element) -> str:
    tag = elem.tag
    return tag[1 : tag.index("}")] if tag.startswith("{") else ""


def _local(elem: ET.Element) -> str:
    tag = elem.tag
    return tag[tag.index("}") + 1 :] if "}" in tag else tag


def _bool_attr(elem: ET.Element, name: str, default: str = "false") -> bool:
    return elem.get(name, default).lower() == "true"


def _int_attr(elem: ET.Element, name: str) -> int | None:
    val = elem.get(name)
    return int(val) if val is not None else None


class XACMLInvalidValueError(ValueError):
    """Raised when a value's text is not in the lexical space of its DataType."""


class XACMLInvalidSourceError(ValueError):
    """Raised when an XACML 2.0/3.0 document lacks something its own schema requires.

    Such a document has no meaning to carry across (the XACML conformance suites use them to
    test that a PDP rejects them), so it is refused, naming what is missing, before anything
    is converted.
    """


# The attributes each element's schema marks use="required", by namespace: the XACML 2.0
# policy and context schemas (access_control-xacml-2.0-{policy,context}-schema-os.xsd) and the
# XACML 3.0 core schema (xacml-core-v3-schema-wd-17.xsd). Elements the reader refuses outright
# (CombinerParameters and the like) are left to that refusal.
_REQUIRED_ATTRIBUTES: dict[str, dict[str, tuple[str, ...]]] = {
    # XACML 1.0/1.1: cs-xacml-schema-policy-01.xsd and cs-xacml-schema-context-01.xsd. A
    # Condition is an ApplyType there, so it requires a FunctionId.
    XACML1_NS: {
        "PolicySet": ("PolicySetId", "PolicyCombiningAlgId"),
        "Policy": ("PolicyId", "RuleCombiningAlgId"),
        "Rule": ("RuleId", "Effect"),
        **{f"{s}Match": ("MatchId",) for s in ("Subject", "Resource", "Action")},
        **{f"{s}AttributeDesignator": ("AttributeId", "DataType")
           for s in ("Subject", "Resource", "Action", "Environment")},
        "AttributeSelector": ("RequestContextPath", "DataType"),
        "AttributeValue": ("DataType",),
        "Function": ("FunctionId",),
        "Apply": ("FunctionId",),
        "Condition": ("FunctionId",),
        "Obligation": ("ObligationId", "FulfillOn"),
        "AttributeAssignment": ("AttributeId", "DataType"),
    },
    XACML1_CONTEXT_NS: {
        "Attribute": ("AttributeId", "DataType"),
    },
    XACML2_NS: {
        "PolicySet": ("PolicySetId", "PolicyCombiningAlgId"),
        "Policy": ("PolicyId", "RuleCombiningAlgId"),
        "Rule": ("RuleId", "Effect"),
        **{f"{s}Match": ("MatchId",) for s in ("Subject", "Resource", "Action", "Environment")},
        **{f"{s}AttributeDesignator": ("AttributeId", "DataType")
           for s in ("Subject", "Resource", "Action", "Environment")},
        "VariableDefinition": ("VariableId",),
        "VariableReference": ("VariableId",),
        "AttributeSelector": ("RequestContextPath", "DataType"),
        "AttributeValue": ("DataType",),
        "Function": ("FunctionId",),
        "Apply": ("FunctionId",),
        "Obligation": ("ObligationId", "FulfillOn"),
        "AttributeAssignment": ("AttributeId", "DataType"),
    },
    XACML2_CONTEXT_NS: {
        "Attribute": ("AttributeId", "DataType"),
    },
    XACML3_NS: {
        "PolicySet": ("PolicySetId", "Version", "PolicyCombiningAlgId"),
        "Policy": ("PolicyId", "Version", "RuleCombiningAlgId"),
        "Rule": ("RuleId", "Effect"),
        "Match": ("MatchId",),
        "VariableDefinition": ("VariableId",),
        "VariableReference": ("VariableId",),
        "AttributeDesignator": ("AttributeId", "Category", "DataType", "MustBePresent"),
        "AttributeSelector": ("Category", "Path", "DataType", "MustBePresent"),
        "AttributeValue": ("DataType",),
        "Function": ("FunctionId",),
        "Apply": ("FunctionId",),
        "ObligationExpression": ("ObligationId", "FulfillOn"),
        "AdviceExpression": ("AdviceId", "AppliesTo"),
        "AttributeAssignmentExpression": ("AttributeId",),
        "Request": ("ReturnPolicyIdList", "CombinedDecision"),
        "Attributes": ("Category",),
        "Attribute": ("AttributeId", "IncludeInResult"),
        "AttributesReference": ("ReferenceId",),
    },
}


def _check_required_attributes(root: ET.Element, version: "XACMLVersion") -> None:
    """Refuse a document missing an attribute its XACML schema requires, naming it."""
    for elem in root.iter():
        if not isinstance(elem.tag, str) or not elem.tag.startswith("{"):
            continue
        ns, local = elem.tag[1:].split("}", 1)
        for attribute in _REQUIRED_ATTRIBUTES.get(ns, {}).get(local, ()):
            if elem.get(attribute) is None:
                where = elem.get("RuleId") or elem.get("PolicyId") or elem.get("PolicySetId")
                raise XACMLInvalidSourceError(
                    f"<{local}>{f' {where!r}' if where else ''} has no {attribute} attribute, "
                    f"which XACML {version.value} requires; the document is not valid XACML "
                    f"{version.value}, so there is nothing to convert.")


# How a value is written in the ACAL document model (the JACAL shape), by its ACAL DataType.
# The rule is lossless both ways: the representation alone, or with the DataType its parent
# declares, gives back the exact value and type.
#
# - String: a JSON string, exactly as written (whitespace is part of a string).
# - Boolean: a JSON boolean. XML also spells them 1 and 0.
# - Integer: a JSON integer, or the typed form {"DataType", "Value": "<digits>"} outside
#   -(2**53 - 1) .. 2**53 - 1, where JSON processors stop agreeing on a number's exact value.
# - Double: the typed form, always. A JSON number with a zero fraction (1.0) reads as an
#   integer, and INF and NaN have no JSON number at all.
# - Anything else: the typed form {"DataType", "Value": "<lexical form>"}.
#
# Where the parent declares the DataType (a RequestAttribute's values), the bare form is used:
# the parent already says what the type is. Only the standard full URIs are treated as the
# built-in types; a short identifier such as {integer} keeps the typed form, which is always
# lossless.
_ACAL_DT = "urn:oasis:names:tc:acal:1.0:data-type:"
_DT_STRING = _ACAL_DT + "string"
_DT_BOOLEAN = _ACAL_DT + "boolean"
_DT_INTEGER = _ACAL_DT + "integer"
_DT_DOUBLE = _ACAL_DT + "double"
_MAX_EXACT_JSON_INTEGER = 2**53 - 1
# Types whose XML lexical form ignores leading and trailing whitespace (XSD whiteSpace
# collapse). Every other type keeps its text exactly.
_COLLAPSING_DATATYPES = frozenset(_ACAL_DT + t for t in (
    "boolean", "integer", "double", "date", "time", "dateTime", "anyURI",
    "hexBinary", "base64Binary", "dayTimeDuration", "yearMonthDuration",
))
_XSD_DOUBLE_SPECIALS = frozenset({"INF", "+INF", "-INF", "NaN"})
# The data types ACAL Annex C.2.1 to C.2.4 define by their own syntax.
_NAME_SECTIONS = {"x500Name": 1, "rfc822Name": 2, "ipAddress": 3, "dnsName": 4}
_NAME_DATATYPES = frozenset(_ACAL_DT + t for t in _NAME_SECTIONS)
# The XSD lexical spaces, checked exactly: Python's int() and float() also accept forms such
# as 1_000 and "infinity" that are not valid XML Schema values.
_XSD_INTEGER = re.compile(r"[+-]?[0-9]+")
_XSD_DOUBLE = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?|[+-]?INF|NaN")


def _literal(text: str, data_type: str | None, *, inherited: bool, collapse: bool = True) -> Any:
    """The document-model value for *text* of ACAL *data_type* (None means string).

    *collapse* applies XML Schema's whiteSpace collapse before the lexical check, as XACML 1.0 to
    3.0 did. The XACML 4.0 reader passes False: ACAL takes only the lexical space and mapping
    from XML Schema (Annex C.2.6), and element content must conform to the lexical form
    (XACML 4.0 Section 5.2.3), so " 42" is not an integer there.
    """
    dt = data_type or _DT_STRING
    if dt == _DT_STRING:
        return text
    lexical = text.strip() if collapse and dt in _COLLAPSING_DATATYPES else text
    if dt == _DT_BOOLEAN:
        if lexical in ("true", "1"):
            return True
        if lexical in ("false", "0"):
            return False
        raise XACMLInvalidValueError(f"{text!r} is not a valid boolean (true, false, 1 or 0).")
    if dt == _DT_INTEGER:
        if not _XSD_INTEGER.fullmatch(lexical):
            raise XACMLInvalidValueError(f"{text!r} is not a valid integer.")
        number = int(lexical)
        if abs(number) <= _MAX_EXACT_JSON_INTEGER:
            return number
        return {"DataType": dt, "Value": str(number)}
    if dt == _DT_DOUBLE:
        if not _XSD_DOUBLE.fullmatch(lexical):
            raise XACMLInvalidValueError(f"{text!r} is not a valid double.")
        if inherited and lexical not in _XSD_DOUBLE_SPECIALS:
            return float(lexical)
        return {"DataType": dt, "Value": lexical}
    return lexical if inherited else {"DataType": dt, "Value": lexical}


def _match_expression(fn_id: str | None, value: dict, bag: dict, swapped: bool = False) -> dict:
    """A <Match> as an ACAL expression, with its bag semantics written out.

    A <Match> applies its function to the AttributeValue and each value the designator or
    selector yields, and matches if any of them does. The hub's Target is a plain Boolean
    expression with no implicit bag rule, so the reader states it
    (→ bag-to-single-value-bridging-is-the-readers-job): ``<type>-is-in(value, bag)`` for a
    plain equality, otherwise the match function lifted over the bag, the AttributeValue
    first, as <Match> passes it. Where ACAL swapped the function's arguments (*swapped*), the
    attribute's values come first and the AttributeValue (the pattern) second.
    """
    from . import _bags

    if not fn_id:
        return {"Apply": {"FunctionId": fn_id, "Argument": [value, bag]}}
    datatype = _bags.type_of_function(fn_id)
    equality = datatype is not None and fn_id == f"{_bags.ACAL_FN}{datatype}-equal"
    if swapped:
        return _bags.lift(fn_id, datatype, bag, value, equality=equality)
    return _bags.lift(fn_id, datatype, value, bag, equality=equality)


_TARGET_AND_CONDITION_NOTE = (
    "ACAL rules have no Target, so each rule's Target and Condition became one Condition, joined "
    "with and. XACML makes a rule Indeterminate whenever its Target is Indeterminate; ACAL's and "
    "is false if any argument is false, so where the Target is Indeterminate and the Condition "
    "false, the converted rule is NotApplicable instead: the decision can differ only where the "
    "Target evaluates to Indeterminate.")


def _xsd_collapse(text: str) -> str:
    """XML Schema whiteSpace="collapse" (anyURI, boolean): only tab, newline, carriage return and
    space count as whitespace; other Unicode spaces (U+00A0 and the like) are part of the value."""
    return re.sub(r"[\t\n\r ]+", " ", text).strip("\t\n\r ")


def _merge_request_entity(into: dict, other: dict) -> None:
    """Add *other*'s request attributes to *into*, one RequestEntity of the same category.

    Values join the attribute with the same AttributeId, DataType and Issuer, in order, as
    within one entity (see _request_attribute); other attributes are appended.
    """
    attrs = into.setdefault("RequestAttribute", [])
    for attr in other.get("RequestAttribute", []):
        key = (attr["AttributeId"], attr.get("DataType"), attr.get("Issuer"))
        same = next((a for a in attrs
                     if (a["AttributeId"], a.get("DataType"), a.get("Issuer")) == key), None)
        if same is None:
            attrs.append(attr)
        else:
            same["Value"].extend(attr["Value"])
    if not attrs:
        del into["RequestAttribute"]


def _set_if(d: dict, key: str, value: Any) -> None:
    if value is not None:
        d[key] = value


def _and_exprs(*exprs: dict | None) -> dict | None:
    """AND together whichever of `exprs` are present; None if none are."""
    present = [e for e in exprs if e is not None]
    if not present:
        return None
    if len(present) == 1:
        return present[0]
    return {"Apply": {"FunctionId": _ACAL_AND, "Argument": present}}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def available() -> bool:
    return True


def load(path: str, strict: bool = False, accept_semantic_changes: bool = False,
         for_validation: bool = False) -> dict[str, Any]:
    """Parse an XACML 1.0, 1.1, 2.0, 3.0 or 4.0 file and return a neutral ACAL dict.

    If for_validation=True (validators only), the XACML 4.0 reader keeps what the model rules
    must still check: a <Value> with no DataType and no type known from its position is returned
    as an :class:`UntypedText` string, so a later rule can check its text against the type it
    takes from a context the reader cannot see (a policy or shared variable parameter); and the
    character content of a non-XML <Body> is kept as text, for the Content rules (ACAL 7.36). The
    YAML writer cannot represent UntypedText, so converters leave the flag off.

    If strict=True, every construct converted with a note or a content change raises
    XACMLUnsupportedFeatureError instead. If accept_semantic_changes=True, constructs whose
    results ACAL defines differently in normal evaluation convert with a note instead of
    raising.
    """
    root, in_scope = _parse_with_namespaces(path)
    ns = _extract_ns(root)
    version = _version_for_namespace(ns)
    if version == XACMLVersion.V4_0:
        # The hub: read by the exact inverse of the XACML 4.0 writer
        # (→ xacml4-reader-is-the-writer-inverse).
        from .xacml4 import Reader
        return Reader(in_scope, strict=strict, for_validation=for_validation,
                      source=path).document(root)
    _check_required_attributes(root, version)
    converter = _Converter(ns, version, strict=strict, in_scope=in_scope,
                           accept_semantic_changes=accept_semantic_changes)
    doc = converter.convert_root(root)
    converter.report_identifier_notes()
    return _strip_nulls(doc)


def _parse_with_namespaces(path: str) -> tuple[ET.Element, dict[ET.Element, dict[str, str]]]:
    """Parse, keeping each element's in-scope namespace bindings.

    ElementTree resolves prefixes in tags and then discards the declarations, but an XPath
    `Path` is attribute text whose prefixes resolve against the in-scope namespaces of the
    selector element. YACAL and JACAL have no XML namespaces, so those bindings have to be
    carried across explicitly, and that needs them recorded while parsing.
    """
    in_scope: dict[ET.Element, dict[str, str]] = {}
    stack: list[dict[str, str]] = [{}]
    declared: dict[str, str] = {}
    root = None
    # The file is opened here, not by iterparse: Python 3.15 warns about an iterparse that opened
    # its own file and was not closed explicitly, even one read to the end.
    # Comments and processing instructions are kept while parsing, then removed everywhere but
    # inside an XACML 4.0 <Body>: there they are part of the content's infoset (ACAL Core 7.36),
    # everywhere else the readers never see them.
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    with open(path, "rb") as source:
        for event, item in ET.iterparse(source, events=("start-ns", "start", "end"), parser=parser):
            if event == "start-ns":
                prefix, uri = item
                declared[prefix] = uri
            elif event == "start":
                scope = {**stack[-1], **declared} if declared else stack[-1]
                declared = {}
                stack.append(scope)
                in_scope[item] = scope
                if root is None:
                    root = item
            else:
                stack.pop()
    if root is None:
        raise ValueError(f"Empty XACML document: {path!r}")
    _strip_comments_outside_bodies(root)
    return root, in_scope


_XACML4_BODY = f"{{{XACML4_NS}}}Body"


def _strip_comments_outside_bodies(root: ET.Element) -> None:
    """Remove comments and processing instructions, except below an XACML 4.0 <Body>; the text
    after each removed one joins the text before it."""
    stack = [root]
    while stack:
        elem = stack.pop()
        if elem.tag == _XACML4_BODY:
            continue
        previous = None
        for child in list(elem):
            if child.tag is ET.Comment or child.tag is ET.ProcessingInstruction:
                tail = child.tail or ""
                if previous is None:
                    elem.text = (elem.text or "") + tail
                else:
                    previous.tail = (previous.tail or "") + tail
                elem.remove(child)
            else:
                previous = child
                stack.append(child)


def _version_for_namespace(ns: str) -> XACMLVersion:
    if ns in (XACML1_NS, XACML1_CONTEXT_NS):
        return XACMLVersion.V1_X
    if ns in (XACML2_NS, XACML2_CONTEXT_NS):
        return XACMLVersion.V2_0
    if ns == XACML3_NS:
        return XACMLVersion.V3_0
    if ns == XACML4_NS:
        return XACMLVersion.V4_0
    raise ValueError(f"Unrecognised XACML namespace: {ns!r}")


def detect_version(path: str) -> XACMLVersion:
    """Which XACML version a document is written in, from its namespace.

    XACML 4.0 is the XML serialization of ACAL 1.0 itself; 2.0 and 3.0 are foreign
    dialects that get remapped on import. Callers need the distinction to know which
    capability matrix (if any) applies.
    """
    # Opened here, not by iterparse, so stopping at the first element leaves nothing open
    # (Python 3.15 warns about an iterparse that opened its own file and was not closed).
    with open(path, "rb") as source:
        for _, elem in ET.iterparse(source, events=("start",)):
            return _version_for_namespace(_extract_ns(elem))
    raise ValueError(f"Empty XACML document: {path!r}")


def _strip_nulls(value):
    """Drop keys whose value is None.

    An absent optional XACML attribute (`Version`, `Issuer`, …) reaches the builders as
    None. Emitting it produces `Version:` — a YAML null — and YACAL prohibits nulls
    outright, so the converter would be writing documents that our own yacal-validate
    rejects. Omitting the key is also the more useful failure: a genuinely required field
    then surfaces as "required property missing" rather than as a confusing null error.
    """
    if isinstance(value, dict):
        return {k: _strip_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_strip_nulls(v) for v in value]
    return value


# ---------------------------------------------------------------------------
# Converter
# ---------------------------------------------------------------------------


def _located(kind: str, attribute: str):
    """Record which policy, policy set or rule is being converted, for the notes."""
    def decorate(method):
        @functools.wraps(method)
        def wrapper(self, elem, *args, **kwargs):
            self._where.append(f"{kind} {elem.get(attribute)!r}")
            try:
                return method(self, elem, *args, **kwargs)
            finally:
                self._where.pop()
        return wrapper
    return decorate


def _action_id_designator(arg: Any) -> dict | None:
    """The action category's anyURI action-id designator, if *arg* is one."""
    d = arg.get("AttributeDesignator") if isinstance(arg, dict) else None
    if (isinstance(d, dict) and d.get("AttributeId") == _ACAL_ACTION_ID
            and d.get("Category") == _ACAL_ACTION_CATEGORY and d.get("DataType") == _ACAL_ANYURI_DT):
        return d
    return None


def _rewrite_has_privileges(apply: dict) -> str | None:
    """Rewrite, in place, an anyURI comparison of the HasPrivilegesOfRole value with the action
    category's action-id as ACAL's string form. None if *apply* is not one; otherwise whether the
    rewrite is exact, or differs only where evaluation errors (ERRORS).

    A converted request holds the value as a string and every other action as an anyURI, so the
    rewritten comparison is always string-is-in on a designator that need not find a value:
    - anyURI-is-in (which a <Match> becomes) is exact, unless its designator had MustBePresent,
      which is dropped: it then differs only where the request has no action-id at all;
    - anyURI-equal through anyURI-one-and-only becomes string-is-in too: string-one-and-only
      would be Indeterminate on every request for another action. It differs only where the
      source's one-and-only was Indeterminate (no action-id, or several).
    """
    def literal(arg: Any) -> bool:
        value = arg.get("Value") if isinstance(arg, dict) else None
        return (isinstance(value, dict) and value.get("DataType") == _ACAL_ANYURI_DT
                and value.get("Value") == _XACML_HAS_PRIVILEGES)

    def one_and_only(arg: Any) -> dict | None:
        inner = arg.get("Apply") if isinstance(arg, dict) else None
        if (isinstance(inner, dict) and inner.get("FunctionId") == _ACAL_FN + "anyURI-one-and-only"
                and len(inner.get("Argument") or []) == 1):
            return _action_id_designator(inner["Argument"][0])
        return None

    args = apply.get("Argument") or []
    if len(args) != 2:
        return None
    function = apply.get("FunctionId")
    if function == _ACAL_FN + "anyURI-is-in" and literal(args[0]) and _action_id_designator(args[1]):
        designator = _action_id_designator(args[1])
        tier = ERRORS if designator.get("MustBePresent") else "exact"
    elif function == _ACAL_FN + "anyURI-equal" and literal(args[0]) and one_and_only(args[1]):
        designator, tier = one_and_only(args[1]), ERRORS
    elif function == _ACAL_FN + "anyURI-equal" and literal(args[1]) and one_and_only(args[0]):
        designator, tier = one_and_only(args[0]), ERRORS
    else:
        return None
    for key in ("DataType", "MustBePresent"):
        designator.pop(key, None)
    apply["FunctionId"] = _ACAL_FN + "string-is-in"
    apply["Argument"] = [{"Value": _ACAL_HAS_PRIVILEGES}, {"AttributeDesignator": designator}]
    return tier


class _Converter:
    def __init__(
        self,
        ns: str,
        version: XACMLVersion,
        strict: bool = False,
        in_scope: dict[ET.Element, dict[str, str]] | None = None,
        accept_semantic_changes: bool = False,
    ) -> None:
        self._ns = ns
        self._in_scope = in_scope or {}
        # rewritten local identifier -> the source identifier it came from
        self._local_ids: dict[str, str] = {}
        self._version = version
        self._strict = strict
        # Convert constructs whose results differ in normal evaluation (reported each time),
        # instead of refusing them (→ the tiers in readers/_xacml_identifiers.py).
        self._accept_semantic_changes = accept_semantic_changes
        # XACML identifier -> (what ACAL changed about it, where it is used); one note per
        # identifier, naming every place it occurs.
        self._identifier_notes: dict[str, tuple[str, list[str]]] = {}
        self._where: list[str] = []  # the policies and rule around what is being converted
        # Vendor-namespace functions and algorithms -> where they are used.
        self._extension_uses: dict[str, list[str]] = {}
        # Rules with both a Target and a Condition, which become one Condition (see _rule).
        self._target_and_condition_rules: list[str] = []
        # Quantified variable -> the ACAL data type of its domain's values, while in scope; and
        # defined variable -> the data type of its expression's values (bag or single).
        self._quantified_types: dict[str, str | None] = {}
        self._variable_types: dict[str, str | None] = {}

    def _t(self, name: str) -> str:
        return f"{{{self._ns}}}{name}"

    def _map(self, value: str | None) -> str | None:
        """An XACML identifier as its ACAL one (readers/_xacml_identifiers.py)."""
        if not value:
            return value
        mapping = classify(value)
        if mapping.kind == "unsupported":
            raise XACMLUnsupportedFeatureError(
                f"{value} has no ACAL equivalent: ACAL does not define this XACML "
                f"{'combining algorithm' if 'combining-algorithm' in value else 'function'}, "
                "so there is nothing to convert it to."
            )
        if mapping.note:
            self._semantic_change(mapping.tier, f"{value}: {mapping.note}")
            where = " in ".join(reversed(self._where)) or "the document"
            self._identifier_notes.setdefault(value, (mapping.note, []))[1].append(where)
        return mapping.value

    def _has_privileges_of_role(self, policy: dict) -> dict:
        """The RBAC HasPrivilegesOfRole action value, in a converted policy, as ACAL's.

        ACAL's value is a string where XACML's was an anyURI, so what compares it changes too: a
        comparison with the action category's action-id is rewritten (_rewrite_has_privileges),
        and any other use of the value is refused. A converted request holds the value as a string
        and other actions as anyURI, so in a policy that uses the value, any other read of
        action-id as anyURI sees no value on a HasPrivilegesOfRole query, where the source saw
        one: unless it is the bag of an anyURI-is-in, which finds no match either way, that can
        decide differently in normal evaluation.
        """
        uses: dict[str, list[str]] = {"exact": [], ERRORS: []}
        readers: list[str] = []

        def place(where: list[str]) -> str:
            return " in ".join(reversed(where)) or "the policy"

        def walk(node: Any, where: list[str]) -> None:
            if isinstance(node, list):
                for item in node:
                    walk(item, where)
                return
            if not isinstance(node, dict):
                return
            if "PolicyId" in node:
                where = [*where, f"policy {node['PolicyId']!r}"]
            elif "Effect" in node and "Id" in node:
                where = [*where, f"rule {node['Id']!r}"]
            if node.get("Value") == _XACML_HAS_PRIVILEGES:
                raise XACMLUnsupportedFeatureError(
                    f"{_XACML_HAS_PRIVILEGES} is used in {place(where)} other than as an anyURI "
                    "compared, by anyURI-equal or anyURI-is-in, with the action-id of the action "
                    "category. The ACAL RBAC Profile replaces it with a string value, and only "
                    "that comparison is known to convert, so it is refused here.")
            apply = node.get("Apply")
            if isinstance(apply, dict):
                tier = _rewrite_has_privileges(apply)
                if tier:
                    uses[tier].append(place(where))
            for value in node.values():
                walk(value, where)

        def find_readers(node: Any, where: list[str], safe: bool = False) -> None:
            if isinstance(node, list):
                for item in node:
                    find_readers(item, where)
                return
            if not isinstance(node, dict):
                return
            if "PolicyId" in node:
                where = [*where, f"policy {node['PolicyId']!r}"]
            elif "Effect" in node and "Id" in node:
                where = [*where, f"rule {node['Id']!r}"]
            designator = _action_id_designator(node)
            if designator is not None and not (safe and not designator.get("MustBePresent")):
                readers.append(place(where))
            apply = node.get("Apply")
            if isinstance(apply, dict) and apply.get("FunctionId") == _ACAL_FN + "anyURI-is-in":
                args = apply.get("Argument") or []
                for i, arg in enumerate(args):
                    find_readers(arg, where, safe=(i == 1 and len(args) == 2))
                for key, value in apply.items():
                    if key != "Argument":
                        find_readers(value, where)
                for key, value in node.items():
                    if key != "Apply":
                        find_readers(value, where)
                return
            for value in node.values():
                find_readers(value, where)

        walk(policy, [])
        if not (uses["exact"] or uses[ERRORS]):
            return policy
        every = uses["exact"] + uses[ERRORS]
        summary = (f"{_HAS_PRIVILEGES_NOTE}, and its comparison with action-id became string-is-in "
                   f"({len(every)} use{'s' if len(every) > 1 else ''}: {'; '.join(every)}).")
        if uses[ERRORS]:
            message = (f"{summary} In {'; '.join(uses[ERRORS])}, the source's comparison was "
                       "Indeterminate where the request had no action-id, or (through "
                       "anyURI-one-and-only) several; the converted one is false or true there.")
            self._semantic_change(ERRORS, message)
            warnings.warn(message, UserWarning, stacklevel=3)
        else:
            self._content_change(summary)
        find_readers(policy, [])
        if readers:
            message = (
                f"This policy uses {_XACML_HAS_PRIVILEGES}, which converts to a string value, and "
                f"also reads the action-id as anyURI other than as the bag of an anyURI-is-in "
                f"without MustBePresent ({'; '.join(readers)}). On a HasPrivilegesOfRole query that "
                "read sees no action-id, where the source saw the anyURI value.")
            self._semantic_change(RESULTS, message)
            warnings.warn(message, UserWarning, stacklevel=3)
        return policy

    def _block_names(self, policy: dict) -> dict:
        """Literal regular expressions that use a Unicode 3.1 block name ACAL's Unicode does not
        define, written in current names (``_regex_blocks``): a content change, refused under
        --strict."""
        def report(old: str, new: str) -> None:
            msg = block_note(old, new)
            if self._strict:
                raise XACMLUnsupportedFeatureError(f"{msg} Refused under --strict.")
            warnings.warn(ContentChangeWarning(msg, "regular expression", old, new), stacklevel=4)

        def leftover(text: str) -> None:
            msg = leftover_note(text)
            if self._strict:
                raise XACMLUnsupportedFeatureError(f"{msg} Refused under --strict.")
            warnings.warn(msg, UserWarning, stacklevel=4)
        try:
            rewrite_policy(policy, report, leftover)
        except SupersededBlockError as exc:
            raise XACMLUnsupportedFeatureError(str(exc)) from None
        return policy

    def _name_value(self, text: str, data_type: str | None) -> str:
        """The text of an x500Name, rfc822Name, ipAddress or dnsName value as ACAL needs it: in
        its type's lexical space (ACAL Annex C.2.1 to C.2.4), which the validators check.

        An x500Name in the forms RFC 1779 and RFC 2253 allowed (spaces around separators or at
        the ends, ";" between RDNs) is written in RFC 4514 form, reported as a content change and
        refused under --strict. Any other value outside its type's lexical space is refused."""
        if data_type not in _NAME_DATATYPES:
            return text
        local = data_type[len(_ACAL_DT):]
        if local == "x500Name":
            rewritten = legacy_to_rfc4514(text)
            if rewritten is None:
                raise XACMLInvalidValueError(
                    f"{text!r} is not a valid x500Name (an RFC 4514 distinguished name, ACAL Annex C.2.1).")
            if rewritten != text:
                msg = (f"The x500Name {text!r} is not in RFC 4514's form, which ACAL requires "
                       f"(Annex C.2.1); it was written as {rewritten!r}. x500Name-equal compares "
                       "the two alike; string-from-x500Name and x500Name-regexp-match see the new "
                       "string.")
                if self._strict:
                    raise XACMLUnsupportedFeatureError(f"{msg} Refused under --strict.")
                warnings.warn(ContentChangeWarning(msg, "x500Name value", text, rewritten), stacklevel=3)
            return rewritten
        if lexical_problem(text, data_type):
            raise XACMLInvalidValueError(
                f"{text!r} is not a valid {local} (ACAL Annex C.2.{_NAME_SECTIONS[local]}).")
        return text

    def _content_change(self, message: str) -> None:
        """Report a rewrite that keeps what the source meant: a note, or refused under --strict."""
        if self._strict:
            raise XACMLUnsupportedFeatureError(f"{message} Refused under --strict.")
        warnings.warn(message, UserWarning, stacklevel=3)

    def _semantic_change(self, tier: str | None, message: str) -> None:
        """Gate a construct that may decide differently from the source.

        ``errors``: the decision can differ only where evaluation errors; converted, with a
        note (the caller reports it). ``results``: it can differ in normal evaluation; refused
        unless semantic changes are accepted. --strict refuses both.
        """
        if self._strict:
            raise XACMLUnsupportedFeatureError(
                f"{message} Refused under --strict: the converted policy may decide differently.")
        if tier == RESULTS and not self._accept_semantic_changes:
            raise XACMLUnsupportedFeatureError(
                f"{message} The converted policy can decide differently in normal evaluation, so "
                "it is refused; --accept-semantic-changes converts it and reports the change.")

    def _operation(self, value: str | None) -> str | None:
        """A function or combining-algorithm identifier, as ACAL's. One in a vendor's own namespace
        is kept as written and noted, naming each use; --strict refuses it, as anything not
        converted exactly."""
        mapped = self._ident(value)
        if value and classify(value).kind == "kept":
            self._semantic_change(None, f"{value} {_EXTENSION_NOTE}")
            where = " in ".join(reversed(self._where)) or "the document"
            self._extension_uses.setdefault(value, []).append(where)
        return mapped

    def report_identifier_notes(self) -> None:
        """One conversion note per XACML identifier ACAL redefined or removed, naming each use."""
        if self._target_and_condition_rules:
            n = len(self._target_and_condition_rules)
            warnings.warn(f"{n} rule{'' if n == 1 else 's'} with both a Target and a Condition "
                          f"({'; '.join(self._target_and_condition_rules)}). "
                          f"{_TARGET_AND_CONDITION_NOTE}", UserWarning, stacklevel=3)
        for value, places in self._extension_uses.items():
            counts: dict[str, int] = {}
            for place in places:
                counts[place] = counts.get(place, 0) + 1
            uses = "; ".join(f"{place} (x{n})" if n > 1 else place for place, n in counts.items())
            warnings.warn(f"{value} ({len(places)} use{'' if len(places) == 1 else 's'}: "
                          f"{uses}) {_EXTENSION_NOTE}", UserWarning, stacklevel=3)
        for value, (note, places) in self._identifier_notes.items():
            counts: dict[str, int] = {}
            for place in places:
                counts[place] = counts.get(place, 0) + 1
            uses = "; ".join(f"{place} (x{n})" if n > 1 else place for place, n in counts.items())
            warnings.warn(f"{value} was converted to its ACAL namesake ({len(places)} use"
                          f"{'' if len(places) == 1 else 's'}: {uses}). {note}",
                          UserWarning, stacklevel=3)

    def _ident(self, value: str | None) -> str | None:
        mapped = self._map(value)
        self._require_uri(mapped, value)
        return mapped

    def _shared(self, value: str | None) -> str | None:
        """A category or notice id: mapped, but a relative one is kept here and qualified
        after reading, with requests in mind (readers/_shared_ids.py)."""
        return self._map(value)

    def _policy_id(self, value: str | None) -> str | None:
        """A PolicyId or reference: kept as written. A relative one (XACML typed it xs:anyURI,
        so `root` is allowed) is qualified with the policy id base after reading, and every
        reference with it, by the same function (readers/_policy_ids.py)."""
        return value

    def _attribute_id(self, value: str | None) -> str | None:
        """An AttributeId: remapped, but not checked here. A relative one (XACML 2.0/3.0
        allowed `role`) is qualified with a base after reading, like ALFA's, and reported."""
        return self._map(value)

    def _dt(self, value: str | None) -> str | None:
        self._require_uri(self._map(value), value)
        return optional_datatype(value)

    def _require_uri(self, mapped: str | None, raw: str | None) -> None:
        """XACML 2.0/3.0 typed identifiers as xs:anyURI, which admits relative values such as
        `role`, compared as plain strings. ACAL identifiers are absolute URIs, so a relative
        one other than an AttributeId (which is qualified automatically) is refused."""
        if mapped and not is_valid_identifier_uri(mapped):
            raise XACMLUnsupportedFeatureError(
                f"Identifier {raw!r} is not a valid absolute URI. XACML {self._version.value} "
                "compared it as a plain string; ACAL identifiers are absolute URIs. Give it "
                "one in the source (attribute ids alone are qualified automatically)."
            )

    def _local_id(self, value: str | None, what: str) -> str | None:
        """A rule Id or VariableId, rewritten to fit ACAL's LocalIdentifierType if it must be.

        XACML 2.0/3.0 typed these as xs:string, and RuleIds are often URNs. The rewrite is the
        shared one (`to_local_id`): `urn:example:rules:permit` reads
        `urn.example.rules.permit`. Nothing in XACML or ACAL refers to a rule by its Id, and
        every VariableReference is rewritten the same way as its definition, so the rewrite
        does not change a decision; it is reported because the label a person reads in a log
        has changed.
        """
        if value is None or LOCAL_ID_RE.match(value):
            return value
        rewritten = to_local_id(value)
        previous = self._local_ids.get(rewritten)
        if previous is not None and previous != value:
            raise XACMLUnsupportedFeatureError(
                f"{what} {value!r} and {previous!r} both become {rewritten!r} when rewritten "
                "to an ACAL local identifier. Rename one of them."
            )
        if previous is None:
            self._local_ids[rewritten] = value
            msg = (
                f"{what} {value!r} is not a valid ACAL local identifier; it was rewritten "
                f"to {rewritten!r}."
            )
            if self._strict:
                raise XACMLUnsupportedFeatureError(msg)
            kind = {"RuleId": "rule id", "VariableId": "variable id"}.get(what, what)
            warnings.warn(ContentChangeWarning(msg, kind, value, rewritten), stacklevel=2)
        return rewritten

    def _text(self, parent: ET.Element, child_name: str) -> str | None:
        child = parent.find(self._t(child_name))
        if child is not None and child.text:
            return child.text.strip()
        return None

    # -----------------------------------------------------------------------
    # Root dispatch
    # -----------------------------------------------------------------------

    def convert_root(self, root: ET.Element) -> dict:
        name = _local(root)
        if name == "Policy":
            return {"Policy": self._block_names(self._has_privileges_of_role(self._policy(root)))}
        if name == "PolicySet":
            # XACML 2.0 and 3.0 PolicySet maps to ACAL Policy (ACAL 1.0 absorbed PolicySet)
            return {"Policy": self._block_names(
                self._has_privileges_of_role(self._policyset(root)))}
        if name == "Request":
            return {"Request": self._request(root)}
        if name == "Response":
            raise XACMLUnsupportedFeatureError(
                f"XACML {self._version.value} <Response> conversion is not implemented in "
                "acal-convert."
            )
        raise ValueError(f"Unsupported root element: {name!r} for XACML {self._version.value}")

    # -----------------------------------------------------------------------
    # Policy (XACML 2.0/3.0/4.0)
    # -----------------------------------------------------------------------

    def _version_attr(self, elem: ET.Element) -> str:
        if self._version == XACMLVersion.V1_X:
            return self._version_xacml1()
        return self._version_attr_xacml2(elem)

    def _version_xacml1(self) -> str:
        """XACML 1.x has no policy versions; ACAL requires one. Its successor's default for
        an absent Version, 1.0, is used, and said once per document."""
        if not getattr(self, "_version_noted", False):
            self._version_noted = True
            warnings.warn(
                "XACML 1.x policies carry no Version, which ACAL requires; each was given "
                "Version 1.0, the value XACML 2.0 gives a policy that states none. References "
                "in XACML 1.x name no version, so they still select these policies.",
                UserWarning, stacklevel=3)
        return "1.0"

    def _version_attr_xacml2(self, elem: ET.Element) -> str:
        """Policy/PolicySet Version, applying the XACML 2.0 schema default.

        ACAL requires Version. XACML 2.0 declares it optional with a schema default of "1.0",
        so an absent attribute *means* 1.0 and supplying it is faithful, not invented. XACML
        3.0 requires it; a 3.0 document without one is refused before this is reached.
        """
        return elem.get("Version", "1.0")

    @_located("policy", "PolicyId")
    def _policy(self, elem: ET.Element) -> dict:
        # XACML 3.0 scopes a VariableDefinition to its Policy: start each with no known types,
        # so a variable another policy defined cannot lend its type. A reference read before its
        # own definition has no known type either, which _entity_source treats as unproven.
        outer, self._variable_types = self._variable_types, {}
        try:
            return self._policy_body(elem)
        finally:
            self._variable_types = outer

    def _policy_body(self, elem: ET.Element) -> dict:
        p: dict = {}
        _set_if(p, "PolicyId", self._policy_id(elem.get("PolicyId")))
        _set_if(p, "Version", self._version_attr(elem))
        _set_if(p, "CombiningAlgId", self._operation(elem.get("RuleCombiningAlgId")))
        _set_if(p, "Description", self._text(elem, "Description"))
        _set_if(p, "MaxDelegationDepth", _int_attr(elem, "MaxDelegationDepth"))
        issuers = elem.findall(self._t("PolicyIssuer"))
        if len(issuers) > 1:
            raise XACMLUnsupportedFeatureError(
                f"<{_local(elem)}> has {len(issuers)} <PolicyIssuer> elements; XACML 3.0 allows one.")
        issuer = issuers[0] if issuers else None
        if issuer is not None:
            p["PolicyIssuer"] = self._policy_issuer(issuer)
        _set_if(p, "PolicyDefaults", self._policy_defaults(elem, "PolicyDefaults"))

        target = elem.find(self._t("Target"))
        if target is not None:
            _set_if(p, "Target", self._target(target))

        var_defs = [self._variable_definition(v)
                    for v in elem.findall(self._t("VariableDefinition"))]
        _set_if(p, "VariableDefinition", var_defs or None)

        combiner = self._policy_combiner_input(elem)
        _set_if(p, "CombinerInput", combiner or None)

        notices = self._notice_expressions(elem)
        _set_if(p, "NoticeExpression", notices or None)

        return p

    # XACML 3.0 PolicySet → ACAL Policy (Policy absorbs PolicySet per ACAL 1.0)
    @_located("policy set", "PolicySetId")
    def _policyset(self, elem: ET.Element) -> dict:
        p: dict = {}
        _set_if(p, "PolicyId", self._policy_id(elem.get("PolicySetId")))
        _set_if(p, "Version", self._version_attr(elem))
        _set_if(p, "CombiningAlgId", self._operation(elem.get("PolicyCombiningAlgId")))
        _set_if(p, "Description", self._text(elem, "Description"))
        _set_if(p, "MaxDelegationDepth", _int_attr(elem, "MaxDelegationDepth"))
        issuers = elem.findall(self._t("PolicyIssuer"))
        if len(issuers) > 1:
            raise XACMLUnsupportedFeatureError(
                f"<{_local(elem)}> has {len(issuers)} <PolicyIssuer> elements; XACML 3.0 allows one.")
        issuer = issuers[0] if issuers else None
        if issuer is not None:
            p["PolicyIssuer"] = self._policy_issuer(issuer)
        _set_if(p, "PolicyDefaults", self._policy_defaults(elem, "PolicySetDefaults"))

        target = elem.find(self._t("Target"))
        if target is not None:
            _set_if(p, "Target", self._target(target))

        combiner = self._policyset_combiner_input(elem)
        _set_if(p, "CombinerInput", combiner or None)

        notices = self._notice_expressions(elem)
        _set_if(p, "NoticeExpression", notices or None)

        return p

    def _policy_defaults(self, policy_elem: ET.Element, element_name: str) -> list | None:
        """The policy's XPath defaults, as ACAL `PolicyDefaults`.

        XACML 2.0/3.0 carry them in <PolicyDefaults> (<PolicySetDefaults> on a PolicySet)
        whose only child is <XPathVersion>.

        The version matters even though it is a single field: in ACAL a selector's Path takes
        its XPath version from the nearest enclosing XPathPolicyDefaults and is Indeterminate
        without one, so a selector converted without its defaults is valid but dead.
        """
        defaults = policy_elem.find(self._t(element_name))
        for child in (defaults if defaults is not None else []):
            if _local(child) != "XPathVersion":
                raise XACMLUnsupportedFeatureError(
                    f"<{_local(child)}> inside <{element_name}> is not a recognised child element."
                )
        version = self._text(defaults, "XPathVersion") if defaults is not None else None
        if version is None and self._version in _BEFORE_3 \
                and self._uses_xpath(policy_elem):
            # XACML 2.0 knows only XPath 1.0, so an undeclared version is XPath 1.0; ACAL
            # needs the declaration for a selector to be evaluated at all.
            version = _XPATH10
        if version is None:
            return None
        if version == _XACML_XPATH20:
            return [{"XPathPolicyDefaults": {"XPathVersion": _ACAL_XPATH20}}]
        if not self._uses_xpath(policy_elem):
            # The declaration governs nothing, so dropping it loses nothing and the output
            # declares no XPath version it cannot support. Many XACML 2.0/3.0 policies carry
            # an XPath 1.0 declaration as boilerplate.
            return None
        if version in _XPATH10_IDS:
            self._check_xpath10(policy_elem)
            warnings.warn(
                f"<XPathVersion> {version} (XPath 1.0) was converted to XPath 2.0, which ACAL "
                "supports and 1.0 is not: every XPath expression it governs is a location path "
                "that selects the same nodes under XPath 2.0 on untyped Content (a schema-typed "
                "Content could compare a string test's values differently).",
                UserWarning, stacklevel=2,
            )
            return [{"XPathPolicyDefaults": {"XPathVersion": _ACAL_XPATH20}}]
        raise XACMLUnsupportedFeatureError(
            f"<XPathVersion> {version!r} is not an XPath version identifier XACML "
            f"{self._version.value} defines."
        )

    _DEFAULTS_ELEMENTS = ("PolicyDefaults", "PolicySetDefaults")

    def _uses_xpath(self, policy_elem: ET.Element) -> bool:
        """Whether anything this policy's XPath declaration governs uses XPath.

        A nested policy with its own XPath declaration is governed by that one, not by this.
        """
        def declares_own(elem: ET.Element) -> bool:
            return any(d.find(self._t("XPathVersion")) is not None
                       for name in self._DEFAULTS_ELEMENTS
                       for d in elem.findall(self._t(name)))

        def walk(elem: ET.Element) -> bool:
            for child in elem:
                name = _local(child)
                if name in ("Policy", "PolicySet") and declares_own(child):
                    continue
                if name in self._DEFAULTS_ELEMENTS:
                    continue
                if name == "AttributeSelector":
                    return True
                if any(":function:xpath-node-" in (child.get(a) or "")
                       for a in ("FunctionId", "MatchId")):
                    return True
                if (child.get("DataType") or "").endswith("xpathExpression"):
                    return True
                if walk(child):
                    return True
            return False

        return walk(policy_elem)

    def _check_xpath10(self, policy_elem: ET.Element) -> None:
        """Refuse an XPath 1.0 declaration unless every expression it governs means the same
        under XPath 2.0 (readers/_xpath10.py).

        Selector paths are in the policy and can be checked. An xpathExpression handed to an
        XPath function comes from the request at evaluation time, so it cannot.
        """
        from ._xpath10 import difference

        def declares_own(elem: ET.Element) -> bool:
            return any(d.find(self._t("XPathVersion")) is not None
                       for name in self._DEFAULTS_ELEMENTS for d in elem.findall(self._t(name)))

        def walk(elem: ET.Element) -> None:
            for child in elem:
                name = _local(child)
                if name in ("Policy", "PolicySet") and declares_own(child):
                    continue
                if name in self._DEFAULTS_ELEMENTS:
                    continue
                if name == "AttributeSelector" and child.get("RequestContextPath") is not None:
                    # An XACML 1.0/2.0 selector: its path is over the whole request context,
                    # and converting it raises its own refusal, which says so.
                    continue
                if name == "AttributeSelector":
                    found = difference(child.get("Path") or "")
                    if found:
                        raise XACMLUnsupportedFeatureError(
                            f"The policy declares XPath 1.0, and the selector Path "
                            f"{child.get('Path')!r} uses {found}, which XPath 2.0 (the oldest "
                            "version ACAL supports) may evaluate differently. Rewrite it for "
                            "XPath 2.0 and declare that version."
                        )
                if name == "AttributeValue" and (child.get("DataType") or "").endswith("xpathExpression"):
                    found = difference((child.text or "").strip())
                    if found:
                        raise XACMLUnsupportedFeatureError(
                            f"The policy declares XPath 1.0, and the xpathExpression "
                            f"{(child.text or '').strip()!r} uses {found}, which XPath 2.0 (the "
                            "oldest version ACAL supports) may evaluate differently. Rewrite it "
                            "for XPath 2.0 and declare that version."
                        )
                elif (child.get("DataType") or "").endswith("xpathExpression"):
                    raise XACMLUnsupportedFeatureError(
                        "The policy declares XPath 1.0 and evaluates XPath expressions that "
                        "arrive in the request (xpathExpression values). They cannot be checked "
                        "here, and XPath 2.0, the oldest version ACAL supports, may evaluate "
                        "them differently. Declare XPath 2.0 in the source once the requests' "
                        "expressions are known to be XPath 2.0."
                    )
                walk(child)

        walk(policy_elem)

    # Children of a Policy element that are handled elsewhere and are not combiner inputs.
    # "Obligations" is the XACML 2.0 name; "ObligationExpressions" is XACML 3.0.
    _POLICY_NON_COMBINER_CHILDREN = frozenset({
        "Description", "PolicyIssuer", "PolicyDefaults", "Target", "VariableDefinition",
        "Obligations", "ObligationExpressions", "AdviceExpressions",
    })

    def _policy_combiner_input(self, policy_elem: ET.Element) -> list:
        items = []
        for child in policy_elem:
            name = _local(child)
            if name == "Rule":
                items.append({"Rule": self._rule(child)})
            elif name == "Policy":
                items.append({"Policy": self._policy(child)})
            elif name == "PolicySet":
                items.append({"Policy": self._policyset(child)})
            elif name in ("PolicyIdReference", "PolicySetIdReference"):
                items.append({"PolicyReference": self._policy_id_ref(child)})
            elif name in ("CombinerParameters", "RuleCombinerParameters"):
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is no longer supported in ACAL 1.0. "
                    "Please contact the XACML TC for help. "
                    "You may consider re-designing your combining algorithm without CombinerParameters."
                )
            elif name not in self._POLICY_NON_COMBINER_CHILDREN:
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is not a recognised child element of <Policy>. "
                    "If this is a valid XACML construct, it is not yet implemented in acal-convert."
                )
        return items

    # Children of a PolicySet element that are handled elsewhere and are not combiner inputs.
    # "Obligations" is the XACML 2.0 name, as for a Policy.
    _POLICYSET_NON_COMBINER_CHILDREN = frozenset({
        "Description", "PolicyIssuer", "PolicySetDefaults", "Target",
        "Obligations", "ObligationExpressions", "AdviceExpressions",
    })

    def _policyset_combiner_input(self, elem: ET.Element) -> list:
        items = []
        for child in elem:
            name = _local(child)
            if name == "Policy":
                items.append({"Policy": self._policy(child)})
            elif name == "PolicySet":
                items.append({"Policy": self._policyset(child)})
            elif name == "PolicyIdReference":
                items.append({"PolicyReference": self._policy_id_ref(child)})
            elif name == "PolicySetIdReference":
                items.append({"PolicyReference": self._policy_id_ref(child)})
            elif name in ("CombinerParameters", "PolicyCombinerParameters"):
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is no longer supported in ACAL 1.0. "
                    "Please contact the XACML TC for help. "
                    "You may consider re-designing your combining algorithm without CombinerParameters."
                )
            elif name not in self._POLICYSET_NON_COMBINER_CHILDREN:
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is not a recognised child element of <PolicySet>. "
                    "If this is a valid XACML construct, it is not yet implemented in acal-convert."
                )
        return items

    def _policy_id_ref(self, elem: ET.Element) -> dict:
        for attr in ("EarliestVersion", "LatestVersion"):
            if elem.get(attr) is not None:
                raise XACMLUnsupportedFeatureError(
                    f"The '{attr}' attribute on <{_local(elem)}> is no longer supported in ACAL 1.0. "
                    "Alternatives: use an explicit Version, a version pattern in the Version attribute, "
                    "or encode version constraints in the PolicyId URI (e.g. as query or matrix parameters)."
                )
        # PolicyReferenceType (a PatternMatchIdReferenceType) uses "Id", not "PolicyId" —
        # the latter belongs to PolicyType/PolicySetType, the thing being referenced, not the
        # reference itself.
        ref: dict = {"Id": self._policy_id((elem.text or "").strip())}
        _set_if(ref, "Version", elem.get("Version"))
        return ref

    def _condition_xacml2(self, elem: ET.Element) -> dict | None:
        """Convert an XACML 1.x/2.0 <Condition> to an expression.

        In XACML 1.x the Condition element itself is an implicit Apply (its schema type is
        ApplyType): it carries a FunctionId and its child elements are the arguments. In XACML
        2.0 and later it wraps one expression.
        """
        if elem.get("FunctionId") is None:
            return self._expr_child(elem)  # malformed 2.0 or 3.0 document
        # An implicit Apply: read exactly as an <Apply>, so it gets the same argument swaps,
        # higher-order rewrites and XPath lifting.
        return self._apply(elem)

    # -----------------------------------------------------------------------
    # Rule
    # -----------------------------------------------------------------------

    # Every child element a <Rule> may legally carry, across all supported versions.
    # Anything outside this set is rejected rather than ignored: a Rule child that is
    # read by no branch below would otherwise be dropped in silence, and a dropped
    # Rule child can change which requests the rule applies to.
    _RULE_KNOWN_CHILDREN = frozenset({
        "Description", "Target", "Condition", "VariableDefinition",
        "Obligations", "ObligationExpressions", "AdviceExpressions",
    })

    @_located("rule", "RuleId")
    def _rule(self, elem: ET.Element) -> dict:
        r: dict = {}
        _set_if(r, "Id", self._local_id(elem.get("RuleId"), "RuleId"))
        _set_if(r, "Effect", elem.get("Effect"))
        _set_if(r, "Description", self._text(elem, "Description"))

        for child in elem:
            name = _local(child)
            if name not in self._RULE_KNOWN_CHILDREN:
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is not a recognised child element of <Rule>. "
                    "If this is a valid XACML construct, it is not yet implemented in acal-convert."
                )

        # RuleType has no Target property in the ACAL 1.0 spec — only PolicyType does. (XACML
        # 4.0 is read by xacml4.py, which refuses a Rule-level Target.)
        # A Rule applies iff its Target matches AND its Condition is true, so a Rule-level
        # Target is AND'd into Condition rather than emitted as its own key; a bare
        # `rule["Target"]` produced a document our own validator rejects (and, worse, one a
        # spec-faithful consumer would have to reject or silently ignore — turning "permit
        # doctors" back into "permit everyone", the exact bug this was meant to fix).
        target = elem.find(self._t("Target"))
        target_expr = self._target(target) if target is not None else None

        var_defs = [self._variable_definition(v)
                    for v in elem.findall(self._t("VariableDefinition"))]
        _set_if(r, "VariableDefinition", var_defs or None)

        cond = elem.find(self._t("Condition"))
        condition_expr = None
        if cond is not None:
            if self._version in _BEFORE_3:
                condition_expr = self._condition_xacml2(cond)
            else:
                condition_expr = self._expr_child(cond)

        if target_expr is not None and condition_expr is not None:
            # XACML makes a rule Indeterminate whenever its Target is Indeterminate, whatever its
            # Condition. ACAL's `and` is false when any argument is false (Annex C.3.5), so where
            # the Target is Indeterminate and the Condition false, the rule is NotApplicable
            # instead. A target alone, or a Target that matches or not, converts exactly.
            self._semantic_change(ERRORS, _TARGET_AND_CONDITION_NOTE)
            self._target_and_condition_rules.append(" in ".join(reversed(self._where)))
        _set_if(r, "Condition", _and_exprs(target_expr, condition_expr))

        notices = self._notice_expressions(elem)
        _set_if(r, "NoticeExpression", notices or None)

        return r

    # -----------------------------------------------------------------------
    # Target
    # -----------------------------------------------------------------------

    def _target(self, elem: ET.Element) -> dict | None:
        if self._version in _BEFORE_3:
            return self._target_xacml2(elem)
        return self._target_xacml3(elem)

    def _target_xacml2(self, elem: ET.Element) -> dict | None:
        """Convert XACML 2.0 Subjects/Resources/Actions/Environments to an Apply tree.

        Each section that contains items contributes one AND clause.  Multiple
        items within a section (e.g. two <Subject> blocks) are OR'd — any one
        of them must match.  Absent or empty sections impose no constraint.
        """
        clauses = []
        for section_tag, item_tag, match_tag in _XACML2_SECTIONS:
            section = elem.find(self._t(section_tag))
            if section is None:
                continue
            items = section.findall(self._t(item_tag))
            if not items:
                continue
            item_exprs = [self._xacml2_item(item, match_tag) for item in items]
            item_exprs = [e for e in item_exprs if e is not None]
            if not item_exprs:
                continue
            if len(item_exprs) == 1:
                clauses.append(item_exprs[0])
            else:
                clauses.append({"Apply": {"FunctionId": _ACAL_OR, "Argument": item_exprs}})

        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"Apply": {"FunctionId": _ACAL_AND, "Argument": clauses}}

    def _xacml2_item(self, item_elem: ET.Element, match_tag: str) -> dict | None:
        """Convert a single Subject/Resource/Action/Environment to a boolean expression."""
        matches = item_elem.findall(self._t(match_tag))
        match_exprs = [self._xacml2_match(m) for m in matches]
        match_exprs = [e for e in match_exprs if e is not None]
        if not match_exprs:
            return None
        if len(match_exprs) == 1:
            return match_exprs[0]
        return {"Apply": {"FunctionId": _ACAL_AND, "Argument": match_exprs}}

    def _xacml2_match(self, elem: ET.Element) -> dict | None:
        """Convert a XACML 2.0 *Match element to an Apply expression."""
        self._reject_xpath_function(elem.get("MatchId"))
        fn_id = self._operation(elem.get("MatchId"))
        swapped = _arguments_swapped(elem.get("MatchId"))
        av = elem.find(self._t("AttributeValue"))
        arg0 = self._attribute_value(av)

        # Try each specialized designator type first, then generic.
        for desig_name in (
            "SubjectAttributeDesignator", "ResourceAttributeDesignator",
            "ActionAttributeDesignator", "EnvironmentAttributeDesignator",
            "AttributeDesignator",
        ):
            ad = elem.find(self._t(desig_name))
            if ad is not None:
                arg1 = {"AttributeDesignator": self._xacml2_attr_desig(ad, desig_name)}
                break
        else:
            as_ = elem.find(self._t("AttributeSelector"))
            arg1 = self._selector(as_) if as_ is not None else {"Value": None}

        return _match_expression(fn_id, arg0, arg1, swapped)

    def _xacml2_attr_desig(self, elem: ET.Element, desig_name: str) -> dict:
        """Convert a XACML 2.0 specialized AttributeDesignator to generic form."""
        if desig_name == "SubjectAttributeDesignator":
            raw_cat = elem.get("SubjectCategory", _XACML2_SUBJECT_DEFAULT)
            category = self._ident(raw_cat)
        elif desig_name in _XACML2_DESIG_CATEGORY:
            category = _XACML2_DESIG_CATEGORY[desig_name]  # already an ACAL URN
        else:
            category = self._shared(elem.get("Category"))
        d: dict = {
            "Category": category,
            "AttributeId": self._attribute_id(elem.get("AttributeId")),
        }
        _set_if(d, "DataType", self._dt(elem.get("DataType")))
        if _bool_attr(elem, "MustBePresent"):
            d["MustBePresent"] = True
        _set_if(d, "Issuer", self._issuer(elem.get("Issuer"), "An <AttributeDesignator>"))
        return d

    @staticmethod
    def _issuer(value: str | None, where: str) -> str | None:
        """An Issuer, kept as written. One ACAL cannot hold (XACML allowed any string; ACAL
        types Issuer as an XML Name) is encoded after reading (readers/_shared_ids.py)."""
        del where
        return value

    def _target_xacml3(self, elem: ET.Element) -> dict | None:
        """Convert XACML 3.0 AnyOf/AllOf/Match to a boolean Apply tree.

        XACML 3.0 section 7.7: a Target matches when every AnyOf matches (a conjunction); an
        AnyOf matches when any of its AllOfs does; an AllOf, when all of its Matches do.
        """
        anyof_elems = elem.findall(self._t("AnyOf"))
        if not anyof_elems:
            return None
        anyof_exprs = [self._anyof(ao) for ao in anyof_elems]
        if len(anyof_exprs) == 1:
            return anyof_exprs[0]
        return {"Apply": {"FunctionId": _ACAL_AND, "Argument": anyof_exprs}}

    def _anyof(self, elem: ET.Element) -> dict:
        allof_elems = elem.findall(self._t("AllOf"))
        allof_exprs = [self._allof(ao) for ao in allof_elems]
        if len(allof_exprs) == 1:
            return allof_exprs[0]
        return {"Apply": {"FunctionId": _ACAL_OR, "Argument": allof_exprs}}

    def _allof(self, elem: ET.Element) -> dict:
        match_elems = elem.findall(self._t("Match"))
        match_exprs = [self._match(m) for m in match_elems]
        if len(match_exprs) == 1:
            return match_exprs[0]
        return {"Apply": {"FunctionId": _ACAL_AND, "Argument": match_exprs}}

    def _match(self, elem: ET.Element) -> dict:
        self._reject_xpath_function(elem.get("MatchId"))
        fn_id = self._operation(elem.get("MatchId"))
        av = elem.find(self._t("AttributeValue"))
        ad = elem.find(self._t("AttributeDesignator"))
        as_ = elem.find(self._t("AttributeSelector"))
        arg0 = self._attribute_value(av)
        arg1 = (
            {"AttributeDesignator": self._attr_desig(ad)}
            if ad is not None
            else self._selector(as_)
        )
        return _match_expression(fn_id, arg0, arg1, _arguments_swapped(elem.get("MatchId")))

    # -----------------------------------------------------------------------
    # Expressions
    # -----------------------------------------------------------------------

    def _expr_child(self, parent: ET.Element) -> dict | None:
        for child in parent:
            expr = self._expr_elem(child)
            if expr is not None:
                return expr
        return None

    def _expr_elem(self, elem: ET.Element) -> dict | None:
        name = _local(elem)
        if name == "Apply":
            return self._apply(elem)
        if name == "AttributeValue":
            return self._attribute_value(elem)
        if name == "AttributeDesignator":
            return {"AttributeDesignator": self._attr_desig(elem)}
        if name in _XACML2_DESIG_CATEGORY or name == "SubjectAttributeDesignator":
            return {"AttributeDesignator": self._xacml2_attr_desig(elem, name)}
        if name == "AttributeSelector":
            return self._selector(elem)
        if name == "VariableReference":
            return {"VariableReference": {
                "VariableId": self._local_id(elem.get("VariableId"), "VariableId")}}
        if name == "Function":
            # XACML 2.0 and 3.0 name the function in FunctionId; the document model's key is Id.
            raw = elem.get("FunctionId")
            self._reject_xpath_function(raw)
            # A function whose arguments ACAL swapped is reordered by the enclosing
            # higher-order Apply (_apply), which sees the arguments.
            if not raw:
                raise XACMLUnsupportedFeatureError("A <Function> element names no function.")
            return {"Function": {"Id": self._operation(raw)}}
        if name in _QUANTIFIERS and self._version not in _BEFORE_3:
            return self._quantified(elem, name)
        raise XACMLUnsupportedFeatureError(
            f"Unsupported expression element <{name}>. "
            "If this is a valid XACML construct, it is not yet implemented in acal-convert. "
            "Contact the XACML TC or open an issue if you believe this element should be supported."
        )

    def _apply(self, elem: ET.Element) -> dict:
        """An <Apply> as an ACAL expression (usually an Apply; see the swaps below)."""
        raw_fn = elem.get("FunctionId")
        if raw_fn in _XACML1_XPATH_FUNCTIONS:
            return self._xpath_function_xacml1(elem, raw_fn)
        self._reject_xpath_function(raw_fn)
        if raw_fn == _XACML2_URI_STRING_CONCATENATE:
            return self._uri_string_concatenate(elem)
        if raw_fn == _ENTITIES_ATTRIBUTE_DESIGNATOR and self._version not in _BEFORE_3:
            return self._entity_attribute_designator(elem)
        if raw_fn == _ENTITIES_ATTRIBUTE_SELECTOR and self._version not in _BEFORE_3:
            return self._entity_attribute_selector(elem)
        apply: dict = {"FunctionId": self._operation(raw_fn)}
        _set_if(apply, "Description", self._text(elem, "Description"))
        args: list = []
        children = [child for child in elem if _local(child) != "Description"]
        for child in children:
            expr = self._expr_elem(child)
            if expr is not None:
                args.append(expr)
        if _arguments_swapped(raw_fn) and len(args) == 2:
            # ACAL takes the candidate first and the pattern second; XACML the reverse.
            args.reverse()
        applied = children[0] if children and _local(children[0]) == "Function" else None
        if applied is not None and _arguments_swapped(applied.get("FunctionId")):
            rewritten = self._swap_applied_function(apply["FunctionId"], args,
                                                    applied.get("FunctionId"))
            if rewritten is not None:
                return rewritten
        from . import _bags
        if raw_fn in _XACML3_XPATH_FUNCTIONS and any(_bags.is_bag_valued(a) for a in args):
            return {"Apply": self._lift_xpath_function(apply["FunctionId"], args)}
        _set_if(apply, "Argument", args or None)
        return {"Apply": apply}

    def _uri_string_concatenate(self, elem: ET.Element) -> dict:
        """XACML 2.0's uri-string-concatenate, which ACAL does not have, written exactly.

        It appended one or more strings to an anyURI and returned an anyURI (XACML 3.0 lists
        it for future deprecation). ACAL has the three pieces: the URI as a string, the
        strings concatenated, the result as an anyURI again.
        """
        args = [expr for child in elem if _local(child) != "Description"
                for expr in [self._expr_elem(child)] if expr is not None]
        if len(args) < 2:
            raise XACMLUnsupportedFeatureError(
                "uri-string-concatenate takes an anyURI and one or more strings.")
        uri, *strings = args
        return {"Apply": {"FunctionId": f"{_ACAL_FN}anyURI-from-string", "Argument": [
            {"Apply": {"FunctionId": f"{_ACAL_FN}string-concatenate", "Argument": [
                {"Apply": {"FunctionId": f"{_ACAL_FN}string-from-anyURI", "Argument": [uri]}},
                *strings,
            ]}},
        ]}}

    def _swap_applied_function(self, fn_id: str, args: list, raw_applied: str) -> dict | None:
        """Reorder a higher-order function's values for a function ACAL swapped.

        any-of(f, x, B) calls f(x, b); with f's arguments swapped in ACAL, any-of(f, B, x)
        calls f(b, x), the same test. That holds for every higher-order function that treats
        its two value arguments alike. all-of-any and any-of-all do not, but each is the other
        with the bags exchanged: XACML all-of-any(f, A, B) holds when every a in A has some b
        in B with f(a, b), the ACAL f(b, a); that is ACAL any-of-all(f, B, A), which holds when
        every a in A has some b in B with f(b, a). any-of-all likewise becomes all-of-any.
        Returns the whole expression when it changes the function, or None after reordering
        *args* in place.
        """
        name = raw_applied.rsplit(":", 1)[-1]
        if len(args) != 3:
            raise XACMLUnsupportedFeatureError(
                f"A higher-order function applies {name}, whose arguments ACAL swapped, with "
                f"{len(args) - 1} values; it takes two, so the reader cannot reorder them."
            )
        if fn_id in _SYMMETRIC_HIGHER_ORDER:
            args[1], args[2] = args[2], args[1]
            return None
        if fn_id not in (_ACAL_ALL_OF_ANY, _ACAL_ANY_OF_ALL):
            raise XACMLUnsupportedFeatureError(
                f"{fn_id} applies {name}, whose arguments ACAL swapped; the reader does not "
                "know how to reorder its arguments."
            )
        function, first, second = args
        other = _ACAL_ANY_OF_ALL if fn_id == _ACAL_ALL_OF_ANY else _ACAL_ALL_OF_ANY
        return {"Apply": {"FunctionId": other, "Argument": [function, second, first]}}

    def _lift_xpath_function(self, fn_id: str, args: list) -> dict:
        """Bridge a bag passed straight to an XACML 3.0 XPath function; returns the Apply body.

        XACML 3.0 policies commonly hand an xpathExpression designator to these functions, as
        the XACML 3.0 examples did. A designator is a bag, the functions take single values,
        and ACAL has no xpathExpression-one-and-only to reduce it with. The comparisons are
        lifted with any-of-any, as the ACAL XPath profile's own examples do: true if the test
        holds for some value. xpath-node-count is not Boolean, so it is mapped over the bag
        and the bag's single count taken: Indeterminate unless the bag holds exactly one
        expression, as one-and-only would be.
        """
        from . import _bags
        name = fn_id.rsplit(":", 1)[-1]
        self._semantic_change(RESULTS, (
            f"A bag of xpathExpression values is passed straight to {name}, which takes single "
            "values; ACAL has no xpathExpression-one-and-only, so it can only be lifted "
            "(any-of-any, or map for xpath-node-count), which decides where the source was a "
            "type error."))
        warnings.warn(
            f"A bag of xpathExpression values is passed straight to {name}, which takes single "
            "values. ACAL has no xpathExpression-one-and-only, so the call is "
            + ("mapped over the bag and its single result taken."
               if name == "xpath-node-count" else
               "lifted with any-of-any: it holds if it holds for some value in the bag."),
            UserWarning, stacklevel=2,
        )
        # The Apply body; the caller wraps it in its "Apply" key.
        function = {"Function": {"Id": fn_id}}
        if name == "xpath-node-count":
            return {
                "FunctionId": f"{_bags.ACAL_FN}integer-one-and-only",
                "Argument": [{"Apply": {"FunctionId": f"{_bags.ACAL_FN}map",
                                        "Argument": [function, *args]}}],
            }
        return {"FunctionId": f"{_bags.ACAL_FN}any-of-any", "Argument": [function, *args]}

    def _reject_xpath_function(self, fn_id: str | None) -> None:
        if fn_id in _XACML1_XPATH_FUNCTIONS:
            raise XACMLUnsupportedFeatureError(
                f"{fn_id} takes an XPath 1.0 expression as a string, evaluated over the whole "
                "request context. ACAL's XPath functions take xpathExpression values evaluated "
                "against a category's <Content> with XPath 2.0 or later; there is no faithful "
                "translation."
            )

    def _reject_xpath_expression_value(self, data_type: str | None, where: str) -> None:
        """Refuse an xpathExpression value rather than flatten it to a string.

        In XACML 3.0 such a value carries its XPathCategory, and in ACAL also its XPath
        version and namespace bindings, as separate properties. Emitting only the text would
        drop all three without a word.
        """
        if data_type and self._ident(data_type) == _ACAL_XPATH_EXPRESSION_DT:
            raise XACMLUnsupportedFeatureError(
                f"{where} has the xpathExpression data type. Converting xpathExpression values "
                "is not yet implemented in acal-convert."
            )

    def _xpath_expression_value(self, elem: ET.Element) -> dict:
        """An XACML 3.0 xpathExpression <AttributeValue>, as the ACAL XPath profile's value.

        XACML 3.0 wrote the expression as the element's text and its category as an
        XPathCategory attribute, with prefixes resolved against the element's in-scope
        namespaces. The profile's value names the same three things as properties; its XPath
        version comes from the enclosing XPathPolicyDefaults, which the reader writes.
        """
        if self._version in _BEFORE_3:
            raise XACMLUnsupportedFeatureError(
                "XACML 2.0 has no xpathExpression data type; this value cannot be read.")
        category = elem.get("XPathCategory")
        if not category:
            raise XACMLUnsupportedFeatureError(
                f"An xpathExpression <{_local(elem)}> has no XPathCategory.")
        out: dict = {"XPathCategory": self._shared(category), "XPath": (elem.text or "").strip()}
        _set_if(out, "Namespaces", self._namespaces(elem))
        return out

    def _value_datatype(self, raw: str | None) -> str | None:
        """A value's DataType as an ACAL identifier."""
        if not raw:
            return None
        mapped = self._map(raw)
        self._require_uri(mapped, raw)
        return mapped

    def _attribute_value(self, elem: ET.Element | None) -> dict:
        if elem is None:
            return {"Value": None}
        data_type = self._value_datatype(elem.get("DataType"))
        if data_type == _ACAL_XPATH_EXPRESSION_DT:
            return {"Value": self._xpath_expression_value(elem)}
        if data_type == _ACAL_ENTITY_DT:
            raise XACMLUnsupportedFeatureError(f"An entity-typed <AttributeValue>: {_ENTITY_VALUE_REFUSAL}")
        return {"Value": _literal(self._name_value(elem.text or "", data_type), data_type,
                                  inherited=False)}

    def _quantified(self, elem: ET.Element, name: str) -> dict:
        """An Entities Profile quantified expression (ForAny, ForAll, Map, Select) as ACAL's.

        The profile's QuantifiedExpressionType (Section 5) and ACAL's (Core Section 7.27) have
        the same parts and the same results (a Boolean or Indeterminate for ForAny and ForAll, a
        bag or Indeterminate for Map and Select): the first child is the domain, the
        second the iterant, and VariableId names the quantified variable, which the iterant
        references with <VariableReference>. The variable id goes through the same rewrite as
        every VariableId, so its references still match.
        """
        children = [c for c in elem if isinstance(c.tag, str)]
        if len(children) != 2:
            raise XACMLUnsupportedFeatureError(
                f"<{name}> must hold exactly two expressions (the domain and the iterant); "
                f"it holds {len(children)}.")
        domain = self._expr_elem(children[0])
        if domain is None or "Value" in domain:
            raise XACMLUnsupportedFeatureError(
                f"The domain of <{name}> is a literal value. ACAL types a quantified "
                "expression's Domain as NonLiteralExpressionType (Core Section 7.27).")
        variable = self._local_id(elem.get("VariableId"), "VariableId")
        # Within the iterant the variable holds one value of the domain's type.
        previous = self._quantified_types.get(variable)
        self._quantified_types[variable] = self._type_of(domain)
        try:
            iterant = self._expr_elem(children[1])
        finally:
            if previous is None:
                self._quantified_types.pop(variable, None)
            else:
                self._quantified_types[variable] = previous
        return {name: {"VariableId": variable, "Domain": domain, "Iterant": iterant}}

    def _literal_argument(self, elem: ET.Element, position: int, function: str,
                          data_types: tuple[str, ...]) -> str:
        """The text of an <AttributeValue> argument that must be a literal of one of the given
        XACML data types; refuse a computed argument, which ACAL cannot hold in its place."""
        if _local(elem) != "AttributeValue" or (elem.get("DataType") or "") not in data_types:
            raise XACMLUnsupportedFeatureError(
                f"Argument {position} of {function} must be a literal "
                f"{' or '.join(t.rsplit('#', 1)[-1].rsplit(':', 1)[-1] for t in data_types)} "
                "value: ACAL holds it as a fixed property of the expression, not as an "
                "expression evaluated at run time.")
        text = elem.text or ""
        data_type = elem.get("DataType")
        if data_type == _XSD + "string":
            return text  # preserved (an Issuer is compared with string-equal)
        if data_type == _XACML3_XPATH_EXPRESSION_DT:
            return text.strip()  # an XPath; whitespace inside it can be inside a string literal
        return _xsd_collapse(text)  # anyURI and boolean

    def _entity_source(self, elem: ET.Element, function: str) -> dict:
        """The first argument of attribute-designator or attribute-selector, which ACAL's
        Expression property takes as it is (Core Sections 7.20 and 7.23): an entity, whose own
        attributes or Content are read; or an anyURI, the Category of the request entity to read,
        looked up by ACAL at evaluation as the profile does. A literal category is rewritten to
        ACAL's here. An expression shown to yield entities is kept; any other may compute a
        category URI, which is not rewritten, so it is a results-tier change: refused by
        default, kept with a note under --accept-semantic-changes."""
        if _local(elem) == "AttributeValue" and elem.get("DataType") == _XSD + "anyURI":
            category = self._shared(_xsd_collapse(elem.text or ""))
            if not is_valid_identifier_uri(category):
                raise XACMLUnsupportedFeatureError(
                    f"The category {category!r} given to {function} is not an absolute URI, "
                    "which ACAL requires of a Category.")
            return {"Value": {"DataType": _ACAL_ANYURI_DT, "Value": category}}
        expression = self._expr_elem(elem)
        if expression is None:
            raise XACMLUnsupportedFeatureError(f"The first argument of {function} is empty.")
        kind = self._entity_source_type(expression)
        if kind != _ACAL_ENTITY_DT:
            # A category computed at run time is not rewritten here: if it yields an XACML
            # category URI, it will not equal the ACAL Category the converted request carries.
            message = (
                f"The first argument of {function} is computed and may yield a category URI, "
                "which conversion does not rewrite to ACAL's: where it yields an XACML category, "
                "the converted policy will not find the request entity the source finds.")
            self._semantic_change(RESULTS, message)
            warnings.warn(message, UserWarning, stacklevel=2)
        return expression

    def _entity_source_type(self, expression: dict) -> str | None:
        return self._type_of(expression)

    def _type_of(self, expression: dict | None) -> str | None:
        """The ACAL data type of the values an expression yields, where its form says so: a
        designator's or selector's DataType, entity-one-and-only, a Select (its domain's type),
        or a variable, quantified or defined, whose type is known. None where it does not."""
        if not isinstance(expression, dict) or len(expression) != 1:
            return None
        (key, value), = expression.items()
        if not isinstance(value, dict):
            return None
        if key.endswith("AttributeDesignator") or key.endswith("AttributeSelector"):
            return value.get("DataType") or _DT_STRING
        if key == "Apply" and value.get("FunctionId") == _ACAL_FN_PREFIX + "entity-one-and-only":
            return _ACAL_ENTITY_DT
        if key == "Select":
            return self._type_of(value.get("Domain"))
        if key == "VariableReference":
            name = value.get("VariableId")
            if name in self._quantified_types:
                return self._quantified_types[name]
            return self._variable_types.get(name)
        return None

    def _entity_attribute_designator(self, elem: ET.Element) -> dict:
        """The Entities Profile's attribute-designator function (Section 6.1) as ACAL's
        EntityAttributeDesignator (Core Section 7.20), which ACAL Core says replaced it.

        Arguments: the entity or category, then AttributeId, DataType, MustBePresent (optional,
        default false) and Issuer (optional). The last four are fixed properties in ACAL, so
        each must be a literal in the source.
        """
        function = "attribute-designator"
        self._note_dropped_description(elem, function)
        args = [c for c in elem if isinstance(c.tag, str) and _local(c) != "Description"]
        if not 3 <= len(args) <= 5:
            raise XACMLUnsupportedFeatureError(
                f"{function} takes three to five arguments; this one has {len(args)}.")
        d: dict = {
            "AttributeId": self._attribute_id(
                self._literal_argument(args[1], 2, function, (_XSD + "anyURI",))),
        }
        _set_if(d, "DataType", self._dt(
            self._literal_argument(args[2], 3, function, (_XSD + "anyURI",))))
        if len(args) > 3 and self._literal_argument(
                args[3], 4, function, (_XSD + "boolean",)) in ("true", "1"):
            d["MustBePresent"] = True
        if len(args) > 4:
            _set_if(d, "Issuer", self._issuer(
                self._literal_argument(args[4], 5, function, (_XSD + "string",)), function))
        d["Expression"] = self._entity_source(args[0], function)
        return {"EntityAttributeDesignator": d}

    def _entity_attribute_selector(self, elem: ET.Element) -> dict:
        """The Entities Profile's attribute-selector function (Section 6.2) as the XPath
        profile's XPathEntityAttributeSelector (Section 5.3.4), which ACAL Core says replaced it.

        Arguments: the entity or category, the XPath (an xpathExpression whose XPathCategory the
        profile ignores), DataType, MustBePresent (optional), and the AttributeId of the entity's
        attribute whose xpathExpression selects the context node (optional; the profile says it
        corresponds to ContextSelectorId, which it becomes). The path's prefixes resolve against
        the literal's in-scope namespaces, carried as Namespaces. Its XPath version is the
        policy's declaration: the policy-level _uses_xpath and _check_xpath10 count this
        xpathExpression literal as XPath the declaration governs.
        """
        function = "attribute-selector"
        self._note_dropped_description(elem, function)
        args = [c for c in elem if isinstance(c.tag, str) and _local(c) != "Description"]
        if not 3 <= len(args) <= 5:
            raise XACMLUnsupportedFeatureError(
                f"{function} takes three to five arguments; this one has {len(args)}.")
        path = self._literal_argument(args[1], 2, function, (_XACML3_XPATH_EXPRESSION_DT,))
        d: dict = {"Path": path}
        _set_if(d, "DataType", self._dt(
            self._literal_argument(args[2], 3, function, (_XSD + "anyURI",))))
        if len(args) > 3 and self._literal_argument(
                args[3], 4, function, (_XSD + "boolean",)) in ("true", "1"):
            d["MustBePresent"] = True
        d["Expression"] = self._entity_source(args[0], function)
        if len(args) == 5:
            # The AttributeId of the entity's attribute whose xpathExpression selects the context
            # node; the profile says it corresponds to ContextSelectorId, ACAL's equivalent.
            d["ContextSelectorId"] = self._ident(
                self._literal_argument(args[4], 5, function, (_XSD + "anyURI",)))
            # A source not shown to yield entities is (or may be) a category, whose Content is a
            # request entity's: there ACAL also checks the XPathCategory (XPath Profile 5.3.3).
            category_form = self._type_of(d["Expression"]) != _ACAL_ENTITY_DT
            message = (
                f"{function} with a context-node argument became an XPathEntityAttributeSelector "
                "with ContextSelectorId. The profile allows the referenced attribute an Issuer; "
                "ACAL uses no attribute with an Issuer (XPath Profile 5.3.3, which 5.3.4 applies "
                "to entities too)"
                + ("; and the profile ignores the referenced value's XPathCategory, while ACAL "
                   "requires it to equal the request entity's Category" if category_form else "")
                + ". A request that differs gets Indeterminate where the source found the node.")
            self._semantic_change(RESULTS, message)
            warnings.warn(message, UserWarning, stacklevel=2)
        _set_if(d, "Namespaces", self._namespaces(args[1]))
        return {"XPathEntityAttributeSelector": d}

    def _note_dropped_description(self, elem: ET.Element, function: str) -> None:
        """An <Apply>'s Description, which the ACAL expression replacing it cannot hold."""
        if elem.find(self._t("Description")) is not None:
            text = self._text(elem, "Description") or ""
            message = (f"The Description of a {function} call ({text!r}) was not carried "
                       "across: the ACAL expression that replaces the call has no Description.")
            if self._strict:
                raise XACMLUnsupportedFeatureError(message)
            warnings.warn(message, UserWarning, stacklevel=2)

    def _policy_issuer(self, elem: ET.Element) -> dict:
        """<PolicyIssuer> (XACML 3.0 core, interpreted by the Administration and Delegation
        Profile) as ACAL's PolicyIssuer, an EntityType: optional Content, then attributes,
        grouped by (AttributeId, DataType, Issuer) as request attributes are. IncludeInResult
        asks a PDP to return a request attribute; it means nothing on a policy's issuer, and
        ACAL's AttributeType has no place for it, so a true one is noted (refused under
        --strict), never dropped silently."""
        entity: dict = {}
        contents = elem.findall(self._t("Content"))
        if len(contents) > 1:
            raise XACMLUnsupportedFeatureError(
                f"<PolicyIssuer> has {len(contents)} <Content> elements; XACML 3.0 allows one.")
        if contents:
            entity["Content"] = self._request_content(contents[0])
        groups: dict[tuple, dict] = {}
        for attr in elem.findall(self._t("Attribute")):
            self._request_attribute(attr, groups)
        for child in elem:
            if _local(child) not in ("Content", "Attribute"):
                raise XACMLUnsupportedFeatureError(
                    f"<{_local(child)}> is not a recognised child of <PolicyIssuer>.")
        attributes = []
        for group in groups.values():
            group.pop("_include_flags", None)
            if group.pop("IncludeInResult", False):
                message = (f"<PolicyIssuer> attribute {group['AttributeId']!r} sets "
                           "IncludeInResult, which has no meaning for a policy's issuer and no "
                           "place in ACAL; it was not carried across.")
                if self._strict:
                    raise XACMLUnsupportedFeatureError(message)
                warnings.warn(message, UserWarning, stacklevel=2)
            attributes.append(group)
        _set_if(entity, "Attribute", attributes or None)
        if not entity:
            raise XACMLUnsupportedFeatureError(
                "<PolicyIssuer> has no Content and no attributes; ACAL's EntityType requires one "
                "or the other (Core 7.47: Content <> null or Attribute->notEmpty()).")
        return entity

    def _attr_desig(self, elem: ET.Element) -> dict:
        d: dict = {
            "Category": self._shared(elem.get("Category")),
            "AttributeId": self._attribute_id(elem.get("AttributeId")),
        }
        _set_if(d, "DataType", self._dt(elem.get("DataType")))
        if _bool_attr(elem, "MustBePresent"):
            d["MustBePresent"] = True
        _set_if(d, "Issuer", self._issuer(elem.get("Issuer"), "An <AttributeDesignator>"))
        return d

    def _selector(self, elem: ET.Element) -> dict:
        """An attribute selector, as the ACAL XPath profile's XPathAttributeSelector.

        ACAL's core AttributeSelector is abstract: a selector is always some profile's, keyed
        by that profile's name. XACML 3.0 selectors are XPath.
        """
        if self._version in _BEFORE_3:
            return self._selector_xacml2(elem)
        d: dict = {
            "Category": self._shared(elem.get("Category")),
            "Path": elem.get("Path"),
        }
        _set_if(d, "ContextSelectorId", self._ident(elem.get("ContextSelectorId")))
        _set_if(d, "DataType", self._dt(elem.get("DataType")))
        if _bool_attr(elem, "MustBePresent"):
            d["MustBePresent"] = True
        _set_if(d, "Namespaces", self._namespaces(elem))
        return {"XPathAttributeSelector": d}

    def _context_path(self, source: str, elem: ET.Element, what: str) -> tuple[str, bool]:
        """An XACML 1.0/2.0 XPath over the request context, as a path into the resource Content.

        XACML 1.0/2.0 evaluate such a path (a selector's RequestContextPath, or the string an
        xpath-node-* function takes) with the <xacml-context:Request> element as context node
        (2.0 §5.42, §A.3.15), and the resource's content is the one place foreign XML belongs
        (<ResourceContent>, §6.4). ACAL evaluates a selector's Path, or an xpathExpression, from
        the document node of one category's Content (XPath Profile §7, C.2.1); the request
        reader converts <ResourceContent> to the resource category's Content, whose document
        element is the element ResourceContent held. Two shapes convert:

        - a path through the resource content (``./ctx:Resource/ctx:ResourceContent/md:a``,
          ``//ctx:ResourceContent/md:a``, ``/ctx:Request/ctx:Resource/...``): the part after
          ResourceContent, from the Content's document node. Exact.
        - a descendant path whose first step is a foreign-namespace name (``//md:a/...``): the
          same path on the resource Content. It selects the same nodes only if the request holds
          XML in that namespace nowhere but in ResourceContent; XACML 1.0/2.0 also let an
          AttributeValue hold XML, and 2.0 §6.4 itself asks such a path to name
          ResourceContent. Returned with ``exact`` False; the caller states the assumption.

        Anything else (a path into the request's own attributes, say) is refused, as is a path
        outside the XPath 1.0 subset that means the same under XPath 2.0. Returns
        (path, exact).
        """
        from ._xpath10 import difference

        source = source.strip()
        scope = self._in_scope.get(elem, {})
        context = [p for p, uri in scope.items() if p and uri in _CONTEXT_NAMESPACES]
        name = r"[A-Za-z_][\w.\-]*"
        path = None
        exact = True
        for p in sorted(context, key=len, reverse=True):
            c = re.escape(p)
            m = (re.fullmatch(rf"(?:\./|/{c}:Request/)?{c}:Resource/{c}:ResourceContent(/.+)", source)
                 or re.fullmatch(rf"(?:\.|/{c}:Request)?//(?:{c}:Resource/)?{c}:ResourceContent(/.+)",
                                 source))
            if m:
                rest = m.group(1)
                path = rest if rest.startswith("//") else rest[1:]
                break
        if path is None:
            m = re.fullmatch(rf"\.?//({name}):{name}(?:[/\[].*)?", source)
            if m and m.group(1) not in context and scope.get(m.group(1)) not in (None, self._ns):
                path, exact = source.lstrip("."), False
        if not path:
            raise XACMLUnsupportedFeatureError(
                f"{what} {source!r} is evaluated over the whole request context. ACAL evaluates "
                "XPath against one category's content, so only a path into the resource content "
                "converts: one through ResourceContent "
                "(./xacml-context:Resource/xacml-context:ResourceContent/...) or a descendant "
                "path starting with a name outside the XACML context namespace (//md:record/...).")
        found = difference(path)
        if found:
            raise XACMLUnsupportedFeatureError(
                f"{what} {source!r} is XPath 1.0, and {path!r} uses {found}, which XPath 2.0 (the "
                "oldest version ACAL supports) may evaluate differently. Rewrite it for XPath 2.0.")
        return path, exact

    def _context_path_note(self, what: str, source: str, path: str, exact: bool,
                           target: str) -> None:
        """Report a converted request-context path; under --strict, refuse an assumed one."""
        if exact:
            note = (f"{what} {source!r} was converted to {target} on the resource category's "
                    f"Content, with path {path!r}: XACML evaluated the path from the <Request> "
                    "element, and the resource content becomes that Content.")
        else:
            note = (f"{what} {source!r} was converted to {target} on the resource category's "
                    "Content, with the same path. This assumes the request holds XML in that "
                    "namespace only inside <ResourceContent>: XACML evaluated the path over the "
                    "whole request context, where an <AttributeValue> may also hold XML (and "
                    "XACML 2.0 §6.4 asks such a path to name ResourceContent).")
            if self._strict:
                raise XACMLUnsupportedFeatureError(note + " Refused under --strict.")
        warnings.warn(note, UserWarning, stacklevel=3)

    def _selector_xacml2(self, elem: ET.Element) -> dict:
        """An XACML 1.x or 2.0 selector, as an XPath selector on the resource category's Content
        (the path converted by `_context_path`)."""
        what = f"XACML {self._version.value} <AttributeSelector> RequestContextPath"
        source = (elem.get("RequestContextPath") or "").strip()
        path, exact = self._context_path(source, elem, what)
        self._context_path_note(what, source, path, exact, "an XPath selector")
        d: dict = {"Category": f"{_ACAL_CAT_BASE}:resource", "Path": path}
        _set_if(d, "DataType", self._dt(elem.get("DataType")))
        if _bool_attr(elem, "MustBePresent"):
            d["MustBePresent"] = True
        _set_if(d, "Namespaces", self._namespaces(elem))
        return {"XPathAttributeSelector": d}

    def _xpath_function_xacml1(self, elem: ET.Element, raw_fn: str) -> dict:
        """An XACML 1.0/2.0 xpath-node-count, -equal or -match, as the ACAL XPath function.

        XACML 1.0/2.0 give these functions XPath 1.0 expressions as strings over the request
        context (2.0 §A.3.15); ACAL gives them xpathExpression values over one category's
        Content. Each argument must be a string literal in the policy, converted by
        `_context_path` into an xpathExpression on the resource category; one computed at
        evaluation time cannot be checked, so it is refused.

        count counts distinct nodes and equal compares node identity in both (the old
        op:node-equal was an identity test). match is ancestor-first in XACML and
        candidate-first in ACAL, so its arguments are swapped, as for XACML 3.0. Its descendant
        case also differs: XACML 2.0 counts "any attribute and element node below" a node of the
        first argument, ACAL a descendant (XPath's descendant axis: elements, text and comments,
        not attributes). In XACML's match(first, second) the second argument's nodes are the ones
        tested as "below" the first's, so the two agree when the second argument selects only
        elements; a last step on the attribute axis, or a text(), comment() or node() test, can
        make them decide differently in normal evaluation, so that is a results-tier change.
        """
        name = raw_fn.rsplit(":", 1)[-1]
        what = f"The XACML 1.0/2.0 {name} argument"
        children = [c for c in elem if _local(c) != "Description"]
        arguments = []
        for child in children:
            if _local(child) != "AttributeValue" or \
                    self._value_datatype(child.get("DataType")) != _DT_STRING:
                raise XACMLUnsupportedFeatureError(
                    f"{raw_fn} takes XPath 1.0 expressions as strings over the whole request "
                    f"context; this one is a <{_local(child)}>, computed at evaluation time, so "
                    "it cannot be checked or converted to an xpathExpression on one category's "
                    "content.")
            source = (child.text or "").strip()
            path, exact = self._context_path(source, child, what)
            self._context_path_note(what, source, path, exact, "an xpathExpression")
            value: dict = {"XPathCategory": f"{_ACAL_CAT_BASE}:resource", "XPath": path}
            _set_if(value, "Namespaces", self._namespaces(child))
            arguments.append((value, path))
        expected = 1 if name == "xpath-node-count" else 2
        if len(arguments) != expected:
            raise XACMLUnsupportedFeatureError(
                f"{raw_fn} takes {expected} argument{'s' if expected > 1 else ''}; this "
                f"<Apply> has {len(arguments)}.")
        if name == "xpath-node-match":
            below = arguments[1][1].rstrip()
            last = re.split(r"/+", below)[-1]
            if last.startswith("@") or last.startswith("attribute::") or \
                    re.fullmatch(r"(?:text|comment|node)\(\)(?:\[.*\])?", last):
                self._semantic_change(RESULTS, (
                    f"{raw_fn}: its second argument {below!r} can select a node that is not an "
                    "element. XACML 1.0/2.0 count attribute and element nodes below a node of the "
                    "first argument; ACAL counts descendants (elements, text and comments, not "
                    "attributes), so the result can differ in normal evaluation."))
            arguments.reverse()  # ACAL takes the candidate first, the ancestor second
        return {"Apply": {"FunctionId": f"{_ACAL_FN}{name}",
                          "Argument": [{"Value": v} for v, _ in arguments]}}

    def _namespaces(self, elem: ET.Element) -> dict | None:
        """The prefixed namespace bindings in scope at `elem`, for a selector's Namespaces.

        In XML a Path's prefixes resolve against the selector element's in-scope namespaces;
        YACAL and JACAL carry the bindings on the selector instead. All prefixed bindings are
        carried, not only those the Path appears to use: an unused binding is harmless, while
        guessing usage from XPath text could miss one. `xml` is bound implicitly in every
        representation. The default namespace is not carried: in XML it is normally the
        XACML namespace itself, and binding unprefixed names in the Path to it would change
        what they select.
        """
        scope = self._in_scope.get(elem, {})
        default = scope.get("")
        if default is not None and default != self._ns:
            # Someone bound a default namespace other than the document's own, most likely
            # for the Path's unprefixed names. ACAL's Namespaces map does admit a "" key, but
            # whether XACML gave unprefixed Path names that default is not settled, so the
            # binding is not carried and the loss is reported instead of swallowed.
            msg = (
                f"The <{_local(elem)}> element has the default namespace {default!r} in scope. "
                "It is not carried into the selector's Namespaces, so any unprefixed name in "
                f"its Path ({elem.get('Path') or elem.get('RequestContextPath')!r}) selects "
                "elements in no namespace."
            )
            if self._strict:
                raise XACMLUnsupportedFeatureError(msg)
            warnings.warn(msg, UserWarning, stacklevel=2)
        bindings = {prefix: uri for prefix, uri in scope.items() if prefix and prefix != "xml"}
        return dict(sorted(bindings.items())) or None

    # -----------------------------------------------------------------------
    # VariableDefinition
    # -----------------------------------------------------------------------

    def _variable_definition(self, elem: ET.Element) -> dict:
        vd: dict = {"VariableId": self._local_id(elem.get("VariableId"), "VariableId")}
        _set_if(vd, "Expression", self._expr_child(elem))
        self._variable_types[vd["VariableId"]] = self._type_of(vd.get("Expression"))
        return vd

    # -----------------------------------------------------------------------
    # Obligation + Advice (XACML 2.0 and 3.0), as ACAL NoticeExpression
    # -----------------------------------------------------------------------

    def _notice_expressions(self, elem: ET.Element) -> list:
        if self._version in _BEFORE_3:
            return self._notices_from_xacml2(elem)
        return self._notices_from_xacml3(elem)

    def _notices_from_xacml2(self, elem: ET.Element) -> list:
        """XACML 2.0: <Obligations>/<Obligation>/<AttributeAssignment> (text values only)."""
        notices: list = []
        obl_root = elem.find(self._t("Obligations"))
        if obl_root is None:
            return notices
        for obl in obl_root.findall(self._t("Obligation")):
            notice: dict = {
                "Id": self._shared(obl.get("ObligationId")),
                "IsObligation": True,
            }
            _set_if(notice, "AppliesTo", obl.get("FulfillOn"))
            aae = self._xacml2_attr_assignments(obl)
            _set_if(notice, "AttributeAssignmentExpression", aae or None)
            notices.append(notice)
        return notices

    def _xacml2_attr_assignments(self, parent: ET.Element) -> list:
        """Convert XACML 2.0 <AttributeAssignment> (literal text) to ACAL format.

        XACML 2.0 obligations carry only literal values; XACML 3.0+
        AttributeAssignmentExpression can hold arbitrary expressions (Apply,
        AttributeDesignator, etc.).  We wrap the literal in a Value expression.
        """
        result = []
        for aa in parent.findall(self._t("AttributeAssignment")):
            entry: dict = {"AttributeId": self._attribute_id(aa.get("AttributeId"))}
            cat = aa.get("Category")
            if cat:
                entry["Category"] = self._shared(cat)
            _set_if(entry, "Issuer", self._issuer(aa.get("Issuer"), "An <AttributeAssignment>"))
            self._reject_xpath_expression_value(aa.get("DataType"), "An <AttributeAssignment>")
            _set_if(entry, "DataType", self._dt(aa.get("DataType")))
            data_type = self._value_datatype(aa.get("DataType"))
            entry["Expression"] = {"Value": _literal(self._name_value(aa.text or "", data_type),
                                                     data_type, inherited=False)}
            result.append(entry)
        return result

    def _notices_from_xacml3(self, elem: ET.Element) -> list:
        notices: list = []
        obl_root = elem.find(self._t("ObligationExpressions"))
        if obl_root is not None:
            for obl in obl_root.findall(self._t("ObligationExpression")):
                notice: dict = {
                    "Id": self._shared(obl.get("ObligationId")),
                    "IsObligation": True,
                }
                _set_if(notice, "AppliesTo", obl.get("FulfillOn"))
                aae = self._aae_list(obl)
                _set_if(notice, "AttributeAssignmentExpression", aae or None)
                notices.append(notice)

        adv_root = elem.find(self._t("AdviceExpressions"))
        if adv_root is not None:
            for adv in adv_root.findall(self._t("AdviceExpression")):
                notice = {"Id": self._shared(adv.get("AdviceId"))}
                _set_if(notice, "AppliesTo", adv.get("AppliesTo"))
                aae = self._aae_list(adv)
                _set_if(notice, "AttributeAssignmentExpression", aae or None)
                notices.append(notice)

        return notices

    def _aae_list(self, parent: ET.Element) -> list:
        result = []
        for aae in parent.findall(self._t("AttributeAssignmentExpression")):
            entry: dict = {"AttributeId": self._attribute_id(aae.get("AttributeId"))}
            cat = aae.get("Category")
            if cat:
                entry["Category"] = self._shared(cat)
            _set_if(entry, "Issuer", self._issuer(aae.get("Issuer"), "An <AttributeAssignmentExpression>"))
            _set_if(entry, "DataType", self._dt(aae.get("DataType")))
            _set_if(entry, "Expression", self._expr_child(aae))
            result.append(entry)
        return result

    # -----------------------------------------------------------------------
    # Bundle
    # -----------------------------------------------------------------------

    def _guard_children(self, elem: ET.Element, known: frozenset, container: str) -> None:
        """Reject any child element no branch below will read.

        These builders are written as targeted find()/findall() calls, which means an
        element nobody asks for is dropped in silence. That is how Rule-level <Target> went
        missing in every XACML version: a rule scoped to doctors converted into a rule that
        permitted everyone. Every find()-based builder needs one of these.
        """
        for child in elem:
            name = _local(child)
            if name not in known:
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is not a recognised child element of <{container}>. "
                    "If this is a valid XACML construct, it is not yet implemented in "
                    "acal-convert. It is rejected rather than ignored: silently dropping "
                    "policy content produces a different policy from the one you wrote."
                )

    # -----------------------------------------------------------------------
    # Request / Response
    # -----------------------------------------------------------------------

    def _request(self, elem: ET.Element) -> dict:
        """An XACML 2.0/3.0 <Request> as an ACAL Request.

        Each XACML 3.0 <Attributes> (each XACML 2.0 Subject, Resource, Action or Environment)
        becomes a RequestEntity. An ACAL RequestAttribute has one DataType for all its values
        and is unique by (AttributeId, DataType, Issuer); XACML gave each value its own DataType
        and allowed the same attribute twice. Values are grouped by that triple, in order. For
        evaluation that is exact: a designator selects by AttributeId, DataType and Issuer, so it
        sees the same bag either way. IncludeInResult is not: it is per XACML <Attribute> and per
        ACAL RequestAttribute, so merged attributes that disagree on it would return values the
        source did not ask for. That is a results-tier change, refused unless semantic changes are
        accepted (see _request_entity).
        """
        out: dict = {}
        if _bool_attr(elem, "ReturnPolicyIdList"):
            out["ReturnPolicyIdList"] = True
        if _bool_attr(elem, "CombinedDecision"):
            out["CombinedDecision"] = True
        if self._version in _BEFORE_3:
            entities = self._request_sections_xacml2(elem)
        else:
            entities = [self._request_entity(a) for a in elem.findall(self._t("Attributes"))]
            known = {"Attributes", "RequestDefaults", "MultiRequests"}
            for child in elem:
                if _local(child) not in known:
                    raise XACMLUnsupportedFeatureError(
                        f"<{_local(child)}> is not a recognised child of <Request>.")
        defaults = self._request_defaults(elem)
        _set_if(out, "RequestDefaults", defaults)
        out["RequestEntity"] = entities
        multi = elem.find(self._t("MultiRequests"))
        if multi is not None:
            out["MultiRequests"] = {"RequestReference": [
                {"RequestEntityReference": [
                    self._local_id(r.get("ReferenceId"), "AttributesReference")
                    for r in ref.findall(self._t("AttributesReference"))]}
                for ref in multi.findall(self._t("RequestReference"))]}
        return out

    def _request_entity(self, elem: ET.Element, category: str | None = None) -> dict:
        """An <Attributes> element (or an XACML 2.0 section) as a RequestEntity."""
        entity: dict = {"Category": category or self._shared(elem.get("Category"))}
        xml_id = elem.get("{http://www.w3.org/XML/1998/namespace}id")
        _set_if(entity, "Id", self._local_id(xml_id, "Attributes xml:id") if xml_id else None)
        content = next((c for c in elem if _local(c) in ("Content", "ResourceContent")), None)
        if content is not None:
            entity["Content"] = self._request_content(content)
        groups: dict[tuple, dict] = {}
        for attr in elem.findall(self._t("Attribute")):
            self._request_attribute(attr, groups, entity["Category"])
        self._drop_immediate_scope(groups, entity["Category"])
        for group in groups.values():
            # IncludeInResult is per XACML <Attribute> element and per ACAL RequestAttribute.
            # Merged elements that disagree, in either order, return values the source did not.
            if len(group.pop("_include_flags", set())) > 1:
                message = (
                    f"Attribute {group['AttributeId']!r} appears more than once with different "
                    "IncludeInResult. ACAL has one attribute per AttributeId, DataType and Issuer, "
                    "so all its values would be returned in the result, including those the "
                    "source did not ask for.")
                self._semantic_change(RESULTS, message)
                warnings.warn(message, UserWarning, stacklevel=2)
        known = {"Attribute", "Content", "ResourceContent"}
        for child in elem:
            if _local(child) not in known:
                raise XACMLUnsupportedFeatureError(
                    f"<{_local(child)}> is not a recognised child of <{_local(elem)}>.")
        _set_if(entity, "RequestAttribute", list(groups.values()) or None)
        return entity

    def _drop_immediate_scope(self, groups: dict[tuple, dict], category: str) -> None:
        """A Multiple Decision scope of Immediate, XACML's default, is an error in ACAL, where a
        resource with no scope attribute is processed as it stands: what Immediate meant. Any
        other scope ACAL does not allow (another value, or another category) is refused."""
        for key, group in list(groups.items()):
            if group["AttributeId"] != _ACAL_SCOPE:
                continue
            if "DataType" not in group and group["Value"] and all(v == "Immediate" for v in group["Value"]):
                self._content_change(
                    "The Multiple Decision scope attribute with the value Immediate was dropped: "
                    "ACAL's Multiple Decision Profile has no such value, and a resource with no "
                    "scope attribute is processed as it stands, as Immediate asked.")
                del groups[key]
            elif (category != _ACAL_CAT_BASE + ":resource" or "DataType" in group
                    or not all(v in ("Children", "Descendants") for v in group["Value"])):
                raise XACMLUnsupportedFeatureError(
                    f"A Multiple Decision scope attribute with the values {group['Value']!r} in "
                    f"{category}: ACAL's Multiple Decision Profile allows only a string Children "
                    "or Descendants, in the resource category, so it is refused.")

    def _request_attribute(self, attr: ET.Element, groups: dict[tuple, dict],
                           category: str | None = None) -> None:
        attribute_id = self._attribute_id(attr.get("AttributeId"))
        if attribute_id in _ISSUERLESS_ATTRIBUTES and attr.get("Issuer") is not None:
            # Dropped before it is encoded, so it never takes part in issuer checks or provenance.
            self._content_change(
                f"The Issuer {attr.get('Issuer')!r} of attribute {attr.get('AttributeId')!r} was "
                "dropped: ACAL's profiles forbid an Issuer on it, and the node it selects is the "
                "same without one.")
            issuer = None
        else:
            issuer = self._issuer(attr.get("Issuer"), "An <Attribute>")
        include = _bool_attr(attr, "IncludeInResult")
        if attr.get("IssueInstant") is not None:
            msg = (f"The IssueInstant of attribute {attr.get('AttributeId')!r} was dropped: ACAL "
                   "attributes have no issue instant, and no policy can test it.")
            if self._strict:
                raise XACMLUnsupportedFeatureError(msg)
            warnings.warn(msg, UserWarning, stacklevel=2)
        values = attr.findall(self._t("AttributeValue"))
        if not values:
            raise XACMLUnsupportedFeatureError(
                f"Attribute {attr.get('AttributeId')!r} has no <AttributeValue>.")
        for av in values:
            # XACML 2.0 puts the DataType on the Attribute, XACML 3.0 on each value.
            raw_dt = av.get("DataType") or attr.get("DataType")
            data_type = self._value_datatype(raw_dt) or _DT_STRING
            if data_type == _ACAL_ENTITY_DT:
                raise XACMLUnsupportedFeatureError(
                    f"Attribute {attr.get('AttributeId')!r} has an entity value: "
                    f"{_ENTITY_VALUE_REFUSAL}")
            if (av.text or "").strip() == _XACML_HAS_PRIVILEGES:
                if not (attribute_id == _ACAL_ACTION_ID and category == _ACAL_ACTION_CATEGORY
                        and data_type == _ACAL_ANYURI_DT):
                    raise XACMLUnsupportedFeatureError(
                        f"{_XACML_HAS_PRIVILEGES} is a value of attribute "
                        f"{attr.get('AttributeId')!r}{' in ' + category if category else ''} of "
                        f"data type {raw_dt!r}. The ACAL RBAC Profile replaces it only as an "
                        "anyURI action-id value of the action category, so it is refused here.")
                self._content_change(
                    f"{_HAS_PRIVILEGES_NOTE}: a request's action-id. A converted policy compares "
                    "it as a string; one that reads action-id as anyURI sees no value for it.")
                data_type, value = _DT_STRING, _ACAL_HAS_PRIVILEGES
            elif data_type == _ACAL_XPATH_EXPRESSION_DT:
                value = self._xpath_expression_value(av)
            else:
                value = _literal(self._name_value(av.text or "", data_type), data_type,
                                 inherited=True)
            key = (attribute_id, data_type, issuer)
            if key not in groups:
                group: dict = {"AttributeId": attribute_id}
                if data_type != _DT_STRING:
                    group["DataType"] = data_type
                _set_if(group, "Issuer", issuer)
                group["Value"] = []
                groups[key] = group
            group = groups[key]
            flags = group.setdefault("_include_flags", set())
            flags.add(include)
            if include:
                group["IncludeInResult"] = True
            group["Value"].append(value)

    def _request_content(self, elem: ET.Element) -> dict:
        """<Content> (XACML 3.0) or <ResourceContent> (XACML 2.0): one XML element, kept as
        canonical XML text, its in-scope namespace bindings carried with it."""
        from .xacml4 import _canonical_xml

        children = [c for c in elem if isinstance(c.tag, str)]
        if len(children) != 1:
            raise XACMLUnsupportedFeatureError(
                f"<{_local(elem)}> holds {len(children)} elements; ACAL content is one document.")
        return {"MediaType": "application/xml", "Body": _canonical_xml(children[0], self._in_scope)}

    def _request_sections_xacml2(self, elem: ET.Element) -> list:
        """XACML 2.0's fixed sections, each as a RequestEntity of its category (ACAL Annex D.2)."""
        sections = {"Subject": None, "Resource": f"{_ACAL_CAT_BASE}:resource",
                    "Action": f"{_ACAL_CAT_BASE}:action",
                    "Environment": f"{_ACAL_CAT_BASE}:environment"}
        entities = []
        subjects: dict[str, dict] = {}
        for child in elem:
            name = _local(child)
            if name not in sections:
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is not a recognised child of an XACML 2.0 <Request>.")
            category = sections[name] or self._shared(
                child.get("SubjectCategory", _XACML2_SUBJECT_DEFAULT))
            entity = self._request_entity(child, category)
            if name == "Subject" and category in subjects:
                # XACML 2.0 section 5.38: "If the request context contains multiple subjects
                # with the same SubjectCategory XML attribute, then they SHALL be treated as if
                # they were one categorized subject." ACAL has one RequestEntity per category;
                # two would be a syntax error (ACAL Core 7.33) or, under the Multiple profile,
                # two decisions. Repeated <Resource> elements are different: XACML 2.0 leaves
                # them to its Multiple Resources profile, which ACAL's repeated categories carry.
                _merge_request_entity(subjects[category], entity)
                continue
            if name == "Subject":
                subjects[category] = entity
            entities.append(entity)
        return entities

    def _request_defaults(self, elem: ET.Element) -> list | None:
        """<RequestDefaults>: the XPath version for xpathExpression values in the request,
        judged as a policy's declaration is (readers/_xpath10.py for XPath 1.0)."""
        defaults = elem.find(self._t("RequestDefaults"))
        if defaults is None:
            return None
        version = self._text(defaults, "XPathVersion")
        values = [av for av in elem.iter(self._t("AttributeValue"))
                  if (av.get("DataType") or "").endswith("xpathExpression")]
        if version is None or not values:
            return None  # governs nothing
        if version == _XACML_XPATH20:
            return [{"XPathRequestDefaults": {"XPathVersion": _ACAL_XPATH20}}]
        if version in _XPATH10_IDS:
            from ._xpath10 import difference
            for av in values:
                found = difference((av.text or "").strip())
                if found:
                    raise XACMLUnsupportedFeatureError(
                        f"The request declares XPath 1.0, and the xpathExpression "
                        f"{(av.text or '').strip()!r} uses {found}, which XPath 2.0 (the oldest "
                        "version ACAL supports) may evaluate differently.")
            warnings.warn(
                f"<XPathVersion> {version} (XPath 1.0) was converted to XPath 2.0: every "
                "xpathExpression in the request is a location path that selects the same nodes "
                "under XPath 2.0 on untyped Content (a schema-typed Content could compare a "
                "string test's values differently).", UserWarning, stacklevel=2)
            return [{"XPathRequestDefaults": {"XPathVersion": _ACAL_XPATH20}}]
        raise XACMLUnsupportedFeatureError(
            f"<XPathVersion> {version!r} is not an XPath version identifier XACML "
            f"{self._version.value} defines.")

    # enforcement requirement the PEP will never see. They raise until implemented.