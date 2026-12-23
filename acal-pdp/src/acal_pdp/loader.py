"""Reading the inputs: which serialization each is in, whether it is valid, the document model it
denotes, and the evaluation of every short identifier in it to an absolute URI (Section 8.3).

Only the hub is evaluated. Each input must be XACML 4.0, JACAL or YACAL, identified by content
through the language registry; an XACML 1.0 to 3.0 document, ALFA or Cedar is refused, because
evaluating a spoke would be evaluating a conversion nobody asked for.

The spec files (schemas, constraint catalog, predefined short identifier sets) come from the
validators' schema store: a local specification checkout, read in place, or the published
repository at the pinned release, cached under the user's cache directory as the validators
already do. Nothing is written beside the inputs.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from acal_rules import json_text
from acal_rules.shortids import (
    IDENTIFIER_PROPERTIES, IDENTIFIER_PROPERTIES_BY_PARENT, ShortIdSets, Unresolvable,
)

from .values import JsonNumber

SERIALIZATIONS = {"jacal": "JACAL 1.0 (JSON)", "yacal": "YACAL 1.0 (YAML)", "xacml": "XACML 4.0 (XML)"}

# Validator rule identifiers that report a static type error (Section 8.17.2: processing-error);
# every other validation error is treated as a syntax error.
TYPE_ERROR_RULES = (
    "bag-argument-is-bag", "boolean-expression-datatype", "function-argument-datatype",
    "function-argument-kind", "function-arity", "higher-order-function-one-bag",
    "no-bag-in-single-value-function", "parameter-bag-agreement", "parameter-datatype-agreement",
    "reference-argument-matching",
)


class InputRefused(Exception):
    """An input that is not evaluated: not a hub serialization, unreadable as one, or invalid."""

    def __init__(self, path: Path, reason: str, validation: "Validation | None" = None,
                 invalid_syntax: bool = False) -> None:
        super().__init__(reason)
        self.path = path
        self.reason = reason
        self.validation = validation
        # The reader stopped at something the document may not contain (a value outside its data
        # type's lexical space, a form XACML 4.0 forbids): invalid syntax, not an unreadable file.
        self.invalid_syntax = invalid_syntax


class ToolError(Exception):
    """The evaluator cannot run: the specification files cannot be found, for example."""


@dataclass
class Validation:
    state: str  # "valid", "invalid", "incomplete" or "not-run"
    issues: list[dict] = field(default_factory=list)

    @property
    def type_errors_only(self) -> bool:
        errors = [i for i in self.issues if i["severity"] == "error"]
        return bool(errors) and all(
            any(str(i.get("rule_id") or "").endswith(rule) for rule in TYPE_ERROR_RULES)
            for i in errors)

    def as_json(self) -> dict:
        return {"state": self.state, "issues": self.issues}


@dataclass
class Document:
    path: Path
    format: str
    model: dict | None  # None for an invalid document that cannot be read
    validation: Validation

    def describe(self) -> dict:
        return {"file": str(self.path), "format": self.format,
                "validation": self.validation.as_json()}


# --- Where the specification files come from ----------------------------------------------------

class Spec:
    """The validators' schema stores, one per serialization, all on one source."""

    def __init__(self, source: str | None = None) -> None:
        from acal_validator.config import load as load_config
        settings = load_config().schemas
        self.source = source or settings.source
        self.branch = "local" if source and not source.startswith(("http://", "https://")) else settings.branch
        self._stores: dict[str, Any] = {}

    def store(self, fmt: str):
        if fmt not in self._stores:
            module = {"jacal": "jacal_validator", "yacal": "yacal_validator",
                      "xacml": "xacml_validator"}[fmt]
            schemas = __import__(f"{module}.schemas", fromlist=["SchemaStore"])
            config = __import__(f"{module}.config", fromlist=["resolve_ref"])
            self._stores[fmt] = (schemas, schemas.SchemaStore(
                source=self.source, branch=config.resolve_ref(self.branch)))
        return self._stores[fmt]

    def description(self) -> str:
        schemas, store = self.store("jacal")
        return store.description

    def short_id_sets(self) -> ShortIdSets:
        """The specification's predefined short identifier sets (Annex D), read from the JSON
        identifier files."""
        schemas, store = self.store("jacal")
        sets = ShortIdSets()
        for filename in schemas.PREDEFINED_SHORT_ID_SETS.values():
            try:
                path = store.resolve(filename)
            except Exception as exc:  # noqa: BLE001 - reported as a tool error
                raise ToolError(f"The predefined short identifier set {filename} is not "
                                f"available from {self.source}: {exc}") from exc
            sets.add_predefined(path, lambda p: json.loads(Path(p).read_text(encoding="utf-8")))
        return sets


