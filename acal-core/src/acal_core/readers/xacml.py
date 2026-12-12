"""
XACML 2.0 / 3.0 / 4.0 reader — converts an XACML document to a neutral ACAL dict.

XACML 4.0 is the XML profile of ACAL v1.0 and requires only structural mapping.
XACML 3.0 and 2.0 require both structural mapping and identifier remapping.

XACMLVersion enum drives namespace detection, remapping behavior, and
unsupported-feature checks. The internal ACAL dict is version-agnostic
(except for optional SourceVersion metadata).

Unsupported constructs raise XACMLUnsupportedFeatureError. This is deliberate
to avoid silent data loss.
"""

from __future__ import annotations

import warnings
import re
import xml.etree.ElementTree as ET
from enum import Enum
from typing import Any

from ._attribute_ids import is_valid_identifier_uri
from ._local_ids import LOCAL_ID_RE, to_local_id
from ._xacml_identifiers import optional_datatype, remap_identifier


class XACMLVersion(Enum):
    """XACML versions supported as input.

    Used to drive namespace detection, identifier remapping, and feature
    compatibility checks. Future ACAL versions may introduce XACMLVersion.V5_0
    or similar.
    """
    V2_0 = "2.0"
    V3_0 = "3.0"
    V4_0 = "4.0"


XACML2_NS = "urn:oasis:names:tc:xacml:2.0:core:schema:os"
XACML3_NS = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
XACML4_NS = "urn:oasis:names:tc:xacml:4.0:core:schema"
# The ACAL XPath profile's XML schema: XPathAttributeSelector and XPathPolicyDefaults arrive in
# this namespace, as substitution-group members of the core abstract elements.
XACML4_XPATH_NS = "urn:oasis:names:tc:xacml:4.0:xpath:schema"

# XPath version identifiers. XACML 3.0 named XPath 2.0 by its W3C Recommendation URL; the ACAL
# XPath profile names it differently and states no equivalence, so translation substitutes it.
# XPath 1.0 is not a supported XPath version in ACAL at all.
_XACML_XPATH20 = "http://www.w3.org/TR/2007/REC-xpath20-20070123"
_XPATH10 = "http://www.w3.org/TR/1999/REC-xpath-19991116"
_ACAL_XPATH20 = "https://www.w3.org/TR/xpath20/"

_ACAL_XPATH_EXPRESSION_DT = "urn:oasis:names:tc:acal:1.0:data-type:xpathExpression"

# XACML 3.0's xpath-node-match took its arguments ancestor first; the ACAL function of the same
# name takes the candidate first. The generic identifier remap would carry the 3.0 call across
# with its arguments in the old order, inverting what it tests.
_XACML3_XPATH_NODE_MATCH = "urn:oasis:names:tc:xacml:3.0:function:xpath-node-match"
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


class XACML4ConformanceError(ValueError):
    """Raised when an XACML 4.0 document uses an element that XACML 4.0 does not have.

    XACML 4.0 is the hub, read faithfully: a construct from XACML 2.0 or 3.0 inside an
    XACML 4.0 document is invalid input, not something to convert. Its meaning in 4.0 is
    undefined, so accepting it would guess at the author's intent.
    """


# Children that XACML 2.0/3.0 allow but the XACML 4.0 (CSD-02) schema does not, by parent.
# Each one is valid when the document declares the earlier version's namespace. In a 4.0
# document it raises. This lists only elements the earlier versions define, so a 4.0
# element the reader does not convert yet keeps its own handling.
_NOT_IN_XACML4: dict[str, frozenset[str]] = {
    "Policy": frozenset({"Obligations", "ObligationExpressions", "AdviceExpressions"}),
    "Rule": frozenset({"Target", "Obligations", "ObligationExpressions", "AdviceExpressions"}),
    "Result": frozenset({"Obligations", "AssociatedAdvice", "Attributes",
                         "PolicyIdentifierList"}),
}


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
# The XSD lexical spaces, checked exactly: Python's int() and float() also accept forms such
# as 1_000 and "infinity" that are not valid XML Schema values.
_XSD_INTEGER = re.compile(r"[+-]?[0-9]+")
_XSD_DOUBLE = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?|[+-]?INF|NaN")


def _literal(text: str, data_type: str | None, *, inherited: bool) -> Any:
    """The document-model value for *text* of ACAL *data_type* (None means string)."""
    dt = data_type or _DT_STRING
    if dt == _DT_STRING:
        return text
    lexical = text.strip() if dt in _COLLAPSING_DATATYPES else text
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


def load(path: str, strict: bool = False) -> dict[str, Any]:
    """Parse an XACML 2.0/3.0/4.0 file and return a neutral ACAL dict.

    If strict=True, deprecated but semantically harmless constructs
    (e.g. IncludeInResult) raise XACMLUnsupportedFeatureError.
    """
    root, in_scope = _parse_with_namespaces(path)
    ns = _extract_ns(root)
    version = _version_for_namespace(ns)
    doc = _Converter(ns, version, strict=strict, in_scope=in_scope).convert_root(root)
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
    for event, item in ET.iterparse(path, events=("start-ns", "start", "end")):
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
    return root, in_scope


