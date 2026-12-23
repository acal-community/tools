"""A JSON object that repeats a name is refused, never read as one of its members (JACAL 5.2,
ACAL Core 7.1.1, 7.36), and so is a YAML content document whose mapping repeats a key (YAML
1.2.2 3.2.1.1): in an ACAL object, in an object that only wraps one under its type name, and in
JSON or YAML content in every carrier, base64 included."""
from __future__ import annotations

import base64

import pytest

from acal_core.readers import InvalidContentError, load, load_with_report
from acal_rules.json_text import DuplicateName

SUBJ = "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
ALG = "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides"
X4 = "urn:oasis:names:tc:xacml:4.0:core:schema"
POLICY = ('{"Policy": {"PolicyId": "urn:example:p", "Version": "1", "CombiningAlgId": "' + ALG
          + '", "CombinerInput": [%s]}}')
REQUEST = '{"Request": {"RequestEntity": [{"Category": "' + SUBJ + '", "Content": %s}]}}'
REPEATED_JSON = '{"role": "admin", "role": "guest"}'
REPEATED_YAML = "role: admin\nrole: guest\n"


def _b64(text):
    return base64.b64encode(text.encode()).decode()


def _yacal(content_lines):
    return (f'Request:\n  RequestEntity:\n    - Category: "{SUBJ}"\n      Content:\n'
            + "".join(f"        {line}\n" for line in content_lines))


def _xacml(media, body, encoding=""):
    enc = f' Encoding="{encoding}"' if encoding else ""
    return (f'<Request xmlns="{X4}"><RequestEntity Category="{SUBJ}"><Content MediaType="{media}"'
            f'{enc}><Body>{body}</Body></Content></RequestEntity></Request>')


CASES = [
    # (id, file name, text, the name the refusal gives)
    ("effect-twice", "p.json",
     POLICY % '{"Rule": {"Id": "r", "Effect": "Permit", "Effect": "Deny"}}', "Effect"),
    ("effect-escaped", "p.json",
     POLICY % '{"Rule": {"Id": "r", "Effect": "Permit", "Eff\\u0065ct": "Deny"}}', "Effect"),
    ("rule-wrapper-twice", "p.json",
     POLICY % '{"Rule": {"Id": "r1", "Effect": "Deny"}, "Rule": {"Id": "r2", "Effect": "Permit"}}',
     "Rule"),
    ("root-wrapper-twice", "p.json",
     '{"Policy": {"PolicyId": "urn:example:a"}, "Policy": {"PolicyId": "urn:example:b"}}', "Policy"),
    ("jacal-json-content", "r.json",
     REQUEST % ('{"MediaType": "application/json", "Body": %s}' % REPEATED_JSON), "role"),
    ("jacal-json-base64", "r.json",
     REQUEST % ('{"MediaType": "application/json", "Encoding": "base64", "Body": "%s"}'
                % _b64(REPEATED_JSON)), "role"),
    ("jacal-yaml-text", "r.json",
     REQUEST % '{"MediaType": "application/yaml", "Body": "role: admin\\nrole: guest\\n"}', "role"),
    ("jacal-yaml-base64", "r.json",
     REQUEST % ('{"MediaType": "application/yaml", "Encoding": "base64", "Body": "%s"}'
                % _b64(REPEATED_YAML)), "role"),
    ("yacal-json-text", "r.yaml",
     _yacal(["MediaType: application/json", "Body: '" + REPEATED_JSON + "'"]), "role"),
    ("yacal-json-base64", "r.yaml",
     _yacal(["MediaType: application/json", "Encoding: base64", f"Body: {_b64(REPEATED_JSON)}"]),
     "role"),
    ("yacal-yaml-base64", "r.yaml",
     _yacal(["MediaType: application/yaml", "Encoding: base64", f"Body: {_b64(REPEATED_YAML)}"]),
     "role"),
    ("xacml-json-text", "r.xml", _xacml("application/json", REPEATED_JSON), "role"),
    ("xacml-json-base64", "r.xml",
     _xacml("application/json", _b64(REPEATED_JSON), "base64"), "role"),
    ("xacml-yaml-text", "r.xml", _xacml("application/yaml", REPEATED_YAML), "role"),
]


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("case, filename, text, name", CASES, ids=[c[0] for c in CASES])
def test_a_repeated_name_is_refused(tmp_path, case, filename, text, name, strict):
    path = tmp_path / filename
    path.write_text(text, encoding="utf-8")
    fmt = {"json": "jacal", "yaml": "yacal", "xml": "xacml"}[filename.rsplit(".", 1)[1]]
    with pytest.raises(ValueError) as exc:
        load_with_report(str(path), fmt, strict=strict)
    assert repr(name) in str(exc.value), str(exc.value)
    with pytest.raises(ValueError):
        load(str(path), fmt, strict=strict)


def test_a_repeated_name_in_a_jacal_document_names_where_it_is(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(CASES[0][2], encoding="utf-8")
    with pytest.raises(DuplicateName) as exc:
        load(str(path), "jacal")
    assert exc.value.path == "$.Policy.CombinerInput[0].Rule"


def test_content_is_refused_with_the_check_the_validators_make(tmp_path):
    path = tmp_path / "r.yaml"
    path.write_text(_yacal(["MediaType: application/json", "Body: '" + REPEATED_JSON + "'"]),
                    encoding="utf-8")
    with pytest.raises(InvalidContentError, match="7.36"):
        load(str(path), "yacal")


def test_distinct_keys_that_look_alike_are_not_a_repeat(tmp_path):
    # An integer and a string are different YAML keys (YAML 1.2.2 Core Schema).
    path = tmp_path / "r.json"
    path.write_text(REQUEST % '{"MediaType": "application/yaml", "Body": "1: a\\n\'1\': b\\n"}',
                    encoding="utf-8")
    load(str(path), "jacal")


def test_the_comparison_helper_refuses_a_repeated_name():
    from acal_core.compare import normalize
    with pytest.raises(DuplicateName):
        normalize({"MediaType": "application/json", "Body": REPEATED_JSON}, "Content")
