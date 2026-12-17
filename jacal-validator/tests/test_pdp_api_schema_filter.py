"""The PDP API JSON schema helper at the repository root (a jq filter, for PEP implementers) must
still produce a working schema for the current full JACAL schema. The full schema changes between
specification drafts; this is the check that tells when the filter has drifted."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import jsonschema
import pytest

FILTER = Path(__file__).resolve().parents[2] / "acal-core-json-pdp-api-schema-filter.jq"

REQUEST = {"Request": {"RequestEntity": [{
    "Category": "urn:oasis:names:tc:acal:1.0:subject-category:access-subject",
    "RequestAttribute": [{"AttributeId": "urn:example:attribute:clearance",
                          "DataType": "urn:oasis:names:tc:acal:1.0:data-type:integer",
                          "Value": [4]}]}]}}
POLICY = {"Policy": {"PolicyId": "urn:example:p", "Version": "1.0",
                     "CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"}}


@pytest.fixture(scope="module")
def pdp_api_schema(spec_dir):
    if shutil.which("jq") is None:
        pytest.skip("jq is not installed")
    out = subprocess.run(["jq", "-f", str(FILTER), str(spec_dir / "acal-core-json-v1.0-schema.json")],
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def test_filter_keeps_the_request_and_response_forms(pdp_api_schema):
    assert sorted(entry["required"][0] for entry in pdp_api_schema["anyOf"]) == ["Request", "Response"]


def test_kept_definitions_reference_nothing_dropped(pdp_api_schema):
    refs = set(re.findall(r'"\$ref":\s*"#/\$defs/([^"]+)"', json.dumps(pdp_api_schema)))
    assert sorted(refs - set(pdp_api_schema["$defs"])) == []


def test_pdp_api_schema_validates_requests_only(pdp_api_schema):
    validator = jsonschema.validators.validator_for(pdp_api_schema)(pdp_api_schema)
    assert validator.is_valid(REQUEST)
    assert not validator.is_valid(POLICY)  # a policy is not part of the PDP API
