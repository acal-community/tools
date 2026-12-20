"""The acceptance test for the shared model rules (issue #29): the same policy written in
YAML, JSON and XML gets the same verdict and the same findings.

Every YACAL and JACAL fixture of the two validators (valid, constraint-invalid, incomplete)
is written as XACML 4.0 by acal-core's writer and validated by xacml-validate. The original
validator and the XML validator must agree:

- on the verdict: PASS, FAIL or INCOMPLETE;
- on the catalog and supplementary findings, compared by bare rule name (the part after the
  validator's prefix), whenever the XACML 4.0 schemas let the document through.

Where the XACML 4.0 schemas reject the XML first, an XSD identity constraint or assertion has
caught the same defect earlier; the verdict must still be FAIL.

One defect has no XML form: a bare value whose JSON or YAML type cannot denote its parent's
DataType (the string "42" under Integer). In XML every value is text, so writing it would turn
the defect into a valid value; the writer refuses instead, and that refusal is the expected
outcome for exactly those documents. Fixtures that fail their own
serialization's syntax or structure (JSON Schema, YAML, JSON lint) are not part of the
comparison: they test the serialization, not the shared rules.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import ruamel.yaml
from click.testing import CliRunner

from acal_core.writers.xacml import XACMLWriterError, to_string
from jacal_validator.cli import main as jacal_validate
from xacml_validator.cli import main as xacml_validate
from yacal_validator.cli import main as yacal_validate

REPO = Path(__file__).resolve().parents[2]
SOURCES = {
    "yacal": (REPO / "yacal-validator" / "tests" / "fixtures", "*.yaml", yacal_validate),
    "jacal": (REPO / "jacal-validator" / "tests" / "fixtures", "*.json", jacal_validate),
}
_SERIALIZATION_PREFIXES = ("jsonschema:", "yaml:", "json:", "parse:")


def _cases():
    params = []
    for name, (root, pattern, _) in SOURCES.items():
        for kind in ("valid", "invalid", "incomplete"):
            for path in sorted((root / kind).glob(pattern)):
                params.append(pytest.param(name, path, id=f"{name}/{kind}/{path.name}"))
    return params


def _load(path: Path):
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    return ruamel.yaml.YAML(typ="safe").load(path.read_text(encoding="utf-8"))


# Model rules about how a representation writes a value, not about the model: the same document
# written as XACML 4.0 has no such form to get wrong (ACAL 7.36; JACAL 5.2.2.1; YACAL 5.1.3, 5.4.4).
_REPRESENTATION_RULES = {"typed-value-form", "yacal-quoting", "integer-scalar", "content-body"}


def _outcome(command, path: Path) -> tuple[str, set[str], list[str]]:
    result = CliRunner().invoke(command, ["--json", str(path)])
    data = json.loads(result.stdout)
    verdict = "FAIL" if not data["valid"] else ("INCOMPLETE" if data["incomplete"] else "PASS")
    errors = [i["rule_id"] or "" for i in data["issues"] if i["severity"] == "error"]
    bare = {r.split(":", 1)[1] for r in errors
            if ":" in r and r.split(":", 1)[0] in ("yacal", "jacal", "xacml")}
    return verdict, bare, errors


@pytest.mark.parametrize("source, path", _cases())
def test_same_verdict_and_findings_in_xml(local_spec, source, path):
    _, _, command = SOURCES[source]
    verdict, findings, errors = _outcome(command, path)
    if any(e.startswith(_SERIALIZATION_PREFIXES) for e in errors):
        pytest.skip("fails its own serialization's syntax or structure; not a shared-rules case")
    if findings & _REPRESENTATION_RULES:
        pytest.skip("breaks a rule on how its own representation writes values (typed forms, "
                    "YACAL quoting and scalars, Content body forms); XML writes them differently")
    try:
        xml = to_string(_load(path))
    except XACMLWriterError as exc:
        if "cannot denote a value of DataType" in str(exc):
            assert verdict == "FAIL" and "value-representation-matches-datatype" in findings, errors
            return
        pytest.fail(f"a structurally valid {source} document must be writable as XACML 4.0: {exc}")
    xml_path = local_spec / (path.stem + ".xml")
    xml_path.write_text(xml, encoding="utf-8")
    xml_verdict, xml_findings, xml_errors = _outcome(xacml_validate, xml_path)

    assert xml_verdict == verdict, (verdict, errors, xml_verdict, xml_errors)
    if not any(e.startswith(("xsd:", "xml:")) for e in xml_errors):
        assert xml_findings == findings, (errors, xml_errors)