def _version_for_namespace(ns: str) -> XACMLVersion:
    if ns == XACML2_NS:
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
    for _, elem in ET.iterparse(path, events=("start",)):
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


class _Converter:
    def __init__(
        self,
        ns: str,
        version: XACMLVersion,
        strict: bool = False,
        in_scope: dict[ET.Element, dict[str, str]] | None = None,
    ) -> None:
        self._ns = ns
        self._in_scope = in_scope or {}
        # rewritten local identifier -> the source identifier it came from
        self._local_ids: dict[str, str] = {}
        self._version = version
        self._strict = strict
        self._remap: bool = version in (XACMLVersion.V2_0, XACMLVersion.V3_0)

    def _t(self, name: str) -> str:
        return f"{{{self._ns}}}{name}"

    def _ident(self, value: str | None) -> str | None:
        if not self._remap:
            return value
        mapped = remap_identifier(value)
        self._require_uri(mapped, value)
        return mapped

    def _policy_id(self, value: str | None) -> str | None:
        """A PolicyId or reference: not remapped (it names the policy), but checked."""
        if self._remap:
            self._require_uri(value, value)
        return value

    def _attribute_id(self, value: str | None) -> str | None:
        """An AttributeId: remapped, but not checked here. A relative one (XACML 2.0/3.0
        allowed `role`) is qualified with a base after reading, like ALFA's, and reported."""
        return remap_identifier(value) if self._remap else value

    def _dt(self, value: str | None) -> str | None:
        if not self._remap:
            return value
        self._require_uri(remap_identifier(value), value)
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
        has changed. XACML 4.0 is the hub and is never rewritten.
        """
        if value is None or not self._remap or LOCAL_ID_RE.match(value):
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
            warnings.warn(msg, UserWarning, stacklevel=2)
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
            return {"Policy": self._policy(root)}
        if name == "PolicySet" and self._version in (XACMLVersion.V2_0, XACMLVersion.V3_0):
            # XACML 2.0 and 3.0 PolicySet maps to ACAL Policy (ACAL 1.0 absorbed PolicySet)
            return {"Policy": self._policyset(root)}
        if name == "Bundle":
            return {"Bundle": self._bundle(root)}
        if name == "Request":
            return {"Request": self._request(root)}
        if name == "Response":
            return {"Response": self._response(root)}
        raise ValueError(f"Unsupported root element: {name!r} for XACML {self._version.value}")

    # -----------------------------------------------------------------------
    # Policy (XACML 2.0/3.0/4.0)
    # -----------------------------------------------------------------------

    def _version_attr(self, elem: ET.Element) -> str | None:
        """Policy/PolicySet Version, applying the XACML 2.0/3.0 schema default.

        ACAL requires Version. XACML 2.0/3.0 declare it optional with a schema default of
        "1.0", so an absent attribute *means* 1.0 and supplying it is faithful, not invented.
        XACML 4.0 declares Version use="required", so an absent one means the input is
        malformed — we return None rather than fabricating a value, and the missing required
        field surfaces downstream (`acal-convert --validate`) instead of being papered over.
        """
        version = elem.get("Version")
        if version is None and self._version in (XACMLVersion.V2_0, XACMLVersion.V3_0):
            return "1.0"
        return version

    def _reject_non_xacml4_children(self, elem: ET.Element, container: str) -> None:
        """In an XACML 4.0 document, refuse children only earlier XACML versions have."""
        if self._version != XACMLVersion.V4_0:
            return
        for child in elem:
            name = _local(child)
            if name in _NOT_IN_XACML4[container]:
                raise XACML4ConformanceError(
                    f"<{name}> is not part of XACML 4.0: in the XACML 4.0 schema, <{container}> "
                    "has no such child. If this is an XACML 2.0 or 3.0 document, declare that "
                    "version's namespace so it is read as one."
                )

    def _policy(self, elem: ET.Element) -> dict:
        self._reject_non_xacml4_children(elem, "Policy")
        p: dict = {}
        _set_if(p, "PolicyId", self._policy_id(elem.get("PolicyId")))
        _set_if(p, "Version", self._version_attr(elem))
        # XACML 3.0 uses RuleCombiningAlgId; 4.0 uses CombiningAlgId
        _set_if(p, "CombiningAlgId", self._ident(
            elem.get("CombiningAlgId") or elem.get("RuleCombiningAlgId")
        ))
        _set_if(p, "Description", self._text(elem, "Description"))
        _set_if(p, "MaxDelegationDepth", _int_attr(elem, "MaxDelegationDepth"))
        _set_if(p, "PolicyDefaults", self._policy_defaults(elem, "PolicyDefaults"))

        meta = elem.find(self._t("Metadata"))
        if meta is not None:
            _set_if(p, "Metadata", self._metadata(meta))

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
    def _policyset(self, elem: ET.Element) -> dict:
        p: dict = {}
        _set_if(p, "PolicyId", self._policy_id(elem.get("PolicySetId")))
        _set_if(p, "Version", self._version_attr(elem))
        _set_if(p, "CombiningAlgId", self._ident(elem.get("PolicyCombiningAlgId")))
        _set_if(p, "Description", self._text(elem, "Description"))
        _set_if(p, "PolicyDefaults", self._policy_defaults(elem, "PolicySetDefaults"))

        target = elem.find(self._t("Target"))
        if target is not None:
            _set_if(p, "Target", self._target(target))

        combiner = self._policyset_combiner_input(elem)
        _set_if(p, "CombinerInput", combiner or None)

        notices = self._notice_expressions(elem)
        _set_if(p, "NoticeExpression", notices or None)

        return p

    def _metadata(self, elem: ET.Element) -> dict | None:
        """Read a <Metadata> element into a `MetadataType` object.

        `Metadata` is non-normative — a PDP must evaluate the enclosing object as if it
        were absent — so nothing here may influence the rest of the conversion. It is
        read for one reason only: a document that carries provenance should not lose it
        by passing through this tool.

        Only <Attribute> is read. `Metadata` also admits a <Content> child, but ACAL
        makes ContentType support optional (§7.34), so metadata that depends on it is
        metadata that conforming implementations may drop; acal-convert does not emit it.
        """
        attrs = []
        for child in elem:
            name = _local(child)
            if name != "Attribute":
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is not a recognised child element of <Metadata>. "
                    "acal-convert reads only <Attribute> children: ContentType support is "
                    "optional in ACAL, so metadata carried in <Content> cannot be relied on."
                )
            attr: dict = {}
            _set_if(attr, "AttributeId", child.get("AttributeId"))
            _set_if(attr, "Issuer", child.get("Issuer"))
            self._reject_xpath_expression_value(child.get("DataType"), "A <Metadata> <Attribute>")
            _set_if(attr, "DataType", self._dt(child.get("DataType")))
            values = [
                (v.text or "") for v in child.findall(self._t("AttributeValue"))
            ]
            if not values:
                raise XACMLUnsupportedFeatureError(
                    f"<Attribute AttributeId={child.get('AttributeId')!r}> inside <Metadata> "
                    "has no <AttributeValue>. AttributeType.Value has multiplicity [1..*]."
                )
            attr["Value"] = values
            attrs.append(attr)

        if not attrs:
            # Dropping it would be the easy move — Metadata is non-normative, so an empty
            # one costs nothing at evaluation. But this reader rejects rather than ignores
            # everywhere else, and MetadataType has no "declared but empty" state: the
            # non-empty constraint exists precisely so a tool cannot write the property to
            # say it was here. Silently deleting it would hide a bug in whatever wrote it.
            raise XACMLUnsupportedFeatureError(
                "<Metadata> is empty. MetadataType requires Content or at least one "
                "Attribute; remove the element rather than emitting it empty."
            )
        return {"Attribute": attrs}

    def _policy_defaults(self, policy_elem: ET.Element, element_name: str) -> list | None:
        """The policy's XPath defaults, as ACAL `PolicyDefaults`.

        XACML 2.0/3.0 carry them in <PolicyDefaults> (<PolicySetDefaults> on a PolicySet)
        whose only child is <XPathVersion>. XACML 4.0 carries the XPath profile's
        <XPathPolicyDefaults> element directly under the policy.

        The version matters even though it is a single field: in ACAL a selector's Path takes
        its XPath version from the nearest enclosing XPathPolicyDefaults and is Indeterminate
        without one, so a selector converted without its defaults is valid but dead.
        """
        if self._version == XACMLVersion.V4_0:
            found = [{"XPathPolicyDefaults": {"XPathVersion": d.get("XPathVersion")}}
                     for d in policy_elem.findall(f"{{{XACML4_XPATH_NS}}}XPathPolicyDefaults")]
            return found or None

        defaults = policy_elem.find(self._t(element_name))
        if defaults is None:
            return None
        for child in defaults:
            if _local(child) != "XPathVersion":
                raise XACMLUnsupportedFeatureError(
                    f"<{_local(child)}> inside <{element_name}> is not a recognised child element."
                )
        version = self._text(defaults, "XPathVersion")
        if version is None:
            return None
        if version == _XACML_XPATH20:
            return [{"XPathPolicyDefaults": {"XPathVersion": _ACAL_XPATH20}}]
        if not self._uses_xpath(policy_elem):
            # The declaration governs nothing, so dropping it loses nothing and the output
            # declares no XPath version it cannot support. Many XACML 2.0/3.0 policies carry
            # an XPath 1.0 declaration as boilerplate.
            return None
        if version == _XPATH10:
            raise XACMLUnsupportedFeatureError(
                f"<XPathVersion> {version} is XPath 1.0, which ACAL does not support: the ACAL "
                "XPath profile defines attribute selectors only for XPath 2.0, 3.0 and 3.1, "
                "whose data model differs from XPath 1.0's. Rewrite the policy's XPath "
                "expressions for XPath 2.0 and declare that version instead."
            )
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

    # Children of a Policy element that are handled elsewhere and are not combiner inputs.
    # "Obligations" is the XACML 2.0 name; "ObligationExpressions" is XACML 3.0+.
    _POLICY_NON_COMBINER_CHILDREN = frozenset({
        "Description", "PolicyIssuer", "PolicyDefaults", "XPathPolicyDefaults", "Metadata",
        "Target", "VariableDefinition",
        "Obligations", "ObligationExpressions", "AdviceExpressions", "NoticeExpression",
    })

    def _policy_combiner_input(self, policy_elem: ET.Element) -> list:
        items = []
        for child in policy_elem:
            name = _local(child)
            if name == "Rule":
                items.append({"Rule": self._rule(child)})
            elif name == "Policy":
                items.append({"Policy": self._policy(child)})
            elif name == "PolicySet" and self._version in (XACMLVersion.V2_0, XACMLVersion.V3_0):
                items.append({"Policy": self._policyset(child)})
            elif name in ("PolicyIdReference", "PolicySetIdReference") and self._version in (XACMLVersion.V2_0, XACMLVersion.V3_0):
                items.append({"PolicyReference": self._policy_id_ref(child)})
            elif name == "PolicyReference" and self._version == XACMLVersion.V4_0:
                items.append({"PolicyReference": self._policy_ref_4(child)})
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
    _POLICYSET_NON_COMBINER_CHILDREN = frozenset({
        "Description", "PolicyIssuer", "PolicySetDefaults",
        "Target", "ObligationExpressions", "AdviceExpressions", "NoticeExpression",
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

    def _policy_ref_4(self, elem: ET.Element) -> dict:
        # <PolicyReference> in the XACML 4.0 XML schema itself carries the reference as an
        # "Id" attribute (from IdReferenceType), not "PolicyId" — that name belongs to the
        # thing being referenced (Policy/PolicySet), not the reference.
        ref: dict = {"Id": elem.get("Id", "")}
        _set_if(ref, "Version", elem.get("Version"))
        return ref

    def _condition_xacml2(self, elem: ET.Element) -> dict | None:
        """Convert XACML 2.0 <Condition FunctionId="..."> to an Apply expression.

        In XACML 2.0 the Condition element itself is an implicit Apply: it
        carries a FunctionId and its child elements are the arguments.  In
        XACML 3.0+ the Condition is a transparent wrapper around a nested Apply.
        """
        fn_id = elem.get("FunctionId")
        if fn_id is None:
            return self._expr_child(elem)  # malformed 2.0 or 3.0 document
        args = [expr for child in elem
                for expr in [self._expr_elem(child)] if expr is not None]
        self._reject_xpath_function(fn_id)
        apply: dict = {"FunctionId": self._ident(fn_id)}
        if args:
            apply["Argument"] = args
        return {"Apply": apply}

    # -----------------------------------------------------------------------
    # Rule
    # -----------------------------------------------------------------------

    # Every child element a <Rule> may legally carry, across all supported versions.
    # Anything outside this set is rejected rather than ignored: a Rule child that is
    # read by no branch below would otherwise be dropped in silence, and a dropped
    # Rule child can change which requests the rule applies to.
    _RULE_KNOWN_CHILDREN = frozenset({
        "Description", "Target", "Condition", "VariableDefinition",
        "Obligations", "ObligationExpressions", "AdviceExpressions", "NoticeExpression",
    })

    def _rule(self, elem: ET.Element) -> dict:
        self._reject_non_xacml4_children(elem, "Rule")
        r: dict = {}
        # XACML 3.0 uses RuleId; XACML 4.0 uses Id
        _set_if(r, "Id", self._local_id(elem.get("Id") or elem.get("RuleId"), "RuleId"))
        _set_if(r, "Effect", elem.get("Effect"))
        _set_if(r, "Description", self._text(elem, "Description"))

        for child in elem:
            name = _local(child)
            if name not in self._RULE_KNOWN_CHILDREN:
                raise XACMLUnsupportedFeatureError(
                    f"<{name}> is not a recognised child element of <Rule>. "
                    "If this is a valid XACML construct, it is not yet implemented in acal-convert."
                )

        # RuleType has no Target property in the ACAL 1.0 spec — only PolicyType does. (In an
    # XACML 4.0 document a Rule-level Target is refused above; this path is 2.0 and 3.0.)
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
            if self._version == XACMLVersion.V2_0:
                condition_expr = self._condition_xacml2(cond)
            else:
                condition_expr = self._expr_child(cond)

        _set_if(r, "Condition", _and_exprs(target_expr, condition_expr))

        notices = self._notice_expressions(elem)
        _set_if(r, "NoticeExpression", notices or None)

        return r

    # -----------------------------------------------------------------------
    # Target
    # -----------------------------------------------------------------------

    def _target(self, elem: ET.Element) -> dict | None:
        if self._version == XACMLVersion.V2_0:
            return self._target_xacml2(elem)
        if self._version == XACMLVersion.V3_0:
            return self._target_xacml3(elem)
        return self._expr_child(elem)  # V4_0: Target is a BooleanExpression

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
        fn_id = self._ident(elem.get("MatchId"))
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

        return {"Apply": {"FunctionId": fn_id, "Argument": [arg0, arg1]}}

    def _xacml2_attr_desig(self, elem: ET.Element, desig_name: str) -> dict:
        """Convert a XACML 2.0 specialized AttributeDesignator to generic form."""
        if desig_name == "SubjectAttributeDesignator":
            raw_cat = elem.get("SubjectCategory", _XACML2_SUBJECT_DEFAULT)
            category = self._ident(raw_cat)
        elif desig_name in _XACML2_DESIG_CATEGORY:
            category = _XACML2_DESIG_CATEGORY[desig_name]  # already an ACAL URN
        else:
            category = self._ident(elem.get("Category"))
        d: dict = {
            "Category": category,
            "AttributeId": self._attribute_id(elem.get("AttributeId")),
        }
        _set_if(d, "DataType", self._dt(elem.get("DataType")))
        if _bool_attr(elem, "MustBePresent"):
            d["MustBePresent"] = True
        _set_if(d, "Issuer", elem.get("Issuer"))
        return d

    def _target_xacml3(self, elem: ET.Element) -> dict | None:
        """Convert XACML 3.0 AnyOf/AllOf/Match to a boolean Apply tree."""
        anyof_elems = elem.findall(self._t("AnyOf"))
        if not anyof_elems:
            return None
        anyof_exprs = [self._anyof(ao) for ao in anyof_elems]
        if len(anyof_exprs) == 1:
            return anyof_exprs[0]
        return {"Apply": {"FunctionId": _ACAL_OR, "Argument": anyof_exprs}}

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
        fn_id = self._ident(elem.get("MatchId"))
        av = elem.find(self._t("AttributeValue"))
        ad = elem.find(self._t("AttributeDesignator"))
        as_ = elem.find(self._t("AttributeSelector"))
        arg0 = self._attribute_value(av)
        arg1 = (
            {"AttributeDesignator": self._attr_desig(ad)}
            if ad is not None
            else self._selector(as_)
        )
        return {"Apply": {"FunctionId": fn_id, "Argument": [arg0, arg1]}}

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
            return {"Apply": self._apply(elem)}
        if name in ("Value", "AttributeValue"):
            return self._attribute_value(elem)
        if name == "AttributeDesignator":
            return {"AttributeDesignator": self._attr_desig(elem)}
        if name in _XACML2_DESIG_CATEGORY or name == "SubjectAttributeDesignator":
            return {"AttributeDesignator": self._xacml2_attr_desig(elem, name)}
        if name in ("AttributeSelector", "XPathAttributeSelector"):
            return self._selector(elem)
        if name == "VariableReference":
            return {"VariableReference": {
                "VariableId": self._local_id(elem.get("VariableId"), "VariableId")}}
        if name == "SharedVariableReference":
            return {"SharedVariableReference": {"Id": elem.get("Id")}}
        if name == "Function":
            # XACML 4.0 names the function in Id; 2.0 and 3.0 in FunctionId. The document
            # model's key is Id either way.
            raw = elem.get("Id") if self._version == XACMLVersion.V4_0 else elem.get("FunctionId")
            self._reject_xpath_function(raw)
            if raw == _XACML3_XPATH_NODE_MATCH:
                raise XACMLUnsupportedFeatureError(
                    f"<Function FunctionId=\"{raw}\"> passes XACML 3.0's xpath-node-match to a "
                    "higher-order function. ACAL's xpath-node-match takes its arguments in the "
                    "opposite order, and the reader cannot reorder arguments it does not see."
                )
            if not raw:
                raise XACMLUnsupportedFeatureError("A <Function> element names no function.")
            return {"Function": {"Id": self._ident(raw)}}
        if name in ("ForAny", "ForAll", "Select", "Map"):
            return {name: self._quantified_expr(elem)}
        raise XACMLUnsupportedFeatureError(
            f"Unsupported expression element <{name}>. "
            "If this is a valid XACML construct, it is not yet implemented in acal-convert. "
            "Contact the XACML TC or open an issue if you believe this element should be supported."
        )

    def _apply(self, elem: ET.Element) -> dict:
        raw_fn = elem.get("FunctionId")
        self._reject_xpath_function(raw_fn)
        apply: dict = {"FunctionId": self._ident(raw_fn)}
        _set_if(apply, "Description", self._text(elem, "Description"))
        args: list = []
        named: list = []
        for child in elem:
            name = _local(child)
            if name == "Description":
                continue
            if name == "NamedArgument":
                named.append(self._named_argument(child))
            else:
                expr = self._expr_elem(child)
                if expr is not None:
                    args.append(expr)
        if raw_fn == _XACML3_XPATH_NODE_MATCH and len(args) == 2:
            # ACAL's xpath-node-match takes the candidate node first; XACML 3.0's took it second.
            args.reverse()
        _set_if(apply, "Argument", args or None)
        _set_if(apply, "NamedArgument", named or None)
        return apply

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

    def _named_argument(self, elem: ET.Element) -> dict:
        entry: dict = {"Name": elem.get("Name")}
        expr = self._expr_child(elem)
        if expr:
            entry.update(expr)
        return entry

    def _value_datatype(self, raw: str | None) -> str | None:
        """A value's DataType as an ACAL identifier: remapped for 2.0/3.0, as written for 4.0."""
        if not raw:
            return None
        if not self._remap:
            return raw
        mapped = remap_identifier(raw)
        self._require_uri(mapped, raw)
        return mapped

    def _attribute_value(self, elem: ET.Element | None) -> dict:
        if elem is None:
            return {"Value": None}
        self._reject_xpath_expression_value(elem.get("DataType"), f"<{_local(elem)}>")
        data_type = self._value_datatype(elem.get("DataType"))
        return {"Value": _literal(elem.text or "", data_type, inherited=False)}

    def _attr_desig(self, elem: ET.Element) -> dict:
        d: dict = {
            "Category": self._ident(elem.get("Category")),
            "AttributeId": self._attribute_id(elem.get("AttributeId")),
        }
        _set_if(d, "DataType", self._dt(elem.get("DataType")))
        if _bool_attr(elem, "MustBePresent"):
            d["MustBePresent"] = True
        _set_if(d, "Issuer", elem.get("Issuer"))
        return d

    def _selector(self, elem: ET.Element) -> dict:
        """An attribute selector, as the ACAL XPath profile's XPathAttributeSelector.

        ACAL's core AttributeSelector is abstract: a selector is always some profile's, keyed
        by that profile's name. XACML 2.0/3.0 selectors are XPath, as is XACML 4.0's
        <XPathAttributeSelector>.
        """
        name = _local(elem)
        if self._version == XACMLVersion.V2_0:
            raise XACMLUnsupportedFeatureError(
                "XACML 2.0 <AttributeSelector> selects with RequestContextPath, an XPath 1.0 "
                "expression over the whole request context. ACAL's XPath profile evaluates a "
                "selector's Path against one category's <Content> with XPath 2.0 or later; "
                "there is no faithful translation."
            )
        if self._version == XACMLVersion.V4_0 and (
            name != "XPathAttributeSelector" or _extract_ns(elem) != XACML4_XPATH_NS
        ):
            raise XACMLUnsupportedFeatureError(
                f"<{name}> in namespace {_extract_ns(elem)!r} is not an attribute selector "
                "acal-convert implements. Only the XPath profile's <XPathAttributeSelector> is."
            )
        d: dict = {
            "Category": self._ident(elem.get("Category")),
            "Path": elem.get("Path"),
        }
        _set_if(d, "ContextSelectorId", self._ident(elem.get("ContextSelectorId")))
        _set_if(d, "DataType", self._dt(elem.get("DataType")))
        if _bool_attr(elem, "MustBePresent"):
            d["MustBePresent"] = True
        _set_if(d, "Namespaces", self._namespaces(elem))
        return {"XPathAttributeSelector": d}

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
                f"its Path ({elem.get('Path')!r}) selects elements in no namespace."
            )
            if self._strict:
                raise XACMLUnsupportedFeatureError(msg)
            warnings.warn(msg, UserWarning, stacklevel=2)
        bindings = {prefix: uri for prefix, uri in scope.items() if prefix and prefix != "xml"}
        return dict(sorted(bindings.items())) or None

    def _quantified_expr(self, elem: ET.Element) -> dict:
        q: dict = {"VariableId": elem.get("VariableId")}
        for child_name in ("Domain", "Iterant", "Predicate"):
            child = elem.find(self._t(child_name))
            if child is not None:
                _set_if(q, child_name, self._expr_child(child))
        return q

    # -----------------------------------------------------------------------
    # VariableDefinition
    # -----------------------------------------------------------------------

    def _variable_definition(self, elem: ET.Element) -> dict:
        vd: dict = {"VariableId": self._local_id(elem.get("VariableId"), "VariableId")}
        _set_if(vd, "Expression", self._expr_child(elem))
        return vd

    # -----------------------------------------------------------------------
    # NoticeExpression (XACML 4.0) / Obligation + Advice (XACML 3.0)
    # -----------------------------------------------------------------------

    def _notice_expressions(self, elem: ET.Element) -> list:
        if self._version == XACMLVersion.V2_0:
            return self._notices_from_xacml2(elem)
        if self._version == XACMLVersion.V3_0:
            return self._notices_from_xacml3(elem)
        return [self._notice_expr(ne)
                for ne in elem.findall(self._t("NoticeExpression"))]

    def _notices_from_xacml2(self, elem: ET.Element) -> list:
        """XACML 2.0: <Obligations>/<Obligation>/<AttributeAssignment> (text values only)."""
        notices: list = []
        obl_root = elem.find(self._t("Obligations"))
        if obl_root is None:
            return notices
        for obl in obl_root.findall(self._t("Obligation")):
            notice: dict = {
                "Id": self._ident(obl.get("ObligationId")),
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
                entry["Category"] = self._ident(cat)
            _set_if(entry, "Issuer", aa.get("Issuer"))
            self._reject_xpath_expression_value(aa.get("DataType"), "An <AttributeAssignment>")
            _set_if(entry, "DataType", self._dt(aa.get("DataType")))
            data_type = self._value_datatype(aa.get("DataType"))
            entry["Expression"] = {"Value": _literal(aa.text or "", data_type, inherited=False)}
            result.append(entry)
        return result

    def _notices_from_xacml3(self, elem: ET.Element) -> list:
        notices: list = []
        obl_root = elem.find(self._t("ObligationExpressions"))
        if obl_root is not None:
            for obl in obl_root.findall(self._t("ObligationExpression")):
                notice: dict = {
                    "Id": self._ident(obl.get("ObligationId")),
                    "IsObligation": True,
                }
                _set_if(notice, "AppliesTo", obl.get("FulfillOn"))
                aae = self._aae_list(obl)
                _set_if(notice, "AttributeAssignmentExpression", aae or None)
                notices.append(notice)

        adv_root = elem.find(self._t("AdviceExpressions"))
        if adv_root is not None:
            for adv in adv_root.findall(self._t("AdviceExpression")):
                notice = {"Id": self._ident(adv.get("AdviceId"))}
                _set_if(notice, "AppliesTo", adv.get("AppliesTo"))
                aae = self._aae_list(adv)
                _set_if(notice, "AttributeAssignmentExpression", aae or None)
                notices.append(notice)

        return notices

    _NOTICE_KNOWN_CHILDREN = frozenset({"Condition", "AttributeAssignmentExpression"})

    def _notice_expr(self, elem: ET.Element) -> dict:
        self._guard_children(elem, self._NOTICE_KNOWN_CHILDREN, "NoticeExpression")
        notice: dict = {"Id": self._ident(elem.get("Id"))}
        if _bool_attr(elem, "IsObligation"):
            notice["IsObligation"] = True
        _set_if(notice, "AppliesTo", elem.get("AppliesTo"))
        cond = elem.find(self._t("Condition"))
        if cond is not None:
            _set_if(notice, "Condition", self._expr_child(cond))
        aae = self._aae_list(elem)
        _set_if(notice, "AttributeAssignmentExpression", aae or None)
        return notice

    def _aae_list(self, parent: ET.Element) -> list:
        result = []
        for aae in parent.findall(self._t("AttributeAssignmentExpression")):
            entry: dict = {"AttributeId": self._attribute_id(aae.get("AttributeId"))}
            cat = aae.get("Category")
            if cat:
                entry["Category"] = self._ident(cat)
            _set_if(entry, "Issuer", aae.get("Issuer"))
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

    _BUNDLE_KNOWN_CHILDREN = frozenset({
        "Description", "Metadata", "ShortIdSet", "SharedVariableDefinition",
        "Policy", "PolicyReference",
    })

    def _bundle(self, elem: ET.Element) -> dict:
        self._guard_children(elem, self._BUNDLE_KNOWN_CHILDREN, "Bundle")
        bundle: dict = {}

        meta = elem.find(self._t("Metadata"))
        if meta is not None:
            _set_if(bundle, "Metadata", self._metadata(meta))

        short_id_sets = [self._short_id_set(s)
                         for s in elem.findall(self._t("ShortIdSet"))]
        _set_if(bundle, "ShortIdSet", short_id_sets or None)

        shared_vars = [self._shared_var_def(s)
                       for s in elem.findall(self._t("SharedVariableDefinition"))]
        _set_if(bundle, "SharedVariableDefinition", shared_vars or None)

        policies = [self._policy(p) for p in elem.findall(self._t("Policy"))]
        _set_if(bundle, "Policy", policies or None)

        ref = elem.find(self._t("PolicyReference"))
        if ref is not None:
            bundle["PolicyReference"] = self._policy_ref_4(ref)

        return bundle

    def _short_id_set(self, elem: ET.Element) -> dict:
        sid: dict = {}
        _set_if(sid, "Id", elem.get("Id"))
        entries = []
        for child in elem:
            name = _local(child)
            if name == "ShortId":
                entries.append({"Id": child.get("Id"), "URI": child.get("URI")})
            else:
                raise XACMLUnsupportedFeatureError(
                    f"Unexpected child element <{name}> inside <ShortIdSet>. "
                    "If this is a valid XACML construct, it is not yet implemented in acal-convert."
                )
        _set_if(sid, "ShortId", entries or None)
        return sid

    def _shared_var_def(self, elem: ET.Element) -> dict:
        svd: dict = {}
        _set_if(svd, "Id", elem.get("Id"))
        _set_if(svd, "Version", elem.get("Version"))
        _set_if(svd, "Expression", self._expr_child(elem))
        return svd

    # -----------------------------------------------------------------------
    # Request / Response
    # -----------------------------------------------------------------------

    def _request(self, elem: ET.Element) -> dict:
        req: dict = {}
        if _bool_attr(elem, "ReturnPolicyIdList"):
            req["ReturnPolicyIdList"] = True
        if _bool_attr(elem, "CombinedDecision"):
            req["CombinedDecision"] = True

        if self._version in (XACMLVersion.V2_0, XACMLVersion.V3_0):
            # XACML 2.0/3.0 uses <Attributes Category="..."><Attribute ...> nesting.
            # IncludeInResult is removed from ACAL 1.0; warn if set to true.
            attrs_elems = elem.findall(self._t("Attributes"))
            for attrs_elem in attrs_elems:
                for attr in attrs_elem.findall(self._t("Attribute")):
                    if _bool_attr(attr, "IncludeInResult"):
                        attr_id = attr.get("AttributeId", "(unknown)")
                        msg = (
                            f"IncludeInResult=\"true\" on attribute '{attr_id}' is no longer "
                            "supported in ACAL 1.0 and has been ignored."
                        )
                        if self._strict:
                            raise XACMLUnsupportedFeatureError(msg)
                        warnings.warn(msg, UserWarning, stacklevel=2)
            if attrs_elems:
                raise XACMLUnsupportedFeatureError(
                    f"XACML {self._version.value} <Request> bodies using <Attributes> elements "
                    "are not yet implemented in acal-convert. "
                    "Only XACML 4.0 <Request> (using <RequestEntity>) is fully supported."
                )

        entities = [self._request_entity(re)
                    for re in elem.findall(self._t("RequestEntity"))]
        _set_if(req, "RequestEntity", entities or None)
        return req

    _REQUEST_ENTITY_KNOWN_CHILDREN = frozenset({"RequestAttribute", "Content"})

    def _request_entity(self, elem: ET.Element) -> dict:
        self._guard_children(elem, self._REQUEST_ENTITY_KNOWN_CHILDREN, "RequestEntity")
        if elem.find(self._t("Content")) is not None:
            # <Content> used to be accepted here and then never read, so it vanished from the
            # converted request, and it is exactly what attribute selectors evaluate against.
            raise XACMLUnsupportedFeatureError(
                "<Content> in <RequestEntity> is not yet implemented in acal-convert."
            )
        entity: dict = {"Category": self._ident(elem.get("Category"))}
        _set_if(entity, "Id", elem.get("Id"))
        attrs = [self._request_attribute(ra)
                 for ra in elem.findall(self._t("RequestAttribute"))]
        _set_if(entity, "RequestAttribute", attrs or None)
        return entity

    def _request_attribute(self, elem: ET.Element) -> dict:
        attr: dict = {"AttributeId": self._attribute_id(elem.get("AttributeId"))}
        self._reject_xpath_expression_value(elem.get("DataType"), "A <RequestAttribute>")
        _set_if(attr, "DataType", self._dt(elem.get("DataType")))
        _set_if(attr, "Issuer", elem.get("Issuer"))
        # AttributeType.Value is a ValueArray in the ACAL 1.0 spec — always an array, even for
        # a single value; there is no bare-scalar alternative to fall back to.
        data_type = self._value_datatype(elem.get("DataType"))
        values = [_literal(v.text or "", data_type, inherited=True)
                  for v in elem.findall(self._t("Value"))]
        _set_if(attr, "Value", values or None)
        return attr

    _RESPONSE_KNOWN_CHILDREN = frozenset({"Result"})

    def _response(self, elem: ET.Element) -> dict:
        self._guard_children(elem, self._RESPONSE_KNOWN_CHILDREN, "Response")
        resp: dict = {}
        results = [self._result(r) for r in elem.findall(self._t("Result"))]
        _set_if(resp, "Result", results or None)
        return resp

    # A <Result> may also carry Obligations, AssociatedAdvice, Attributes, and
    # PolicyIdentifierList. None of those are converted yet, and all four were being
    # dropped without a word — an obligation that vanishes from a Result is an
    # enforcement requirement the PEP will never see. They raise until implemented.
    _RESULT_KNOWN_CHILDREN = frozenset({"Status"})

    def _result(self, elem: ET.Element) -> dict:
        self._reject_non_xacml4_children(elem, "Result")
        self._guard_children(elem, self._RESULT_KNOWN_CHILDREN, "Result")
        result: dict = {}
        _set_if(result, "Decision", elem.get("Decision"))
        status = elem.find(self._t("Status"))
        if status is not None:
            result["Status"] = self._status(status)
        return result

    _STATUS_KNOWN_CHILDREN = frozenset({"StatusCode", "StatusMessage", "StatusDetail"})

    def _status(self, elem: ET.Element) -> dict:
        self._guard_children(elem, self._STATUS_KNOWN_CHILDREN, "Status")
        status: dict = {}
        sc = elem.find(self._t("StatusCode"))
        if sc is not None:
            status["StatusCode"] = {"Value": self._ident(sc.get("Value"))}
        _set_if(status, "StatusMessage", self._text(elem, "StatusMessage"))
        return status
