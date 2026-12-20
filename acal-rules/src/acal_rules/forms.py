"""How values are written: the typed {DataType, Value} form, and YACAL's quoting rules.

Two supplementary model checks, both gaps the published schemas cannot close because they
need short-identifier evaluation or a scalar's written style.
"""

from __future__ import annotations

import math
from typing import Any

from .issues import Severity, ValidationIssue
from .lexical import lexical_problem
from .values import DT_BOOLEAN, DT_DOUBLE, DT_INTEGER, DT_STRING

_TYPED_FORM_RULE = "typed-value-form"
_QUOTING_RULE = "yacal-quoting"
_SCHEME = __import__("re").compile(r"[A-Za-z][A-Za-z0-9+.\-]*:")
_IDENTIFIER_RULE = "identifier-form"
# ACAL 7.1.2.3.8: an IdentifierType value is an absolute URI, a short identifier name, or a
# string with bracketed short identifier names among other URI characters. This is the
# "more complete" expression JACAL 5.1.2.1 gives for the extra validation it requires.
_URI_CHARS = r"[!#-;=?-\[\]_a-z~]"
_IDENTIFIER_FORM = __import__("re").compile(
    r"[A-Za-z][0-9A-Za-z]*(-[0-9A-Za-z]+)*"
    rf"|{_URI_CHARS}*(\{{[A-Za-z][0-9A-Za-z]*(-[0-9A-Za-z]+)*\}}{_URI_CHARS}*)+"
    rf"|[A-Za-z][A-Za-z0-9+\-.]*:{_URI_CHARS}+"
)


def _walk(node: Any, path: str, in_body: bool = False):
    """Yield (path, node) for every mapping and string below *node*, skipping native Body content."""
    if isinstance(node, dict):
        yield path, node
        for key, value in node.items():
            if key == "Body" and path.endswith("Content"):
                continue
            yield from _walk(value, f"{path}.{key}" if path else str(key))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from _walk(item, f"{path}[{i}]")
    else:
        yield path, node


def check_typed_value_forms(document: Any, out: list[ValidationIssue],
                            context: dict | None = None) -> None:
    """A value written in the typed form {DataType, Value} must be one the form can carry.

    - A standard Boolean or String value SHALL NOT be written in it (JACAL 5.2.2.1 items 1 and 4;
      YACAL 5.4.4.1 item 2, 5.4.4.4 item 3). The schemas check this only for the full URI; a
      short-identifier DataType is checked here, after evaluation.
    - Its Value is a string in the lexical space of the data type (JACAL 5.2.2.1 items 2, 3, 5;
      YACAL 5.4.4.2 items 1-2, 5.4.4.3 item 1, 5.4.4.4 item 2; ACAL Annex C.2.6).
    - In YACAL a Double in the typed form must be finite: "A YACAL processor SHALL NOT accept a
      Value string whose lexical mapping is positive infinity, negative infinity or
      not-a-number" (5.4.4.3 item 1). JACAL requires the typed form for those values instead.
    """
    from .constraints import _Identifiers  # the engine's identifier evaluation

    serialization = (context or {}).get("serialization")
    ids = _Identifiers(document, context)
    for path, node in _walk(document, ""):
        if not (isinstance(node, dict) and set(node) == {"DataType", "Value"}):
            continue
        if not isinstance(node["DataType"], str):
            continue
        data_type = ids.decided(node["DataType"], f"$.{path}")
        if not isinstance(data_type, str):
            continue
        value = node["Value"]
        where = f"{path}.Value"
        local = data_type.rsplit(":", 1)[-1]

        def report(message: str) -> None:
            out.append(ValidationIssue(
                severity=Severity.ERROR, message=message, path=where,
                rule_id=f"acal:{_TYPED_FORM_RULE}",
            ))

        if data_type in (DT_BOOLEAN, DT_STRING) and serialization in ("jacal", "yacal"):
            report(f"A standard {local} value SHALL NOT be written as a {{DataType, Value}} "
                   f"object (DataType {node['DataType']!r}); write it as a native "
                   f"{'boolean' if data_type == DT_BOOLEAN else 'string'}.")
            continue
        if isinstance(value, (dict, list)):
            continue  # a structured value carrying its DataType; its profile's rules apply
        if not isinstance(value, str):
            # A native value with an explicit DataType is a fixed-datatype literal accompanied by
            # its DataType, which must match (YACAL 5.4.4; ACAL 7.15 rule 3, checked elsewhere).
            # Only the Integer mapping must hold a string: "A ValueType mapping whose DataType is
            # the standard Integer SHALL have a string Value" (YACAL 5.4.4.2 item 2; JACAL
            # 5.2.2.1 item 2 gives the object form a Value string).
            if data_type == DT_INTEGER:
                report(f"The Value of an Integer written as a {{DataType, Value}} object is "
                       f"{value!r}; that form holds a string in the lexical space of integer.")
            continue
        problem = lexical_problem(value, data_type)
        if problem:
            report(f"The typed value at {path} is not a {local}: {problem}.")
            continue
        if serialization == "yacal" and data_type == DT_DOUBLE and not math.isfinite(float(value)):
            report(f"In YACAL a Double in the typed form must be finite ({value!r}); write "
                   "infinity and not-a-number as the YAML scalars .inf, -.inf and .nan "
                   "(YACAL 5.4.4.3).")
    ids.report({"Id": _TYPED_FORM_RULE}, out)


