"""YACAL v1.0 (YAML) validation.

Two-layer validation:
  1. Structural JSON Schema (Draft 2020-12) via jsonschema + referencing
  2. Higher-order constraint catalog (constraints.py)

Structural schema passes first; constraints run only if structure is clean.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import jsonschema
from acal_rules.ecma_regex import ECMAValidator, ecma_patterns
from referencing import Registry, Resource
from ruamel.yaml import YAML

from acal_rules.schema_errors import explain as explain_schema_error

from .base import Severity, ValidationIssue, ValidationResult
from .constraints import evaluate as eval_constraints, load_catalog
from .schemas import PREDEFINED_SHORT_ID_SETS
from .shortids import ShortIdSets
from .yaml_loader import load as load_yacal
from .proposals import (
    apply as apply_proposal,
    apply_constraints as apply_proposal_constraints,
    load as load_proposal,
    load_constraints as load_proposal_constraints,
)

_yaml = YAML()
_yaml.preserve_quotes = True

_XPATH_INDICATORS = frozenset({
    "XPathPolicyDefaults", "XPathRequestDefaults", "ContextSelectorId",
    "XPathCategory", "XPath:", "XPathAttributeSelector", "XPathEntityAttributeSelector",
})
_JSONPATH_INDICATORS = frozenset({
    "MediaType: application/json", 'MediaType: "application/json"',
    "Path: $", "Path: \"$", "Path: '$",
    "JSONPathAttributeSelector", "JSONPathEntityAttributeSelector",
})


def detect_profiles(content: str) -> list[str]:
    profiles: list[str] = []
    if any(k in content for k in _XPATH_INDICATORS):
        profiles.append("xpath")

    # JSONPath selector surface forms in YACAL use the core wrapper keys
    # AttributeSelector / EntityAttributeSelector, so we infer the profile from
    # JSON content markers and the conventional '$'-prefixed path syntax.
    if any(k in content for k in _JSONPATH_INDICATORS):
        profiles.append("jsonpath")
    return profiles


def validate(
    yaml_path: Path,
    core_structure_path: Path,
    core_constraints_path: Path,
    xpath_structure_path: Path,
    jsonpath_structure_path: Path,
    include_paths: list[Path] | None = None,
    proposals: list[str] | None = None,
) -> ValidationResult:
    content = yaml_path.read_text(encoding="utf-8")
    profiles = detect_profiles(content)
    result = ValidationResult(
        format="yacal", profiles=profiles, proposals=list(proposals or [])
    )

    loaded = load_yacal(content)
    for issue in loaded.issues:
        result.add_issue(issue)
    # Unconvertible values (an integer beyond this validator's limit, nesting beyond what it can
    # read) leave the run incomplete, never a clean pass.
    result.constraints_skipped += len(loaded.oversize)
    if loaded.fatal:
        return result
    document_plain = loaded.document

    core, registry, ids = _build_registry(
        core_structure_path, xpath_structure_path, jsonpath_structure_path,
        proposals=result.proposals,
    )
    root_schema = _composed_root(ids, profiles)
    registry = registry.with_resource(root_schema["$id"], Resource.from_contents(root_schema))
    # ECMA-262 pattern semantics, as JSON Schema and ACAL 7.1.2.2 require (acal_rules.ecma_regex).
    validator = ECMAValidator({"$ref": root_schema["$id"]}, registry=registry)

    with ecma_patterns():
        schema_errors = list(validator.iter_errors(document_plain))
    for error in schema_errors:
        # The failing place and reason, not the whole instance (acal_rules.schema_errors).
        for cause in explain_schema_error(error):
            result.add_issue(ValidationIssue(
                severity=Severity.ERROR,
                message=cause.message,
                path=cause.path,
                rule_id=cause.rule,
            ))

    if result.valid and core_constraints_path.exists():
        catalog = load_catalog(core_constraints_path)
        for name in result.proposals:
            apply_proposal_constraints(catalog, load_proposal_constraints(name))
        extra_docs = _load_include_docs(include_paths) if include_paths else []
        shortid_sets = _short_id_sets(core_constraints_path, document_plain, extra_docs)
        issues, total, evaluated, skipped = eval_constraints(
            document_plain, catalog, extra_docs,
            shortid_sets=shortid_sets,
            predefined_set_files=dict(PREDEFINED_SHORT_ID_SETS),
        )
        result.constraints_total = total
        result.constraints_evaluated = evaluated
        result.constraints_skipped += skipped
        for issue in issues:
            result.add_issue(issue)

    return result


def _load_set_file(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return _to_plain(_yaml.load(f))


def _short_id_sets(catalog_path: Path, document: Any, extra_docs: list[Any]) -> ShortIdSets:
    """The short identifier sets available to this document.

    The predefined sets are read from beside the constraint catalog: SchemaStore keeps
    every file it resolves from one source in one directory. A predefined file that is
    absent there stays absent, and a document that references its set is reported
    incomplete, naming the file.
    """
    sets = ShortIdSets()
    for filename in PREDEFINED_SHORT_ID_SETS.values():
        path = catalog_path.parent / filename
        if path.exists():
            sets.add_predefined(path, _load_set_file)
    sets.add_document(document)
    for doc in extra_docs:
        sets.add_document(doc)
    return sets


def _load_include_docs(paths: list[Path]) -> list[Any]:
    docs = []
    for p in paths:
        try:
            loaded = load_yacal(p.read_text(encoding="utf-8"))
            if loaded.document is not None:
                docs.append(loaded.document)
        except Exception:
            pass
    return docs


def _jsonpath(error: jsonschema.ValidationError) -> str:
    parts = list(error.absolute_path)
    if not parts:
        return "$"
    segs = []
    for p in parts:
        segs.append(f"[{p}]" if isinstance(p, int) else f".{p}")
    return "$" + "".join(segs)


def _build_registry(
    core_path: Path,
    xpath_path: Path,
    jsonpath_path: Path,
    proposals: list[str] | None = None,
) -> tuple[dict, Registry, dict[str, str]]:
    # Both profile schemas are required. They define the profile shapes the core schema refers
    # to, so a run without one would quietly validate less than the published schema set.
    missing = [str(p) for p in (core_path, xpath_path, jsonpath_path) if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Schema not found: {', '.join(missing)}")
    core = _load_yaml_schema(core_path, proposals=proposals)
    ids = {"core": core.get("$id", "acal-core-yaml-v1.0-structure.schema.yaml")}
    resources = [(ids["core"], Resource.from_contents(core))]

    xpath = _load_yaml_schema(xpath_path)
    ids["xpath"] = xpath.get("$id", "acal-xpath-yaml-v1.0-structure.schema.yaml")
    resources.append((ids["xpath"], Resource.from_contents(xpath)))

    jp = _load_yaml_schema(jsonpath_path)
    ids["jsonpath"] = jp.get("$id", "acal-jsonpath-yaml-v1.0-structure.schema.yaml")
    resources.append((ids["jsonpath"], Resource.from_contents(jp)))

    return core, Registry().with_resources(resources), ids


_YAML_ROOT_ID = "urn:yacal-validator:composed-yaml-root"


def _composed_root(ids: dict[str, str], profiles: list[str]) -> dict:
    core_id = ids["core"]
    if not profiles:
        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": _YAML_ROOT_ID,
            "$ref": core_id,
        }

    xpath_id = ids.get("xpath", "acal-xpath-yaml-v1.0-structure.schema.yaml")
    jsonpath_id = ids.get("jsonpath", "acal-jsonpath-yaml-v1.0-structure.schema.yaml")
    defs: dict = {}

    if "xpath" in profiles:
        defs["_xpathPolicy"] = {
            "$dynamicAnchor": "PolicyDefaultsTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathPolicyDefaultsTypeExtension",
        }
        defs["_xpathRequest"] = {
            "$dynamicAnchor": "RequestDefaultsTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathRequestDefaultsTypeExtension",
        }
        defs["_xpathAttrSel"] = {
            "$dynamicAnchor": "AttributeSelectorTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathAttributeSelectorTypeExtension",
        }
        defs["_xpathEntityAttrSel"] = {
            "$dynamicAnchor": "EntityAttributeSelectorTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathEntityAttributeSelectorTypeExtension",
        }
        defs["_xpathValue"] = {
            "$dynamicAnchor": "StructuredValueTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathStructuredValueTypeExtension",
        }

    if "jsonpath" in profiles:
        if "xpath" in profiles:
            defs["_xpathAttrSel"] = {
                "$dynamicAnchor": "AttributeSelectorTypeExtensions",
                "anyOf": [
                    {"$ref": f"{xpath_id}#/$defs/XPathAttributeSelectorTypeExtension"},
                    {"$ref": f"{jsonpath_id}#/$defs/JSONPathAttributeSelectorTypeExtension"},
                ],
            }
            defs["_xpathEntityAttrSel"] = {
                "$dynamicAnchor": "EntityAttributeSelectorTypeExtensions",
                "anyOf": [
                    {"$ref": f"{xpath_id}#/$defs/XPathEntityAttributeSelectorTypeExtension"},
                    {"$ref": f"{jsonpath_id}#/$defs/JSONPathEntityAttributeSelectorTypeExtension"},
                ],
            }
        else:
            defs["_jsonpathAttrSel"] = {
                "$dynamicAnchor": "AttributeSelectorTypeExtensions",
                "$ref": f"{jsonpath_id}#/$defs/JSONPathAttributeSelectorTypeExtension",
            }
            defs["_jsonpathEntityAttrSel"] = {
                "$dynamicAnchor": "EntityAttributeSelectorTypeExtensions",
                "$ref": f"{jsonpath_id}#/$defs/JSONPathEntityAttributeSelectorTypeExtension",
            }

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": _YAML_ROOT_ID,
        "$defs": defs,
        "$ref": core_id,
    }


def _load_yaml_schema(path: Path, proposals: list[str] | None = None) -> dict:
    # Schema files may have trailing tabs and duplicate keys in $defs.
    content = path.read_text(encoding="utf-8")
    content = "\n".join(line.rstrip() for line in content.splitlines())
    _schema_yaml = YAML()
    _schema_yaml.allow_duplicate_keys = True
    schema = _to_plain(_schema_yaml.load(content))
    if path.name == "acal-core-yaml-v1.0-structure.schema.yaml":
        # The published schema is used as published. A proposal changes what it admits,
        # and is applied only by name (--proposal), never as a silent repair.
        for name in proposals or []:
            apply_proposal(schema, load_proposal(name), name)
    return schema


def _to_plain(obj: Any) -> Any:
    """Convert ruamel CommentedMap/CommentedSeq to plain Python dicts/lists."""
    if isinstance(obj, dict):
        return {k: _to_plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_plain(i) for i in obj]
    return obj
