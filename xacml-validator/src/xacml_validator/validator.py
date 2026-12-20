"""XACML 4.0 (XML) validation.

XACML 4.0 is the XML serialization of ACAL 1.0. A document is checked against the
specification's XSD 1.1 schemas, used exactly as published: the core schema plus the XPath
and JSONPath profile schemas, whose elements join the core's substitution groups. XSD 1.1 is
needed for the core schema's ``xs:assert`` rules, which xmlschema evaluates with elementpath.
Both libraries are vendored under ``_vendor`` with one fix to elementpath (see NOTICE.md).

Layers:
  1. XSD 1.1 structural validation, including identity constraints and assertions.
  2. The ACAL model rules (acal-rules): the constraint catalog and the supplementary checks,
     with identifiers compared after short-identifier expansion. They run only on a document
     that passed the schemas, read into the ACAL document model by acal-core's XACML 4.0
     reader, the exact inverse of its writer. Findings are located by document-model path.

Two things are deliberately loud:

* The schemas' ``xs:assert`` elements are counted and compared with the assertions
  xmlschema actually built. If any did not build, the run stops, so an upstream assertion
  cannot be skipped without anyone noticing.
"""
from __future__ import annotations

import re
import warnings
import xml.etree.ElementTree as ET
from collections import Counter
from functools import lru_cache
from pathlib import Path

from ._vendor import xmlschema
from ._vendor.xmlschema.exceptions import (
    XMLResourceForbidden,
    XMLResourceParseError,
    XMLSchemaKeyError,
)
from ._vendor.xmlschema.validators import XsdAssert

from .base import Severity, ValidationIssue, ValidationResult
from .schemas import PREDEFINED_SHORT_ID_SETS

XACML4_NS = "urn:oasis:names:tc:xacml:4.0:core:schema"
XPATH_NS = "urn:oasis:names:tc:xacml:4.0:xpath:schema"
JSONPATH_NS = "urn:oasis:names:tc:xacml:4.0:jsonpath:schema"

_XSD_NS = "http://www.w3.org/2001/XMLSchema"
_SCHEMA_REF = "acal-core-xml-v4.0-schema.xsd"

# The document forms of the ACAL model: the top-level objects the JSON schema accepts. The XSD
# accepts any of its global elements as the document element, but a fragment such as a bare
# <Rule> is not a conforming ACAL document, so any other root is an error. Spec examples that
# show one construct in isolation are fragments by design; they are not documents to validate.
DOCUMENT_ROOTS = frozenset({
    "Policy", "Bundle", "Request", "Response", "ShortIdSet", "SharedVariableDefinition",
})

# Earlier XACML versions are foreign languages (spokes), not older forms of this one.
# Plain-language messages for the core schema's assertions, matched by the type that owns
# the assertion and a fragment of its test. An assertion not listed here (one added by a
# later draft) is still reported, with the schema's own annotation and its test.
_ASSERT_MESSAGES: tuple[tuple[str, str, str], ...] = (
    ("PolicyType", "PolicyDefaultsType",
     "More than one PolicyDefaults element of the same kind: each kind may appear once."),
    ("RequestType", "RequestDefaultsType",
     "More than one RequestDefaults element of the same kind: each kind may appear once."),
    ("RequestEntityType", "RequestAttribute",
     "Two RequestAttribute elements have the same AttributeId, DataType and Issuer "
     "(an absent DataType counts as string)."),
    ("ResultEntityType", "xacml:Attribute",
     "Two Attribute elements have the same AttributeId, DataType and Issuer "
     "(an absent DataType counts as string)."),
    ("EntityType", "following-sibling::xacml:Attribute",
     "Two Attribute elements have the same AttributeId, DataType and Issuer "
     "(an absent DataType counts as string)."),
    ("EntityType", "xacml:Content or xacml:Attribute",
     "The entity has neither Content nor any Attribute; it needs at least one of them."),
    ("MultiRequestsType", "RequestReference",
     "Two RequestReference elements reference the same set of request entities."),
    ("StatusDetailType", "count(*)",
     "StatusDetail is empty; it needs at least one child element."),
    ("BundleType", "PolicyReference",
     "The Bundle has a PolicyReference but no Policy; a PolicyReference needs at least one "
     "Policy beside it."),
)

_IDENTITY_CONSTRAINT = re.compile(r"Xsd(?:11)?(Unique|Key|Keyref)\(name='(?:[^':]+:)?([^']+)'\)")

_FOREIGN_XACML_PREFIXES = (
    "urn:oasis:names:tc:xacml:1.",
    "urn:oasis:names:tc:xacml:2.0:",
    "urn:oasis:names:tc:xacml:3.0:",
)


