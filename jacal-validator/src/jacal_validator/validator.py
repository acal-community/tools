"""JACAL v1.0 (JSON) validation.

Two-layer validation:
  1. Structural JSON Schema (Draft 2020-12) via jsonschema + referencing
  2. Higher-order constraint catalog (constraints.py)

Structural schema passes first; constraints run only if structure is clean.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import jsonschema
from acal_rules.ecma_regex import ECMAValidator, ecma_patterns
from referencing import Registry, Resource

from acal_rules.schema_errors import explain as explain_schema_error

from .base import Severity, ValidationIssue, ValidationResult
from .constraints import evaluate as eval_constraints, load_catalog
from .schemas import PREDEFINED_SHORT_ID_SETS
from .shortids import ShortIdSets
from .proposals import (
    apply as apply_proposal,
    apply_constraints as apply_proposal_constraints,
    load as load_proposal,
    load_constraints as load_proposal_constraints,
)

_JACAL_SPEC_REF = "JACAL §5 / RFC 8259"

_XPATH_INDICATORS = frozenset({
    "XPathPolicyDefaults", "XPathRequestDefaults", "ContextSelectorId",
    "XPathCategory", "XPath", "XPathAttributeSelector", "XPathEntityAttributeSelector",
})
_JSONPATH_INDICATORS = frozenset({
    "JSONPathAttributeSelector", "JSONPathEntityAttributeSelector",
})


def detect_profiles(content: str) -> list[str]:
    profiles: list[str] = []
    if any(f'"{k}"' in content for k in _XPATH_INDICATORS):
        profiles.append("xpath")
    if any(f'"{k}"' in content for k in _JSONPATH_INDICATORS):
        profiles.append("jsonpath")
    return profiles


def validate(
    json_path: Path,
    core_structure_path: Path,
    core_constraints_path: Path,
    xpath_structure_path: Path,
    jsonpath_structure_path: Path,
    include_paths: list[Path] | None = None,
    proposals: list[str] | None = None,
) -> ValidationResult:
    content = json_path.read_text(encoding="utf-8")
    profiles = detect_profiles(content)
    result = ValidationResult(
        format="jacal", profiles=profiles, proposals=list(proposals or [])
    )

    for issue in _lint_json_features(content):
        result.add_issue(issue)

    if not result.valid:
        return result

    oversize: list[str] = []
    try:
        document = _load_json_strict(content, oversize)
    except RecursionError:
        # Nesting deeper than this validator's parser can follow: an input acceptance limit of
        # the validator (ACAL Core 2.1.2, Annex C.2.6), not a fault of the document.
        result.add_issue(ValidationIssue(
            severity=Severity.WARNING,
            message="The document nests deeper than this validator can read; it was not validated.",
            path="$", rule_id="json:nesting-not-evaluated",
        ))
        result.constraints_skipped += 1
        return result
    except _NonJsonToken as exc:
        result.add_issue(ValidationIssue(
            severity=Severity.ERROR,
            message=(
                f"{exc.token} is not a JSON token (RFC 8259); JACAL writes infinity and "
                "not-a-number in the typed object form (JACAL 5.2.2.1 item 3)."
            ),
            path="$",
            rule_id="json:non-standard-number",
            spec_ref=_JACAL_SPEC_REF,
        ))
        return result
    except json.JSONDecodeError as exc:
        result.add_issue(ValidationIssue(
            severity=Severity.ERROR,
            message=f"JSON parse error: {exc}",
            path="$",
            rule_id="parse:json-syntax",
        ))
        return result

    for text in oversize:
        result.add_issue(ValidationIssue(
            severity=Severity.WARNING,
            message=(
                f"An integer of {len(text.lstrip('-'))} decimal digits exceeds what this "
                "validator can convert; the document was not fully validated. ACAL lets an "
                "implementation document such an input acceptance limit (Annex C.2.6)."
            ),
            path="$",
            rule_id="json:integer-not-evaluated",
            spec_ref="ACAL Core Annex C.2.6",
        ))
    result.constraints_skipped += len(oversize)

    if document is None or not isinstance(document, dict):
        result.add_issue(ValidationIssue(
            severity=Severity.ERROR,
            message="Document must be a JSON object.",
            path="$",
            rule_id="parse:not-an-object",
        ))
        return result

    core, registry, ids = _build_registry(
        core_structure_path, xpath_structure_path, jsonpath_structure_path,
        proposals=result.proposals,
    )
    root_schema = _composed_root(ids, profiles)
    registry = registry.with_resource(root_schema["$id"], Resource.from_contents(root_schema))
    # ECMA-262 pattern semantics, as JSON Schema and ACAL 7.1.2.2 require (acal_rules.ecma_regex).
    validator = ECMAValidator({"$ref": root_schema["$id"]}, registry=registry)

    with ecma_patterns():
        schema_errors = list(validator.iter_errors(document))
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
        shortid_sets = _short_id_sets(core_constraints_path, document, extra_docs)
        issues, total, evaluated, skipped = eval_constraints(
            document, catalog, extra_docs,
            shortid_sets=shortid_sets,
            predefined_set_files=dict(PREDEFINED_SHORT_ID_SETS),
        )
        result.constraints_total = total
        result.constraints_evaluated = evaluated
        result.constraints_skipped += skipped
        for issue in issues:
            result.add_issue(issue)

    return result


class _NonJsonToken(ValueError):
    """NaN, Infinity or -Infinity: tokens Python's json module accepts but RFC 8259 does not."""

    def __init__(self, token: str) -> None:
        self.token = token
        super().__init__(token)