def check_yacal_quoting(document: Any, out: list[ValidationIssue],
                        context: dict | None = None) -> None:
    """YACAL presentation rules on quoting, seen through the loader's PlainStr marker.

    - "URIs MUST be quoted" (YACAL 5.1.3): an identifier or URI-typed property written as a
      plain scalar whose value is an absolute URI. A short identifier needs no quotes.
    - "VersionType and VersionMatchType values MUST be quoted" (YACAL 5.3.3).

    Only a YACAL document read by yacal-validator carries the marker; for every other document
    the check finds nothing.
    """
    from .constraints import URI_PROPERTIES
    from .shortids import identifier_values

    def report(path: str, message: str) -> None:
        out.append(ValidationIssue(
            severity=Severity.ERROR, message=message, path=path,
            rule_id=f"acal:{_QUOTING_RULE}", spec_ref="YACAL §5.1.3, §5.3.3",
        ))

    seen: set[str] = set()
    for path, value, _refs in identifier_values(document):
        if getattr(value, "yaml_plain", False) and _SCHEME.match(value):
            seen.add(path)
            report(path, f"The URI {value!r} at {path} is written as a plain scalar; URIs MUST "
                         "be quoted in YACAL.")
    for path, node in _walk(document, ""):
        if not isinstance(node, dict):
            continue
        key = path.rsplit(".", 1)[-1].split("[", 1)[0]
        for prop in URI_PROPERTIES.get(key, ()):
            values = node.get(prop)
            for i, value in enumerate(values if isinstance(values, list) else [values]):
                where = f"{path}.{prop}" + (f"[{i}]" if isinstance(values, list) else "")
                if getattr(value, "yaml_plain", False) and where not in seen:
                    report(where, f"The URI {value!r} at {where} is written as a plain scalar; "
                                  "URIs MUST be quoted in YACAL.")
        version = node.get("Version")
        if getattr(version, "yaml_plain", False):
            report(f"{path}.Version", f"The version {version!r} at {path}.Version is written as a "
                                      "plain scalar; VersionType and VersionMatchType values "
                                      "MUST be quoted in YACAL.")


def check_identifier_forms(document: Any, out: list[ValidationIssue],
                           context: dict | None = None) -> None:
    """Every IdentifierType value has one of the three forms of ACAL 7.1.2.3.8.

    The schemas' IdentifierType pattern only checks the curly brackets; JACAL 5.1.2.1 says it
    "still allows some undesirable identifiers" and that implementers "SHALL implement the
    necessary extra validation". A value with a space, or one starting with a digit and with no
    scheme, is none of the three forms.
    """
    from .shortids import identifier_values

    for path, value, _refs in identifier_values(document):
        if isinstance(value, str) and not _IDENTIFIER_FORM.fullmatch(value):
            out.append(ValidationIssue(
                severity=Severity.ERROR,
                message=(f"{value!r} at {path} is not an identifier: it is neither an absolute "
                         "URI, nor a short identifier name, nor a string of URI characters with "
                         "bracketed short identifier names."),
                path=path, rule_id=f"acal:{_IDENTIFIER_RULE}",
                spec_ref="ACAL §7.1.2.3.8; JACAL §5.1.2.1",
            ))


