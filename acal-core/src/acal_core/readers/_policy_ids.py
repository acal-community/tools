"""Policy identifiers that are not absolute URIs, from spokes.

ACAL types a `PolicyId`, and the `Id` of a policy reference, as an absolute URI. Short
identifiers are not allowed there, so a policy id is always written out in full. ALFA names a
policy with a dotted identifier (`namespace demo { policy root … }` is `demo.root`), which is
never one; XACML 2.0/3.0 typed PolicyId as xs:anyURI, which admits a relative `root`. Both
readers' output goes through `qualify_policy_ids`, which turns every such id into
`<base><name>`. XACML references match ids exactly, so no resolution is needed there: the
definition and every reference are rewritten by the same function. The XACML rewrite is
reported (its author chose the id); the ALFA one is not.

The rule is the attribute ids' (→ spoke-identifiers-stay-if-valid-and-are-qualified-otherwise):
an id that is already a valid identifier URI stays as it is, and the name is percent-encoded
for every character outside the RFC 3986 unreserved set, so the mapping is one-to-one. A
definition and every reference to it are rewritten by the same function. The ALFA reader has
already resolved each reference to its target's full dotted name, against the main file and its
--include files, so a reference to a policy in another file matches the PolicyId that file gets
when converted with the same base. One it could not resolve is qualified as written, and the
reader has reported it.

The rewrite is not a loss. The reader made the id up by joining namespace and name; the source
had no policy id to keep. The mapping is returned for the conversion report.
"""
from __future__ import annotations

from acal_rules.uris import is_valid_identifier_uri

from ._attribute_ids import encode_name
from ._names import OPAQUE

DEFAULT_POLICY_ID_BASE = "https://github.com/acal-community/tools/id/policy/"

# The URI-typed properties that hold a policy's identifier, by the key of their object.
_POLICY_ID_HOLDERS = {"Policy": "PolicyId", "PolicyReference": "Id"}


def qualify_policy_ids(
    doc: dict, *, base: str = DEFAULT_POLICY_ID_BASE
) -> tuple[dict, dict[str, str]]:
    """Rewrite non-URI policy ids and references; return the document and {source id: URI}."""
    if not is_valid_identifier_uri(base):
        raise ValueError(f"The policy id base {base!r} is not a valid absolute URI.")

    mapping: dict[str, str] = {}
    existing: set[str] = set()

    def collect(node, parent_key=None):
        if isinstance(node, dict):
            prop = _POLICY_ID_HOLDERS.get(parent_key or "")
            if prop is not None and isinstance(node.get(prop), str) \
                    and is_valid_identifier_uri(node[prop]):
                existing.add(node[prop])
            for key, child in node.items():
                if key in OPAQUE:
                    continue  # data, which may hold any keys at all
                collect(child, key)
        elif isinstance(node, list):
            for item in node:
                collect(item, parent_key)

    collect(doc)

    def rewrite(node, parent_key=None):
        if isinstance(node, dict):
            prop = _POLICY_ID_HOLDERS.get(parent_key or "")
            if prop is not None:
                value = node.get(prop)
                if isinstance(value, str) and not is_valid_identifier_uri(value):
                    new = base + encode_name(value)
                    if new in existing:
                        raise ValueError(
                            f"Policy id {value!r} would become {new!r}, which the document already "
                            "uses for another policy; choose another --policy-id-base.")
                    mapping[value] = node[prop] = new
            for key, child in node.items():
                if key in OPAQUE:
                    continue  # data, which may hold any keys at all
                rewrite(child, key)
        elif isinstance(node, list):
            for item in node:
                rewrite(item, parent_key)

    rewrite(doc)
    return doc, mapping