def _reject_constant(token: str) -> Any:
    raise _NonJsonToken(token)


def _load_json_strict(content: str, oversize: list[str] | None = None) -> Any:
    """Parse RFC 8259 JSON, detecting duplicate object keys.

    An integer too long for CPython to convert (a guard against quadratic conversion) is a
    limit of this validator, not a fault of the document: it is replaced by 0 and its text
    recorded in *oversize*, so the caller can report the run as incomplete.
    """
    duplicate_keys: list[str] = []

    def parse_int(text: str) -> int:
        try:
            return int(text)
        except ValueError:
            if oversize is not None:
                oversize.append(text)
            return 0

    def object_pairs_hook(pairs: list[tuple[str, Any]]) -> dict:
        seen: dict[str, Any] = {}
        for key, value in pairs:
            if key in seen:
                duplicate_keys.append(key)
            seen[key] = value
        return seen

    obj = json.loads(content, object_pairs_hook=object_pairs_hook,
                     parse_constant=_reject_constant, parse_int=parse_int)
    if duplicate_keys:
        raise _DuplicateKeyError(duplicate_keys)
    return obj


class _DuplicateKeyError(ValueError):
    def __init__(self, keys: list[str]) -> None:
        self.keys = keys
        super().__init__(f"Duplicate JSON object key(s): {keys}")