_XPATH_SELECTORS = ("XPathAttributeSelector", "XPathEntityAttributeSelector")


def _has(defaults: Any, key: str) -> bool:
    return isinstance(defaults, list) and any(isinstance(d, dict) and key in d for d in defaults)


def check_xpath_versions_determined(document: Any, out: list[ValidationIssue],
                                    context: dict | None = None) -> None:
    """Every XPath expression has a version (XPath Profile 5.3.1, 5.3.5).

    A selector's Path, or an xpathExpression value with no local XPathVersion, "takes its version
    from the nearest enclosing Policy that carries an XPathPolicyDefaultsType. If no enclosing
    policy carries one — and, for a value, there is no local XPathVersion either — the
    expression is invalid". A value in a Request takes it from the Request's
    XPathRequestDefaults; "any value in a decision response" without a local XPathVersion is
    invalid. A referenced policy is not nested in the referencing one, so only the policies
    that enclose the expression where it is written count.
    """
    def report(path: str, message: str) -> None:
        out.append(ValidationIssue(
            severity=Severity.ERROR, message=message, path=path,
            rule_id="acal:xpath-version-determined",
            spec_ref="ACAL XPath Profile §5.3.1, §5.3.5",
        ))

    def walk(node: Any, path: str, policy_has: bool, request_has: bool, container: str | None):
        if isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]", policy_has, request_has, container)
            return
        if not isinstance(node, dict):
            return
        if "XPathCategory" in node and "XPath" in node and "XPathVersion" not in node:
            determined = policy_has if container == "Policy" else (
                request_has if container == "Request" else False)
            if not determined:
                where = {"Policy": "no enclosing Policy carries an XPathPolicyDefaults",
                         "Request": "the Request carries no XPathRequestDefaults",
                         "Response": "a value in a Response must carry its own"}.get(
                             container or "", "no Defaults object applies")
                report(path, f"The xpathExpression value at {path} has no XPathVersion, "
                             f"and {where}.")
        for key, value in node.items():
            child = f"{path}.{key}" if path else key
            if key == "Content":
                continue
            if key == "Policy" and isinstance(value, (dict, list)):
                for j, pol in enumerate(value if isinstance(value, list) else [value]):
                    where = f"{child}[{j}]" if isinstance(value, list) else child
                    has = policy_has or (isinstance(pol, dict)
                                         and _has(pol.get("PolicyDefaults"), "XPathPolicyDefaults"))
                    walk(pol, where, has, False, "Policy")
                continue
            if key == "Request" and isinstance(value, dict):
                walk(value, child, False,
                     _has(value.get("RequestDefaults"), "XPathRequestDefaults"), "Request")
                continue
            if key in ("Response", "SharedVariableDefinition"):
                walk(value, child, False, False, key)
                continue
            if key in _XPATH_SELECTORS and isinstance(value, dict) and not policy_has:
                report(child, f"The {key} at {child} has no XPath version: no enclosing Policy "
                              "carries an XPathPolicyDefaults.")
            walk(value, child, policy_has, request_has, container)

    walk(document, "", False, False, None)


# The JSONPath Profile's selectors add no properties to the Core types they extend (JSONPath
# Profile 5.2.1, 5.2.2; ACAL 7.21-7.23). Its JACAL schema refers to the open core definition,
# so an unknown property passes that schema; JACAL's mapping rules give closed definitions
# (JACAL 5.2.3), and the YACAL and XACML 4.0 forms close them too.
_SELECTOR_PROPERTIES = {
    "JSONPathAttributeSelector": frozenset({"Category", "DataType", "MustBePresent", "Path"}),
    "JSONPathEntityAttributeSelector": frozenset({"DataType", "Expression", "MustBePresent", "Path"}),
}