class SchemaLoadError(RuntimeError):
    """The XSD schemas could not be loaded completely."""


def validate(
    xml_path: Path,
    core_structure_path: Path,
    xpath_structure_path: Path,
    jsonpath_structure_path: Path,
    core_constraints_path: Path,
    include_paths: list[Path] | None = None,
) -> ValidationResult:
    result = ValidationResult(format="xacml")

    schema = load_schema(core_structure_path, xpath_structure_path, jsonpath_structure_path)
    # Read before the document, so an unusable catalog is a tool error on every run, not
    # only on runs whose document happens to pass the schemas.
    catalog = load_catalog_or_fail(core_constraints_path)

    resource = _read(xml_path, result)
    if resource is None:
        return result

    root = resource.root
    namespace, local = _split(root.tag)
    if namespace != XACML4_NS:
        result.add_issue(_not_acal_xml(namespace, local))
        return result

    result.profiles = _detect_profiles(root)
    if local not in DOCUMENT_ROOTS:
        result.add_issue(ValidationIssue(
            severity=Severity.ERROR,
            message=(
                f"The document element <{local}> is a fragment, not an ACAL document. The "
                f"schema accepts it as XML, but an ACAL document is one of: "
                f"{', '.join(sorted(DOCUMENT_ROOTS))}."
            ),
            path=f"/{local}",
            rule_id="xml:fragment-root",
        ))

    try:
        for error in schema.iter_errors(resource, use_location_hints=False):
            result.add_issue(_schema_issue(error))
    except XMLSchemaKeyError as exc:
        # An xsi:type naming no type definition: the element is not valid (XSD 1.1 Part 1,
        # cvc-elt 4.1). The engine raises instead of reporting it, ending the schema pass.
        if "not found" not in str(exc):
            raise
        result.add_issue(ValidationIssue(
            severity=Severity.ERROR,
            message=f"An xsi:type names a type the schemas do not define: {exc}",
            path=f"/{local}",
            rule_id="xsd:xsi-type",
        ))

    if result.valid:
        _run_model_rules(result, xml_path, catalog, core_constraints_path, include_paths or [])
    return result


@lru_cache(maxsize=4)
def load_schema(
    core_path: Path,
    xpath_path: Path,
    jsonpath_path: Path,
) -> xmlschema.XMLSchema11:
    """Load the core and both profile XSDs as one XSD 1.1 schema, every assertion built.

    All three are required. The profiles add substitution-group members to the core, so a
    run without one would quietly validate less than the published schema set.
    """
    sources = [xpath_path, jsonpath_path, core_path]
    missing = [str(p) for p in sources if not p.exists()]
    if missing:
        raise SchemaLoadError(f"missing schema file(s): {', '.join(missing)}")
    # Profile schemas first: each imports the core by a relative location, so loading them
    # first lets one import serve all. allow="local" keeps schema loading off the network
    # (xmlschema ships the xml.xsd that the schemas import).
    try:
        schema = xmlschema.XMLSchema11([str(p) for p in sources], allow="local")
    except Exception as exc:
        raise SchemaLoadError(f"cannot load the XACML 4.0 schemas: {exc}") from exc

    declared: Counter[tuple[str, str]] = Counter()
    for path in sources:
        declared.update(declared_asserts(path))
    built = built_asserts(schema)
    if built != declared:
        absent = sorted((declared - built).elements())
        extra = sorted((built - declared).elements())
        raise SchemaLoadError(
            "the assertions xmlschema built do not match the xs:assert rules the schemas "
            f"declare (not built: {absent}; unexpected: {extra}); validating would skip "
            "or misreport assertions"
        )
    return schema


def built_asserts(schema: xmlschema.XMLSchema11) -> Counter[tuple[str, str]]:
    """Each built assertion as (owning type's expanded name, normalized test), once each."""
    seen: dict[int, tuple[str, str]] = {}
    for xsd in schema.maps.iter_schemas():
        for component in xsd.iter_components():
            if isinstance(component, XsdAssert):
                owner = component.parent.name if component.parent is not None else None
                seen[id(component)] = (owner or "", _normalize(component.path))
    return Counter(seen.values())


def declared_asserts(path: Path) -> Counter[tuple[str, str]]:
    """Each xs:assert in a schema file as (owning type's expanded name, normalized test).

    Comments are excluded. An anonymous owning type has the name "".
    """
    root = ET.parse(path).getroot()
    namespace = root.get("targetNamespace", "")
    parents = {child: parent for parent in root.iter() for child in parent}
    found: Counter[tuple[str, str]] = Counter()
    for element in root.iter(f"{{{_XSD_NS}}}assert"):
        owner = parents.get(element)
        while owner is not None and owner.tag != f"{{{_XSD_NS}}}complexType":
            owner = parents.get(owner)
        name = owner.get("name") if owner is not None else None
        qname = f"{{{namespace}}}{name}" if name and namespace else (name or "")
        found[(qname, _normalize(element.get("test", "")))] += 1
    return found