def _load_set_file(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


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
            content = p.read_text(encoding="utf-8")
            doc = json.loads(content)
            if doc is not None:
                docs.append(doc)
        except Exception:
            pass
    return docs


_JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


def _lint_json_features(content: str) -> list[ValidationIssue]:
    """Check for JSON conformance issues invisible to the JSON parser."""
    issues: list[ValidationIssue] = []

    # Duplicate object keys — detected separately in _load_json_strict;
    # check here so we can report before attempting structural validation.
    try:
        _load_json_strict(content)
    except _DuplicateKeyError as exc:
        for key in exc.keys:
            issues.append(ValidationIssue(
                severity=Severity.ERROR,
                message=f"Duplicate JSON object key {key!r} — JACAL documents must have unique keys per object.",
                path="$",
                rule_id="json:duplicate-key",
                spec_ref=_JACAL_SPEC_REF,
            ))
    except (json.JSONDecodeError, _NonJsonToken, RecursionError):
        pass  # reported separately

    # Comments and trailing commas can only occur outside string literals, so blank every
    # string first: a URL such as "https://..." or a value such as "a,}" is not a defect.
    outside_strings = _JSON_STRING.sub('""', content)

    # Line or block comments (non-standard JSON extension)
    if re.search(r'(?://[^\n]*|/\*.*?\*/)', outside_strings, re.DOTALL):
        issues.append(ValidationIssue(
            severity=Severity.ERROR,
            message="JSON comments (// or /* */) are not allowed in JACAL documents.",
            path="$",
            rule_id="json:comment",
            spec_ref=_JACAL_SPEC_REF,
        ))

    # Trailing commas before ] or } (non-standard JSON extension)
    if re.search(r',\s*[}\]]', outside_strings):
        issues.append(ValidationIssue(
            severity=Severity.ERROR,
            message="Trailing commas are not allowed in JACAL documents.",
            path="$",
            rule_id="json:trailing-comma",
            spec_ref=_JACAL_SPEC_REF,
        ))

    return issues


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
    core = _load_json_schema(core_path, proposals=proposals)
    ids = {"core": core.get("$id", "urn:oasis:names:tc:jacal:1.0:core:schema")}
    resources = [(ids["core"], Resource.from_contents(core))]

    xpath = _load_json_schema(xpath_path)
    ids["xpath"] = xpath.get("$id", "urn:oasis:names:tc:jacal:1.0:xpath:schema")
    resources.append((ids["xpath"], Resource.from_contents(xpath)))

    jp = _load_json_schema(jsonpath_path)
    ids["jsonpath"] = jp.get("$id", "urn:oasis:names:tc:jacal:1.0:jsonpath:schema")
    resources.append((ids["jsonpath"], Resource.from_contents(jp)))

    return core, Registry().with_resources(resources), ids


_JSON_ROOT_ID = "urn:jacal-validator:composed-json-root"


def _composed_root(ids: dict[str, str], profiles: list[str]) -> dict:
    core_id = ids["core"]
    if not profiles:
        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": _JSON_ROOT_ID,
            "$ref": core_id,
        }

    xpath_id = ids.get("xpath", "urn:oasis:names:tc:jacal:1.0:xpath:schema")
    jsonpath_id = ids.get("jsonpath", "urn:oasis:names:tc:jacal:1.0:jsonpath:schema")
    defs: dict = {}

    if "xpath" in profiles:
        defs["_xpathPolicy"] = {
            "$dynamicAnchor": "PolicyDefaultsTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathPolicyDefaultsTypeTree",
        }
        defs["_xpathRequest"] = {
            "$dynamicAnchor": "RequestDefaultsTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathRequestDefaultsTypeTree",
        }
        defs["_xpathAttrSel"] = {
            "$dynamicAnchor": "AttributeSelectorTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathAttributeSelectorTypeTree",
        }
        defs["_xpathEntityAttrSel"] = {
            "$dynamicAnchor": "EntityAttributeSelectorTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathEntityAttributeSelectorTypeTree",
        }
        defs["_xpathValue"] = {
            "$dynamicAnchor": "StructuredValueTypeExtensions",
            "$ref": f"{xpath_id}#/$defs/XPathExpressionValueType",
        }

    if "jsonpath" in profiles:
        if "xpath" in profiles:
            defs["_xpathAttrSel"] = {
                "$dynamicAnchor": "AttributeSelectorTypeExtensions",
                "anyOf": [
                    {"$ref": f"{xpath_id}#/$defs/XPathAttributeSelectorTypeTree"},
                    {"$ref": f"{jsonpath_id}#/$defs/JSONPathAttributeSelectorTypeTree"},
                ],
            }
            defs["_xpathEntityAttrSel"] = {
                "$dynamicAnchor": "EntityAttributeSelectorTypeExtensions",
                "anyOf": [
                    {"$ref": f"{xpath_id}#/$defs/XPathEntityAttributeSelectorTypeTree"},
                    {"$ref": f"{jsonpath_id}#/$defs/JSONPathEntityAttributeSelectorTypeTree"},
                ],
            }
        else:
            defs["_jsonpathAttrSel"] = {
                "$dynamicAnchor": "AttributeSelectorTypeExtensions",
                "$ref": f"{jsonpath_id}#/$defs/JSONPathAttributeSelectorTypeTree",
            }
            defs["_jsonpathEntityAttrSel"] = {
                "$dynamicAnchor": "EntityAttributeSelectorTypeExtensions",
                "$ref": f"{jsonpath_id}#/$defs/JSONPathEntityAttributeSelectorTypeTree",
            }

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": _JSON_ROOT_ID,
        "$defs": defs,
        "$ref": core_id,
    }


# NB: a former _patch_core_schema_shape_bugs() removed `unevaluatedProperties: false` from
# AttributeSelectorType / EntityAttributeSelectorType so the XPath profile could add
# ContextSelectorId. The spec schema was since refactored (a BaseAttributeSelectorType was split
# out) and those types no longer carry unevaluatedProperties, so the patch became a no-op and was
# removed. The XPath fixtures' real problem was PolicyDefaults/RequestDefaults cardinality (object
# vs the schema's required array), fixed in the fixtures themselves.
def _load_json_schema(path: Path, proposals: list[str] | None = None) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        schema = json.load(f)
    # Only the core schema; the profile schemas are separate documents, and a proposal
    # that touched one would ship its own fragment for it.
    if proposals and path.name == "acal-core-json-v1.0-schema.json":
        for name in proposals:
            apply_proposal(schema, load_proposal(name), name)
    return schema
