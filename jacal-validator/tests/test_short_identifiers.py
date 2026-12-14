"""Short-identifier evaluation (ACAL Core 8.3) and the short-identifier-resolves check.

The same tests exist, word for word, in both validators.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from jacal_validator.constraints import evaluate
from jacal_validator.schemas import PREDEFINED_SHORT_ID_SETS, SCHEMA_FILES
from jacal_validator.shortids import (
    IDENTIFIER_PROPERTIES,
    IDENTIFIER_PROPERTIES_BY_PARENT,
    ShortIdSets,
    Unresolvable,
)

CORE = "urn:oasis:names:tc:acal:1.0:core:identifiers"


def _sets(*sets):
    s = ShortIdSets()
    s.add_document({"Bundle": {"ShortIdSet": list(sets)}})
    return s


_XS = {"Id": "urn:x:xs", "ShortId": [
    {"Name": "xs", "Value": "urn:oasis:names:tc:acal:1.0:data-type:"},
    {"Name": "string", "Value": "{xs}string"},
]}


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    "urn:oasis:names:tc:acal:1.0:data-type:string",  # an absolute URI is itself
    "string",                                         # a short identifier name
    "{string}",                                       # a braced name
    "{xs}string",                                     # text around a braced name
])
def test_the_spec_example_values_all_evaluate_to_the_same_uri(value):
    scope = _sets(_XS).scope(["urn:x:xs"])
    assert scope.evaluate(value) == "urn:oasis:names:tc:acal:1.0:data-type:string"


def test_names_from_a_referenced_sets_own_references_are_visible():
    chained = {"Id": "urn:x:top", "ShortIdSetReference": ["urn:x:xs"], "ShortId": []}
    scope = _sets(_XS, chained).scope(["urn:x:top"])
    assert scope.evaluate("{string}") == "urn:oasis:names:tc:acal:1.0:data-type:string"


def test_an_unreferenced_set_contributes_nothing():
    with pytest.raises(Unresolvable) as exc:
        _sets(_XS).scope([]).evaluate("{string}")
    assert exc.value.kind == "unknown-name"


def test_a_referenced_set_that_is_not_available_makes_the_name_undecidable():
    with pytest.raises(Unresolvable) as exc:
        _sets().scope(["urn:x:elsewhere"]).evaluate("{string}")
    assert exc.value.kind == "missing-set"


def test_a_name_defined_differently_in_two_referenced_sets_is_not_guessed():
    a = {"Id": "urn:x:a", "ShortId": [{"Name": "t", "Value": "urn:x:one"}]}
    b = {"Id": "urn:x:b", "ShortId": [{"Name": "t", "Value": "urn:x:two"}]}
    with pytest.raises(Unresolvable) as exc:
        _sets(a, b).scope(["urn:x:a", "urn:x:b"]).evaluate("t")
    assert exc.value.kind == "unknown-name" and "defined differently" in str(exc.value)


def test_a_self_referential_short_identifier_is_reported_not_looped_on():
    loop = {"Id": "urn:x:loop", "ShortId": [{"Name": "a", "Value": "{a}x"}]}
    with pytest.raises(Unresolvable):
        _sets(loop).scope(["urn:x:loop"]).evaluate("{a}")


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------

def _resolves_findings(doc, sets=None, predefined=None):
    issues, total, evaluated, skipped = evaluate(
        doc, {"Rule": []}, shortid_sets=sets, predefined_set_files=predefined)
    return [(i.rule_id, i.path) for i in issues if "short-identifier-resolves" in (i.rule_id or "")], skipped


def _policy(**extra):
    return {"PolicyId": "urn:x:p", "Version": "1.0", "CombiningAlgId": "{deny-unless-permit}", **extra}


def test_a_short_name_with_no_referenced_set_is_an_error():
    found, _ = _resolves_findings({"Policy": _policy()})
    assert found == [("jacal:short-identifier-resolves", "$.Policy.CombiningAlgId")]


def test_a_short_name_from_a_referenced_set_in_the_bundle_passes():
    algs = {"Id": "urn:x:algs", "ShortId": [{"Name": "deny-unless-permit", "Value": "urn:x:dup"}]}
    doc = {"Bundle": {"ShortIdSet": [algs], "Policy": [_policy(ShortIdSetReference=["urn:x:algs"])]}}
    found, _ = _resolves_findings(doc)
    assert found == []


def test_a_nested_policy_does_not_inherit_its_parents_references():
    algs = {"Id": "urn:x:algs", "ShortId": [{"Name": "deny-unless-permit", "Value": "urn:x:dup"}]}
    doc = {"Bundle": {"ShortIdSet": [algs], "Policy": [_policy(
        ShortIdSetReference=["urn:x:algs"],
        CombinerInput=[{"Policy": _policy()}],
    )]}}
    found, _ = _resolves_findings(doc)
    assert found == [("jacal:short-identifier-resolves", "$.Bundle.Policy[0].CombinerInput[0].Policy.CombiningAlgId")]


def test_a_missing_external_set_makes_the_run_incomplete_and_suggests_include():
    issues, total, evaluated, skipped = evaluate(
        {"Policy": _policy(ShortIdSetReference=["urn:x:external"])}, {"Rule": []})
    warnings = [i for i in issues if i.rule_id == "jacal-skip:short-identifier-resolves"]
    assert skipped == 1 and len(warnings) == 1
    assert "--include" in warnings[0].message


def test_a_missing_predefined_set_names_its_file_not_include():
    issues, *_ = evaluate(
        {"Policy": _policy(ShortIdSetReference=[CORE])}, {"Rule": []},
        predefined_set_files={CORE: "acal-core-x-identifiers.x"})
    warnings = [i for i in issues if i.rule_id == "jacal-skip:short-identifier-resolves"]
    assert len(warnings) == 1
    assert "acal-core-x-identifiers.x" in warnings[0].message and "--include" not in warnings[0].message


def test_identifier_properties_are_found_by_parent_where_the_name_is_ambiguous():
    doc = {"Response": {"Result": [{"Status": {"StatusCode": {"Value": "{ok}"}},
                                     "Notice": [{"Id": "{n}"}]}],
                        "Other": {"Value": "{not-an-identifier}", "Id": "{nor-this}"}}}
    found, _ = _resolves_findings(doc)
    assert sorted(p for _, p in found) == [
        "$.Response.Result[0].Notice[0].Id",
        "$.Response.Result[0].Status.StatusCode.Value",
    ]


# ---------------------------------------------------------------------------
# The predefined sets and the identifier-property list, against the loaded spec
# ---------------------------------------------------------------------------

def _load(path: Path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    from ruamel.yaml import YAML  # a declared dependency of both validators
    return YAML(typ="safe").load(text)


def test_every_predefined_set_file_declares_the_set_id_it_is_registered_under(store):
    for set_id, filename in PREDEFINED_SHORT_ID_SETS.items():
        path = store.try_resolve(filename)
        if path is None:
            pytest.skip(f"{filename} is not in this spec version")
        sets = ShortIdSets()
        sets.add_predefined(path, _load)
        assert sets.unreadable_files == []
        assert set_id in sets._sets, f"{filename} does not declare {set_id}"


def _identifier_properties(schema: dict) -> set[tuple[str, str]]:
    """(owning type, property) for every IdentifierType-valued property in a schema."""
    found = set()

    def ref_name(s):
        if isinstance(s, dict):
            if "$ref" in s:
                return s["$ref"].rsplit("/", 1)[-1]
            if s.get("type") == "array" and isinstance(s.get("items"), dict) and "$ref" in s["items"]:
                return s["items"]["$ref"].rsplit("/", 1)[-1]
        return None

    def walk(type_name, node):
        if not isinstance(node, dict):
            return
        for prop, sub in (node.get("properties") or {}).items():
            if ref_name(sub) == "IdentifierType":
                found.add((type_name, prop))
        for key in ("allOf", "anyOf", "oneOf"):
            for part in node.get(key) or []:
                walk(type_name, part)

    for type_name, node in (schema.get("$defs") or {}).items():
        walk(type_name, node)
    return found


# For a property that is an identifier only under some parents, the parent wrapper key
# that holds each owning type.
_PARENT_KEY_OF_TYPE = {
    "FunctionType": "Function",
    "NoticeExpressionType": "NoticeExpression",
    "NoticeType": "Notice",
    "StatusCodeType": "StatusCode",
}


# IdentifierType in a schema, deliberately not checked. Schemas before CSD-02 typed an XPath
# namespace Prefix as IdentifierType; CSD-02 does not, and a prefix such as "md" is not an
# identifier, so checking it would reject every prefixed document.
_NOT_IDENTIFIERS = {("NamespaceDeclarationType", "Prefix")}


@pytest.mark.parametrize("schema_key", ["core_structure", "xpath_structure", "jsonpath_structure"])
def test_the_identifier_property_list_matches_the_schema(store, schema_key):
    path = store.try_resolve(SCHEMA_FILES[schema_key])
    if path is None:
        pytest.skip(f"{SCHEMA_FILES[schema_key]} is not in this spec version")
    for type_name, prop in sorted(_identifier_properties(_load(path))):
        if prop in IDENTIFIER_PROPERTIES or (type_name, prop) in _NOT_IDENTIFIERS:
            continue
        parents = IDENTIFIER_PROPERTIES_BY_PARENT.get(prop)
        assert parents is not None, f"{type_name}.{prop} is IdentifierType but is not checked"
        assert _PARENT_KEY_OF_TYPE.get(type_name) in parents, (
            f"{type_name}.{prop} is IdentifierType but its parent key is not listed for {prop}"
        )


def test_uri_properties_match_the_schema(spec_dir):
    """acal-rules' URI_PROPERTIES lists every property the JSON schema types as URI, by the
    key of the object that holds it, so the uri-values-are-valid check cannot drift."""
    import json

    from acal_rules.constraints import URI_PROPERTIES

    defs = json.loads((spec_dir / "acal-core-json-v1.0-schema.json").read_text())["$defs"]
    # The schema's type names, by the document key of the objects of that type.
    type_key = {
        "PolicyType": "Policy", "RequestType": "Request", "ResponseType": "Response",
        "SharedVariableDefinitionType": "SharedVariableDefinition", "ShortIdSetType": "ShortIdSet",
        "PatternMatchIdReferenceType": "PolicyReference",
        "SharedVariableReferenceType": "SharedVariableReference",
        "ExactMatchIdReferenceType": "ApplicablePolicyReference",
        "IdReferenceType": None,  # a base type, reached through the reference types above
    }
    found: set[tuple[str, str]] = set()

    def walk(node, owner, prop=None):
        if isinstance(node, dict):
            if node.get("$ref") == "#/$defs/URI" and owner and prop:
                found.add((owner, prop))
            for k, v in node.items():
                if k == "properties":
                    for pk, pv in v.items():
                        walk(pv, owner, pk)
                elif k != "$ref":
                    walk(v, owner, prop)
        elif isinstance(node, list):
            for item in node:
                walk(item, owner, prop)

    for name, key in type_key.items():
        if key:
            walk(defs[name], key)
    # Reference types inherit Id from IdReferenceType.
    for ref_key in ("PolicyReference", "SharedVariableReference", "ApplicablePolicyReference"):
        found.add((ref_key, "Id"))
    listed = {(k, p) for k, props in URI_PROPERTIES.items() for p in props}
    assert listed == found