def _normalize(test: str) -> str:
    return " ".join(test.split())


def _read(xml_path: Path, result: ValidationResult) -> xmlschema.XMLResource | None:
    # The document is untrusted input. Entities and DTDs are refused outright, and nothing
    # outside the document's own directory may be fetched.
    try:
        return xmlschema.XMLResource(
            str(xml_path.resolve()), defuse="always", allow="sandbox",
        )
    except XMLResourceForbidden as exc:
        result.add_issue(ValidationIssue(
            severity=Severity.ERROR,
            message=f"The document uses a DTD or entity, which is not accepted: {exc}",
            path="/",
            rule_id="xml:forbidden-construct",
        ))
    except (XMLResourceParseError, ET.ParseError) as exc:
        result.add_issue(ValidationIssue(
            severity=Severity.ERROR,
            message=f"XML parse error: {exc}",
            path="/",
            rule_id="xml:parse",
        ))
    return None


def _split(tag: str) -> tuple[str | None, str]:
    if tag.startswith("{"):
        namespace, _, local = tag[1:].partition("}")
        return namespace, local
    return None, tag


def _not_acal_xml(namespace: str | None, local: str) -> ValidationIssue:
    if namespace and namespace.startswith(_FOREIGN_XACML_PREFIXES):
        return ValidationIssue(
            severity=Severity.ERROR,
            message=(
                f"<{local}> is in the namespace {namespace}, an earlier XACML version. "
                f"XACML 4.0 documents use {XACML4_NS}."
            ),
            path=f"/{local}",
            rule_id="xml:not-xacml-4.0",
            hint=(
                "Earlier XACML versions are separate languages, not drafts of XACML 4.0. "
                "acal-convert can turn the policy into YACAL or JACAL, which yacal-validate "
                "or jacal-validate check against the ACAL model. That does not check it as "
                "XACML 4.0 XML: that needs an XACML 4.0 writer, which does not exist yet."
            ),
        )
    where = f"the namespace {namespace}" if namespace else "no namespace"
    return ValidationIssue(
        severity=Severity.ERROR,
        message=f"<{local}> is in {where}, not the XACML 4.0 namespace {XACML4_NS}.",
        path=f"/{local}",
        rule_id="xml:not-xacml-4.0",
    )


def _detect_profiles(root: ET.Element) -> list[str]:
    namespaces: set[str] = set()
    for elem in root.iter():
        namespace, _ = _split(elem.tag)
        if namespace:
            namespaces.add(namespace)
        for name in elem.attrib:
            namespace, _ = _split(name)
            if namespace:
                namespaces.add(namespace)
    return [name for name, ns in (("xpath", XPATH_NS), ("jsonpath", JSONPATH_NS))
            if ns in namespaces]


def _schema_issue(error: xmlschema.XMLSchemaValidationError) -> ValidationIssue:
    validator = error.validator
    if isinstance(validator, XsdAssert):
        owner = _split(validator.parent.name or "")[1] if validator.parent is not None else "?"
        return ValidationIssue(
            severity=Severity.ERROR,
            message=_assert_message(owner, validator),
            path=error.path,
            rule_id=f"xsd:assert:{owner}",
            spec_ref=_SCHEMA_REF,
        )
    reason = error.reason or error.message
    rule_id = f"xsd:{_kind(validator)}"
    match = _IDENTITY_CONSTRAINT.search(reason)
    if match:
        kind, name = match.group(1).lower(), match.group(2)
        reason = reason.replace(match.group(0), f"the {kind} constraint {name}")
        if " not found for " in reason:
            # A dangling keyref. xmlschema names the key it refers to, not the keyref.
            keyref = _keyref_referring_to(validator, name)
            if keyref:
                reason = f"{reason} (keyref {keyref})"
                kind, name = "keyref", keyref
        rule_id = f"xsd:{kind}:{name}"
    return ValidationIssue(
        severity=Severity.ERROR,
        message=reason,
        path=error.path,
        rule_id=rule_id,
        spec_ref=_SCHEMA_REF,
    )


def _keyref_referring_to(element: object, key_name: str) -> str | None:
    for identity in getattr(element, "identities", None) or ():
        refer = getattr(identity, "refer", None)
        if refer is not None and _split(refer.name or "")[1] == key_name:
            return _split(identity.name or "")[1]
    return None


