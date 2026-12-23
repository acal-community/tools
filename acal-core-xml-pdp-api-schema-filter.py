#!/usr/bin/env python3
"""PDP API XML schema extraction from the full XACML 4.0 XSD, in Python.

A Python alternative to acal-core-xml-pdp-api-schema-filter.xsl, for PEP implementers who do not
run Java. It applies the same filter as the stylesheet: copy the schema, keeping of its top-level
xs:element, xs:complexType and xs:simpleType declarations only those named below, the ones the
PDP API needs (ACAL Core Annex G, the PDP_API package); everything else in the schema is copied
as it is. Like the stylesheet it drops comments, processing instructions and whitespace-only
text, and writes the result indented.

It needs Python 3.9 or later and nothing outside the standard library:

    python3 acal-core-xml-pdp-api-schema-filter.py acal-core-xml-v4.0-schema.xsd \\
        -o acal-core-xml-v4.0-pdp-api-schema.xsd

The kept names must follow the full schema as it changes. `--check` reports any reference in the
output (a type, base type, element reference or substitution group in the XACML namespace) that
names a declaration the output no longer has, and exits non-zero if there is one; run it whenever
the full schema is updated.
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET

XS = "http://www.w3.org/2001/XMLSchema"

# The same lists as the stylesheet's preservedGlobal*Names variables. Keep the two in step.
KEEP = {
    "element": (
        "Request", "ShortIdSetReference", "RequestDefaults", "RequestEntity", "Content", "Body",
        "RequestAttribute", "Value", "MultiRequests", "RequestReference", "RequestEntityReference",
        "Response", "Result", "Status", "StatusCode", "StatusMessage", "StatusDetail",
        "MissingAttributeDetail", "ResultEntity", "Attribute", "Notice", "AttributeAssignment",
        "ApplicablePolicyReference", "Expression", "Argument",
    ),
    "complexType": (
        "RequestType", "RequestDefaultsType", "RequestEntityType", "ContentType",
        "RequestAttributeType", "ValueType", "MultiRequestsType", "RequestReferenceType",
        "ResponseType", "ResultType", "StatusType", "StatusCodeType", "StatusDetailType",
        "MissingAttributeDetailType", "ResultEntityType", "BaseAttributeType", "AttributeType",
        "NoticeType",
        "AttributeAssignmentType", "ExactMatchIdReferenceType", "IdReferenceType",
        "ExpressionType", "ArgumentType",
    ),
    "simpleType": (
        "IdentifierType", "LocalIdentifierType", "MediaType", "ContentEncodingType",
        "DecisionType", "VersionType",
    ),
}

# Attributes whose value names a declaration (a QName, or for memberTypes several).
_REFERENCES = ("type", "base", "ref", "substitutionGroup", "itemType", "memberTypes")


def _root_namespaces(path: str) -> list[tuple[str, str]]:
    """The namespace declarations on the root element, in document order.

    XSD attributes such as type="xacml:RequestType" use prefixes inside their values, which an
    XML library cannot see; ElementTree writes only the declarations its element and attribute
    names need, so the root's declarations are carried across explicitly. A declaration below
    the root is refused rather than handled, since the full schema has none.
    """
    declared: list[tuple[str, str]] = []
    depth = 0
    # Opened here, not by iterparse: Python 3.15 warns about an iterparse that opened its own
    # file and was not closed explicitly.
    with open(path, "rb") as source:
        for event, item in ET.iterparse(source, events=("start-ns", "start", "end")):
            if event == "start-ns":
                if depth > 0:
                    raise SystemExit(f"{path}: a namespace declared below the root element "
                                     f"({item[0]!r}) is not supported")
                declared.append(item)
            elif event == "start":
                depth += 1
            else:
                depth -= 1
    return declared


def _strip_whitespace(element: ET.Element) -> None:
    """Remove whitespace-only text, as xsl:strip-space elements="*" does."""
    for e in element.iter():
        if e.text is not None and not e.text.strip():
            e.text = None
        if e.tail is not None and not e.tail.strip():
            e.tail = None


def filter_schema(source: str) -> str:
    """The PDP API schema, as XML text."""
    namespaces = _root_namespaces(source)
    for prefix, uri in namespaces:
        ET.register_namespace(prefix, uri)
    root = ET.parse(source).getroot()  # ElementTree drops comments and processing instructions
    for child in list(root):
        tag = child.tag if isinstance(child.tag, str) else ""
        kind = tag[len(XS) + 2:] if tag.startswith(f"{{{XS}}}") else None
        if kind in KEEP and child.get("name") not in KEEP[kind]:
            root.remove(child)
    _strip_whitespace(root)
    ET.indent(root, space="   ")
    text = ET.tostring(root, encoding="unicode")
    # Re-declare every root namespace ElementTree did not write itself.
    start = text.index(">")
    head = text[:start]
    missing = "".join(
        f' xmlns:{prefix}="{uri}"' if prefix else f' xmlns="{uri}"'
        for prefix, uri in namespaces
        if not re.search(rf'\sxmlns{":" + prefix if prefix else ""}="', head))
    text = head + missing + text[start:]
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + text + "\n"


def dangling_references(schema_text: str) -> list[str]:
    """References in the XACML target namespace that name no top-level declaration here."""
    root = ET.fromstring(schema_text)
    target = root.get("targetNamespace")
    prefixes = {p: u for p, u in re.findall(r'xmlns:(\w+)="([^"]+)"', schema_text[:schema_text.index(">", 40)])}
    declared = {(child.tag.rsplit("}", 1)[-1], child.get("name")) for child in root
                if isinstance(child.tag, str) and child.get("name")}
    names = {name for _, name in declared}
    found = []
    for e in root.iter():
        for attribute in _REFERENCES:
            for qname in (e.get(attribute) or "").split():
                prefix, _, local = qname.rpartition(":")
                if prefixes.get(prefix) == target and local not in names:
                    found.append(f"{e.tag.rsplit('}', 1)[-1]} {e.get('name') or ''} "
                                 f"{attribute}={qname!r}: no such declaration in the output")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("schema", help="the full XACML 4.0 XSD (acal-core-xml-v4.0-schema.xsd)")
    parser.add_argument("-o", "--output", help="where to write the PDP API schema (default: stdout)")
    parser.add_argument("--check", action="store_true",
                        help="report references to declarations the output lacks, and fail if any")
    args = parser.parse_args()
    text = filter_schema(args.schema)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    if args.check:
        problems = dangling_references(text)
        for p in problems:
            print(p, file=sys.stderr)
        if problems:
            print(f"{len(problems)} dangling reference(s): the kept names no longer match the "
                  "full schema.", file=sys.stderr)
            return 1
        print("No dangling references.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