# --- Detection -------------------------------------------------------------------------------

def detect(path: Path) -> str:
    from acal_core.languages import detect_dialect, get_dialect
    from acal_validator.detect import DetectionError, detect as detect_format

    try:
        fmt = detect_format(path)
    except DetectionError as exc:
        raise InputRefused(path, str(exc)) from None
    except OSError as exc:
        raise ToolError(f"{path}: {exc}") from None
    try:
        dialect = get_dialect(detect_dialect(str(path), fmt))
    except Exception as exc:  # noqa: BLE001 - an unreadable or unknown XACML version
        raise InputRefused(path, f"Its dialect cannot be identified: {exc}") from None
    if not dialect.native:
        raise InputRefused(path, f"It is {dialect.label}, not ACAL. acal-evaluate evaluates "
                                 "XACML 4.0, JACAL and YACAL only; convert it with acal-convert first.")
    return fmt


# --- Validation ------------------------------------------------------------------------------

def validate(path: Path, fmt: str, includes: list[Path], spec: Spec) -> Validation:
    schemas, store = spec.store(fmt)
    module = {"jacal": "jacal_validator", "yacal": "yacal_validator",
              "xacml": "xacml_validator"}[fmt]
    validator = __import__(f"{module}.validator", fromlist=["validate"])
    files = schemas.SCHEMA_FILES
    try:
        core = store.resolve(files["core_structure"])
        xpath = store.resolve(files["xpath_structure"])
        jsonpath = store.resolve(files["jsonpath_structure"])
        catalog = store.resolve(files["core_constraints"])
        schemas.resolve_predefined_sets(store)
    except Exception as exc:  # noqa: BLE001
        raise ToolError(f"The specification files are not available from {spec.source}: {exc}") from exc
    try:
        result = validator.validate(
            path, core_structure_path=core, core_constraints_path=catalog,
            xpath_structure_path=xpath, jsonpath_structure_path=jsonpath,
            include_paths=includes or None,
        )
    except Exception as exc:  # noqa: BLE001
        raise ToolError(f"Validating {path} failed: {exc}") from exc
    issues = [{
        "severity": getattr(i.severity, "value", str(i.severity)).lower(),
        "rule_id": i.rule_id,
        "path": getattr(i, "path", None),
        "message": i.message,
    } for i in result.issues]
    if not result.valid:
        state = "invalid"
    elif getattr(result, "incomplete", False):
        state = "incomplete"
    else:
        state = "valid"
    return Validation(state, issues)


# --- Reading -----------------------------------------------------------------------------------

def _reject_constant(token: str) -> Any:
    raise ValueError(f"{token} is not a JSON token")