def _assert_message(owner: str, assertion: XsdAssert) -> str:
    test = " ".join(assertion.path.split())
    for type_name, fragment, message in _ASSERT_MESSAGES:
        if owner == type_name and fragment in test:
            return message
    doc = _first_sentence(assertion.annotation)
    return f"{owner} assertion failed: {doc + ' ' if doc else ''}(test: {test})"


def _kind(validator: object) -> str:
    name = type(validator).__name__
    for prefix in ("Xsd11", "Xsd"):
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    return name.lower() or "schema"


def _first_sentence(annotation: object) -> str | None:
    if annotation is None:
        return None
    text = " ".join(str(annotation).split())
    if not text:
        return None
    end = text.find(". ")
    return text if end == -1 else text[: end + 1]


def _run_model_rules(
    result: ValidationResult,
    xml_path: Path,
    catalog: dict,
    catalog_path: Path,
    include_paths: list[Path],
) -> None:
    """Layer 2: the ACAL model rules over the document read into the document model."""
    from acal_core.readers.xacml import (
        XACML4ConformanceError,
        XACMLInvalidValueError,
        load as read_xacml,
    )
    from acal_rules.constraints import evaluate
    from acal_rules.shortids import ShortIdSets

    rules = len(catalog.get("Rule", []) or [])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            document = read_xacml(str(xml_path), for_validation=True)
        except XACMLInvalidValueError as exc:
            # A value outside the lexical space of its type, explicit or taken from context:
            # a defect in the document, not a form the reader lacks.
            result.constraints_total = rules
            result.constraints_skipped = max(rules, 1)
            result.add_issue(ValidationIssue(
                severity=Severity.ERROR,
                message=f"A value cannot denote its data type: {exc} The other model rules "
                        "were not run.",
                rule_id="xacml:value-representation-matches-datatype",
                spec_ref="ACAL §7.15, Annex C.2 (lexical forms)",
            ))
            return
        except XACML4ConformanceError as exc:
            # A form XACML 4.0 does not allow, which the schemas cannot see (a <Body> in the wrong
            # form for its media type, element content in a lexical <Value>): a defect in the
            # document, reported as one.
            result.constraints_total = rules
            result.constraints_skipped = max(rules, 1)
            result.add_issue(ValidationIssue(
                severity=Severity.ERROR,
                message=f"Not an XACML 4.0 form: {exc} The other model rules were not run.",
                rule_id="xacml:document-form",
                spec_ref="XACML 4.0 §5; ACAL §7.36",
            ))
            return
        except ValueError as exc:
            # The schemas accept this document but the reader cannot read it (an XACML 4.0
            # form acal-core does not implement yet). The rules were not run: say so.
            result.constraints_total = rules
            result.constraints_skipped = max(rules, 1)
            result.add_issue(ValidationIssue(
                severity=Severity.WARNING,
                message=f"The constraint catalog was not evaluated: the document could not be "
                        f"read into the ACAL document model: {exc}",
                rule_id="catalog:not-evaluated",
            ))
            return
    for warning in caught:
        result.add_issue(ValidationIssue(
            severity=Severity.WARNING, message=str(warning.message), rule_id="xml:reader-warning",
        ))

    extra_docs = []
    for path in include_paths:
        try:
            extra_docs.append(read_xacml(str(path), for_validation=True))
        except ValueError as exc:
            raise SchemaLoadError(f"cannot read --include file {path}: {exc}") from exc

    sets = ShortIdSets()
    for filename in PREDEFINED_SHORT_ID_SETS.values():
        path = catalog_path.parent / filename
        if path.exists():
            sets.add_predefined(path, lambda p: read_xacml(str(p), for_validation=True))
    sets.add_document(document)
    for doc in extra_docs:
        sets.add_document(doc)

    issues, total, evaluated, skipped = evaluate(
        document, catalog, extra_docs,
        shortid_sets=sets,
        predefined_set_files=dict(PREDEFINED_SHORT_ID_SETS),
        prefix="xacml",
        serialization="XACML 4.0",
    )
    result.constraints_total = total
    result.constraints_evaluated = evaluated
    result.constraints_skipped = skipped
    for issue in issues:
        result.add_issue(issue)


def load_catalog_or_fail(path: Path) -> dict:
    """The constraint catalog. A missing, unreadable or empty one is a tool error."""
    from acal_rules.constraints import load_catalog

    try:
        catalog = load_catalog(path)
    except Exception as exc:
        raise SchemaLoadError(f"cannot read the constraint catalog {path}: {exc}") from exc
    rules = catalog.get("Rule") if isinstance(catalog, dict) else None
    if not isinstance(rules, list) or not rules:
        raise SchemaLoadError(f"the constraint catalog {path} lists no rules")
    return catalog
