"""Attribute identifiers for spokes that have none an ACAL document can carry.

ACAL's IdentifierType is an absolute URI or a short identifier that resolves through a short
identifier set the containing object references. Three spokes produce attribute ids that are
neither:

- **Cedar** has attribute *names*, not ids, so its reader makes the AttributeId up (`age`,
  `owner.team`).
- **ALFA** lets the author declare any string as an attribute's `id` (`id = "role"`).
- **XACML 2.0/3.0** typed AttributeId as `xs:anyURI`, which admits relative values such as
  `role`, compared as exact strings.

These readers run their output through `qualify_attribute_ids`, which turns every such id into
`<base><name>`. An id that is already a valid identifier stays as it is: an absolute URI, and,
for the `urn` scheme, one whose namespace identifier has RFC 8141 syntax. Registration is not
checked; it cannot be offline, and unregistered URNs are in real use. The name is
percent-encoded (as UTF-8) for every character outside the RFC 3986 unreserved set, `%`
included, so the mapping is one-to-one and reversible, and a context handler applying the same
mapping to requests produces the same ids. The base is a conversion decision: an organization
owns its own attribute namespace, and the default is this project's.

By default the document carries the base once, as a short identifier `attr` in a generated
short identifier set, and each id is written `{attr}<name>`. That is the specification's own
idiom (`{xs}string`), keeps the document readable, and makes the base a one-line change. With
`full_uris` every id is written out in full instead.

Whoever builds requests for the converted policy must send the new ids, so the mapping is
always returned. Whether it is a loss depends on the source: for ALFA and XACML it is (the
author chose the id, and requests sent it), for Cedar it is not (there was no id to lose).
"""
from __future__ import annotations

from urllib.parse import quote

# The identifier-URI rule is shared with the validators (acal-rules), so both apply one rule.
from acal_rules.uris import is_absolute_uri, is_valid_identifier_uri  # noqa: F401

from ._names import OPAQUE

DEFAULT_ATTRIBUTE_ID_BASE = "https://github.com/acal-community/tools/id/attribute/"

# The short identifier name the generated set defines for the base.
SHORT_ID_NAME = "attr"

# Objects whose AttributeId is an attribute's identifier, by the key that holds them.
_ATTRIBUTE_ID_HOLDERS = frozenset({
    "AttributeDesignator", "EntityAttributeDesignator", "AttributeAssignment",
    "AttributeAssignmentExpression", "RequestAttribute", "MissingAttributeDetail",
    # An EntityType's attributes (a PolicyIssuer's, here; entity values are refused).
    "Attribute",
})

# Objects that scope short identifier references (ACAL Core: the nearest containing one of
# these must reference a set that defines the name; nothing is inherited).
_SCOPE_KEYS = ("Policy", "SharedVariableDefinition", "Request", "Response")


def encode_name(value: str) -> str:
    """Percent-encode every character outside the RFC 3986 unreserved set, as UTF-8.

    `{` and `}` are encoded too, so a name can never read as a short identifier reference.
    """
    return quote(value, safe="")


def short_id_set_id(base: str) -> str:
    """The generated set's Id, derived from the base.

    A fixed Id would let two documents with different bases define the same set differently.
    """
    return f"{base}short-ids"


def qualify_attribute_ids(
    doc: dict,
    *,
    base: str = DEFAULT_ATTRIBUTE_ID_BASE,
    full_uris: bool = False,
) -> tuple[dict, dict[str, str]]:
    """Rewrite non-URI attribute ids; return the document and the mapping {source id: URI}.

    The document may come back with a different root: in the short identifier form a bare
    Policy is wrapped in a Bundle, the only place a short identifier set can live.
    """
    if not is_valid_identifier_uri(base):
        raise ValueError(f"The attribute id base {base!r} is not a valid absolute URI.")
    if "Request" in doc or "Response" in doc:
        # A request or response cannot hold the short identifier set, so its ids are written
        # in full: the same URIs a converted policy's {attr}<name> expands to.
        full_uris = True

    mapping: dict[str, str] = {}
    existing = set()

    def collect(node, parent_key=None):
        if isinstance(node, dict):
            if parent_key in _ATTRIBUTE_ID_HOLDERS and isinstance(node.get("AttributeId"), str) \
                    and is_valid_identifier_uri(node["AttributeId"]):
                existing.add(node["AttributeId"])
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
            if parent_key in _ATTRIBUTE_ID_HOLDERS:
                value = node.get("AttributeId")
                if isinstance(value, str) and not is_valid_identifier_uri(value):
                    encoded = encode_name(value)
                    if base + encoded in existing:
                        raise ValueError(
                            f"Attribute id {value!r} would become {base + encoded!r}, which the "
                            "document already uses for another attribute; choose another --id-base.")
                    mapping[value] = base + encoded
                    node["AttributeId"] = (
                        base + encoded if full_uris else f"{{{SHORT_ID_NAME}}}{encoded}"
                    )
            for key, child in node.items():
                if key in OPAQUE:
                    continue  # data, which may hold any keys at all
                rewrite(child, key)
        elif isinstance(node, list):
            for item in node:
                rewrite(item, parent_key)

    rewrite(doc)
    if not mapping or full_uris:
        return doc, mapping

    set_id = short_id_set_id(base)
    if "Policy" in doc and "Bundle" not in doc:
        doc = {"Bundle": {"Policy": [doc["Policy"]]}}
    if "Bundle" not in doc:
        raise ValueError("Short identifiers need a Policy or Bundle document to carry their set.")
    bundle = doc["Bundle"]
    sets = [s for s in bundle.get("ShortIdSet", []) if s.get("Id") != set_id]
    sets.append({"Id": set_id, "ShortId": [{"Name": SHORT_ID_NAME, "Value": base}]})
    doc["Bundle"] = {"ShortIdSet": sets, **{k: v for k, v in bundle.items() if k != "ShortIdSet"}}
    _reference_where_used(doc, set_id)
    return doc, mapping


def _reference_where_used(doc: dict, set_id: str) -> None:
    """Give every scope object that uses `{attr}` a reference to the generated set."""
    marker = "{" + SHORT_ID_NAME + "}"

    def uses(node) -> bool:
        """Whether `node` uses the name outside any nested scope object."""
        if isinstance(node, dict):
            for key, child in node.items():
                if key in _SCOPE_KEYS:
                    continue
                if key == "AttributeId" and isinstance(child, str) and marker in child:
                    return True
                if uses(child):
                    return True
        elif isinstance(node, list):
            return any(uses(item) for item in node)
        return False

    def visit(node):
        if isinstance(node, dict):
            for key, child in list(node.items()):
                if key in _SCOPE_KEYS:
                    for scope in (child if isinstance(child, list) else [child]):
                        if isinstance(scope, dict):
                            if uses(scope):
                                _add_reference(scope, set_id)
                            visit(scope)
                else:
                    visit(child)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(doc)


def _add_reference(scope: dict, set_id: str) -> None:
    refs = list(scope.get("ShortIdSetReference", []))
    if set_id in refs:
        return
    refs.append(set_id)
    # Place it after the identifying keys, where the specification's examples put it.
    items = [(k, v) for k, v in scope.items() if k != "ShortIdSetReference"]
    at = max((i + 1 for i, (k, _) in enumerate(items) if k in ("PolicyId", "Id", "Version")),
             default=0)
    items.insert(at, ("ShortIdSetReference", refs))
    scope.clear()
    scope.update(items)
