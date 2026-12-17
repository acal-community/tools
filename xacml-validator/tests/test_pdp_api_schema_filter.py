"""The PDP API XML schema helpers at the repository root (for PEP implementers): the XSLT
stylesheet and its Python alternative must keep the same declarations, and those must still form
a working schema for the current full XACML 4.0 schema. The full schema changes between
specification drafts; this is the check that tells when the kept names have drifted."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from xacml_validator._vendor import xmlschema

ROOT = Path(__file__).resolve().parents[2]
XSLT = ROOT / "acal-core-xml-pdp-api-schema-filter.xsl"
SCRIPT = ROOT / "acal-core-xml-pdp-api-schema-filter.py"

REQUEST = """<Request xmlns="urn:oasis:names:tc:xacml:4.0:core:schema">
  <RequestEntity Category="urn:oasis:names:tc:acal:1.0:subject-category:access-subject">
    <RequestAttribute AttributeId="urn:example:attribute:clearance"
        DataType="urn:oasis:names:tc:acal:1.0:data-type:integer"><Value>4</Value></RequestAttribute>
  </RequestEntity>
</Request>"""
POLICY = """<Policy xmlns="urn:oasis:names:tc:xacml:4.0:core:schema" PolicyId="urn:example:p"
    Version="1.0" CombiningAlgId="urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"/>"""


def _script():
    spec = importlib.util.spec_from_file_location("pdp_api_filter", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stylesheet_and_python_keep_the_same_declarations():
    xslt = XSLT.read_text(encoding="utf-8")
    kinds = {"Element": "element", "ComplexType": "complexType", "SimpleType": "simpleType"}
    keep = _script().KEEP
    for name, kind in kinds.items():
        m = re.search(rf'preservedGlobal{name}Names".*?select="\(([^)]*)\)', xslt)
        assert m, name
        assert set(re.findall(r"'([^']+)'", m.group(1))) == set(keep[kind]), kind


@pytest.fixture(scope="module")
def pdp_api_schema(spec_dir, tmp_path_factory):
    out = tmp_path_factory.mktemp("pdp") / "pdp-api.xsd"
    out.write_text(_script().filter_schema(str(spec_dir / "acal-core-xml-v4.0-schema.xsd")),
                   encoding="utf-8")
    return out


def test_kept_declarations_reference_nothing_dropped(pdp_api_schema):
    assert _script().dangling_references(pdp_api_schema.read_text(encoding="utf-8")) == []


def test_pdp_api_schema_loads_and_validates_requests_only(pdp_api_schema, tmp_path):
    schema = xmlschema.XMLSchema11(str(pdp_api_schema), allow="local")
    request, policy = tmp_path / "request.xml", tmp_path / "policy.xml"
    request.write_text(REQUEST, encoding="utf-8")
    policy.write_text(POLICY, encoding="utf-8")
    assert schema.is_valid(str(request))
    assert not schema.is_valid(str(policy))  # a policy is not part of the PDP API