def read(path: Path, fmt: str) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ToolError(f"{path}: {exc}") from None
    try:
        if fmt == "jacal":
            # Numbers keep their text, so an integer or double is taken at its exact value
            # (JACAL 5.2.2.1). An object that repeats a name is refused (JACAL 5.2), also when
            # validation was not run (--no-validate).
            model = json_text.loads(text, parse_float=JsonNumber, parse_constant=_reject_constant)
        elif fmt == "yacal":
            from yacal_validator.yaml_loader import load as load_yaml
            loaded = load_yaml(text)
            if loaded.fatal or loaded.oversize:
                raise ValueError("; ".join(i.message for i in loaded.issues) or "unreadable")
            model = loaded.document
        else:
            from acal_core.readers.xacml import (
                XACML4ConformanceError, XACMLInvalidValueError, load as load_xml,
            )
            # The reader's validation mode keeps what typing needs: an untyped parameter
            # argument's text, and entity values (reading R9).
            try:
                model = load_xml(str(path), for_validation=True)
            except (XACMLInvalidValueError, XACML4ConformanceError) as exc:
                # The XML reader converts typed literals (double, integer, boolean) as it reads,
                # so a lexical form outside the data type's lexical space stops it here, where the
                # JSON and YAML readers keep the text for the model rules to report.
                raise InputRefused(path, f"It is not valid {SERIALIZATIONS[fmt]}: {exc}",
                                   invalid_syntax=True) from None
    except InputRefused:
        raise
    except Exception as exc:  # noqa: BLE001 - any failure to read is a refusal of the input
        raise InputRefused(path, f"It cannot be read as {SERIALIZATIONS[fmt]}: {exc}") from None
    if not isinstance(model, dict) or len(model) != 1:
        raise InputRefused(path, "It is not one ACAL document.")
    return model


def load(path: Path, includes: list[Path], spec: Spec, run_validation: bool) -> Document:
    fmt = detect(path)
    same_format = [p for p in includes if _safe_detect(p) == fmt]
    validation = (validate(path, fmt, same_format, spec) if run_validation
                  else Validation("not-run"))
    try:
        model = read(path, fmt)
    except InputRefused as exc:
        if not (exc.invalid_syntax or validation.state == "invalid"):
            raise
        # An invalid document, whichever serialization carries it: --invalid decides what it
        # gives (Section 8.17.2), as for one the validator rejects. It has no model.
        issues = list(validation.issues)
        if exc.invalid_syntax:
            issues.append({"severity": "error", "rule_id": "read:invalid-syntax", "path": None,
                           "message": exc.reason})
        return Document(path, fmt, None, Validation("invalid", issues))
    return Document(path, fmt, model, validation)


def _safe_detect(path: Path) -> str | None:
    try:
        return detect(path)
    except (InputRefused, ToolError):
        return None


# --- Section 8.3: short identifiers --------------------------------------------------------

_SCOPES = ("Policy", "SharedVariableDefinition", "Request")
_OPAQUE = ("Body", "ShortIdSet")  # content, and short identifier set definitions


def resolve_identifiers(model: dict, sets: ShortIdSets, path: Path) -> dict:
    """A copy of *model* with every IdentifierType value evaluated to an absolute URI, each in the
    scope of the nearest enclosing policy, shared variable definition or request.

    A document nested deeper than this can follow is refused: an input acceptance limit (Annex
    C.2.6). Python 3.15's JSON parser reads far deeper nesting than earlier versions did, so the
    limit can be met here rather than when the file is parsed."""
    try:
        return _resolve_identifiers(model, sets, path)
    except RecursionError:
        raise InputRefused(path, "It nests deeper than this evaluator can follow (an input "
                                 "acceptance limit, Annex C.2.6).") from None


def _resolve_identifiers(model: dict, sets: ShortIdSets, path: Path) -> dict:
    out = copy.deepcopy(model)

    def evaluate(value: str, refs: Any, where: str) -> str:
        try:
            return sets.scope(refs or []).evaluate(value)
        except Unresolvable as exc:
            raise InputRefused(path, f"{where}: {exc}") from None

    def walk(node: Any, parent_key: str | None, refs: Any, where: str) -> None:
        if isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, parent_key, refs, f"{where}[{i}]")
            return
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            here = f"{where}.{key}"
            if key in _OPAQUE:
                continue
            if isinstance(value, str) and (
                    key in IDENTIFIER_PROPERTIES
                    or parent_key in IDENTIFIER_PROPERTIES_BY_PARENT.get(key, ())):
                node[key] = evaluate(value, refs, here)
                continue
            if key in _SCOPES:
                items = value if isinstance(value, list) else [value]
                for i, item in enumerate(items):
                    if isinstance(item, dict):
                        walk(item, key, item.get("ShortIdSetReference") or [], here)
                continue
            walk(value, key, refs, here)

    walk(out, None, None, "$")
    return out