def check_selector_properties(document: Any, out: list[ValidationIssue],
                              context: dict | None = None) -> None:
    for path, node in _walk(document, ""):
        if not isinstance(node, dict):
            continue
        for key, allowed in _SELECTOR_PROPERTIES.items():
            body = node.get(key)
            if not isinstance(body, dict):
                continue
            for prop in sorted(set(body) - allowed):
                where = f"{path}.{key}.{prop}" if path else f"{key}.{prop}"
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=f"{key} has no property {prop!r}; its properties are "
                            f"{', '.join(sorted(allowed))}.",
                    path=where, rule_id="acal:selector-properties",
                    spec_ref="ACAL JSONPath Profile §5.2; ACAL §7.21-7.23; JACAL §5.2.3",
                ))


# Properties the ACAL model types as integers (NonNegativeInteger). In YACAL an integer is a YAML
# integer scalar and "A YAML float scalar SHALL NOT represent LiteralIntegerType" (5.4.4.5; 5.3.2
# table: Integer "MUST resolve as integer under the Core Schema"); JSON Schema's "integer" accepts
# 3.0, so the schema does not see it. In JACAL a number with a zero fraction is an integer.
_INTEGER_PROPERTIES = frozenset({"MaxDelegationDepth"})


def check_integer_properties(document: Any, out: list[ValidationIssue],
                             context: dict | None = None) -> None:
    if (context or {}).get("serialization") != "yacal":
        return
    for path, node in _walk(document, ""):
        if not isinstance(node, dict):
            continue
        for prop in _INTEGER_PROPERTIES & set(node):
            if isinstance(node[prop], float):
                where = f"{path}.{prop}" if path else prop
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=f"{prop} is the float scalar {node[prop]!r}; in YACAL an integer is "
                            "written as a YAML integer scalar.",
                    path=where, rule_id="acal:integer-scalar",
                    spec_ref="YACAL §5.3.2, §5.4.4.5",
                ))


def _entity_values(node: Any, path: str):
    """(path, entity) for every entity value written as a value (not PolicyIssuer, whose
    uniqueness the catalog checks): an object of Content and/or Attribute, possibly with its
    DataType, in a Value position."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "Body":
                continue
            child = f"{path}.{key}" if path else key
            if key == "Value":
                items = value if isinstance(value, list) else [value]
                for i, item in enumerate(items):
                    where = f"{child}[{i}]" if isinstance(value, list) else child
                    if (isinstance(item, dict) and set(item) <= {"DataType", "Content", "Attribute"}
                            and set(item) & {"Content", "Attribute"}):
                        yield where, item
            yield from _entity_values(value, child)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from _entity_values(item, f"{path}[{i}]")


def check_entity_value_attributes(document: Any, out: list[ValidationIssue],
                                  context: dict | None = None) -> None:
    """Attributes of an entity value are unique (ACAL 7.47): by AttributeId, DataType and
    Issuer, with the identifier-equality, DataType default and absent-Issuer semantics of 7.35.
    The catalog checks this for PolicyIssuer and ResultEntity; an entity *value* is checked here."""
    from .constraints import _Identifiers

    ids = _Identifiers(document, context)
    for path, entity in _entity_values(document, ""):
        attributes = entity.get("Attribute")
        if not isinstance(attributes, list):
            continue
        seen: dict = {}
        for i, attr in enumerate(attributes):
            if not isinstance(attr, dict):
                continue
            key = (ids.decided(attr.get("AttributeId"), f"$.{path}"),
                   ids.decided(attr.get("DataType") or DT_STRING, f"$.{path}"),
                   attr.get("Issuer"))
            if None in key[:2]:
                continue
            if key in seen:
                out.append(ValidationIssue(
                    severity=Severity.ERROR,
                    message=(f"The entity value at {path} has two Attributes with AttributeId "
                             f"{attr.get('AttributeId')!r}, the same DataType and the same Issuer."),
                    path=f"{path}.Attribute[{i}]", rule_id="acal:entity-attribute-unique",
                    spec_ref="ACAL §7.47, §7.35",
                ))
            seen[key] = i
