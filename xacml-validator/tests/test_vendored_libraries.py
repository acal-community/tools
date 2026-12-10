"""The vendored xmlschema and elementpath: isolation, provenance, and the elementpath fix.

The fix makes the XPath kind test element(*, T) match on type derivation, as XPath 2.0
requires, where upstream cast the element's typed value to T. Two assertions in the ACAL core
schema depend on it; without it the schema fails to load.
"""
from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from xacml_validator import validator
from xacml_validator._vendor import elementpath, xmlschema
from xacml_validator.validator import SchemaLoadError, load_schema

VENDOR = Path(validator.__file__).parent / "_vendor"


# --- the fix ----------------------------------------------------------------------------------

# Two types derived from one base, and an unrelated type with the same content.
_SCHEMA = """\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
           xmlns:p="urn:t" targetNamespace="urn:t" elementFormDefault="qualified">
  <xs:complexType name="Base"/>
  <xs:complexType name="D1"><xs:complexContent><xs:extension base="p:Base"/></xs:complexContent></xs:complexType>
  <xs:complexType name="D2"><xs:complexContent><xs:extension base="p:Base"/></xs:complexContent></xs:complexType>
  <xs:complexType name="Other"/>
  <xs:element name="d1" type="p:D1"/>
  <xs:element name="d2" type="p:D2"/>
  <xs:element name="other" type="p:Other"/>
  <xs:element name="root">
    <xs:complexType>
      <xs:choice maxOccurs="unbounded">
        <xs:element ref="p:d1"/><xs:element ref="p:d2"/><xs:element ref="p:other"/>
      </xs:choice>
      <!-- The form the ACAL core schema uses for PolicyDefaults and RequestDefaults. -->
      <xs:assert test="every $elt in element(*, p:Base) satisfies (every $following in
          $elt/following-sibling::element(*, p:Base) satisfies
          not(namespace-uri($elt) = namespace-uri($following)
              and local-name($elt) = local-name($following)))"/>
    </xs:complexType>
  </xs:element>
</xs:schema>
"""


@pytest.fixture(scope="module")
def schema():
    # Upstream elementpath 5.1.4 raises TypeError here, while building the schema.
    return xmlschema.XMLSchema11(_SCHEMA)


def _doc(*children: str) -> str:
    return '<root xmlns="urn:t">' + "".join(f"<{c}/>" for c in children) + "</root>"


def test_derived_types_match_their_base(schema):
    assert not schema.is_valid(_doc("d1", "d1"))
    assert not schema.is_valid(_doc("d2", "other", "d2"))


def test_different_derived_elements_may_appear_together(schema):
    assert schema.is_valid(_doc("d1", "d2"))
    assert schema.is_valid(_doc("d1"))


def test_unrelated_type_does_not_match(schema):
    assert schema.is_valid(_doc("other", "other", "d1"))


def test_count_form_matches_derived_types():
    """The regression test offered upstream with the fix."""
    schema = xmlschema.XMLSchema11(_SCHEMA.replace(
        _SCHEMA[_SCHEMA.index("<xs:assert"):_SCHEMA.index("</xs:complexType>\n  </xs:element>")],
        '<xs:assert test="count(element(*, p:Base)) le 2"/>\n    ',
    ))
    assert schema.is_valid(_doc("d1", "d2"))
    assert not schema.is_valid(_doc("d1", "d2", "d1"))
    assert schema.is_valid(_doc("d1", "d2", "other", "other"))


# The other branches of the kind test are upstream's, unchanged; check them all the same.
_BRANCHES = """\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
           xmlns:p="urn:b" targetNamespace="urn:b" elementFormDefault="qualified">
  <xs:complexType name="Base"/>
  <xs:complexType name="D1"><xs:complexContent><xs:extension base="p:Base"/></xs:complexContent></xs:complexType>
  <xs:element name="d1" type="p:D1"/>
  <xs:element name="n" type="p:D1" nillable="true"/>
  <xs:element name="root">
    <xs:complexType>
      <xs:choice maxOccurs="unbounded"><xs:element ref="p:d1"/><xs:element ref="p:n"/></xs:choice>
      <xs:assert test="count(element()) = count(*)"/>
      <xs:assert test="count(element(p:d1, p:Base)) le 1"/>
      <xs:assert test="count(element(*, p:Base)) = count(*[not(@xsi:nil)])"
                 xpathDefaultNamespace="##targetNamespace"
                 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"/>
      <xs:assert test="count(element(*, p:Base?)) = count(*)"/>
    </xs:complexType>
  </xs:element>
</xs:schema>
"""


def test_wildcard_named_and_nilled_branches():
    schema = xmlschema.XMLSchema11(_BRANCHES)
    xsi = 'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    assert schema.is_valid(f'<root xmlns="urn:b" {xsi}><d1/><n xsi:nil="true"/><n/></root>')
    # A second d1 breaks only the named test, element(p:d1, p:Base).
    assert not schema.is_valid(f'<root xmlns="urn:b" {xsi}><d1/><d1/></root>')


# --- isolation and provenance -----------------------------------------------------------------

def test_vendored_copies_never_load_an_installed_xmlschema_or_elementpath():
    code = (
        "import sys\n"
        "from xacml_validator import validator\n"
        "from xacml_validator._vendor import xmlschema\n"
        "xmlschema.XMLSchema11('<xs:schema xmlns:xs=\"http://www.w3.org/2001/XMLSchema\"/>')\n"
        "leaked = sorted(m for m in sys.modules if m.split('.')[0] in ('xmlschema', 'elementpath'))\n"
        "assert not leaked, leaked\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


_UNREWRITTEN = re.compile(r"^\s*(?:import|from)\s+(?:xmlschema|elementpath)\b", re.MULTILINE)


def test_every_vendored_import_is_rewritten():
    offenders = [
        str(p.relative_to(VENDOR)) for p in VENDOR.rglob("*.py")
        if _UNREWRITTEN.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_notice_names_the_vendored_releases_and_licences_are_present():
    notice = (VENDOR / "NOTICE.md").read_text(encoding="utf-8")
    assert f"| `xmlschema` | <https://github.com/sissaschool/xmlschema> | {xmlschema.__version__} |" in notice
    assert f"| `elementpath` | <https://github.com/sissaschool/elementpath> | {elementpath.__version__} |" in notice
    for name in ("xmlschema", "elementpath"):
        assert "MIT License" in (VENDOR / name / "LICENSE").read_text(encoding="utf-8")


def test_the_fix_is_present_in_the_vendored_elementpath():
    source = (VENDOR / "elementpath" / "xpath2" / "_xpath2_operators.py").read_text(encoding="utf-8")
    assert "def _element_derives_from(" in source
    assert "is_instance(item.typed_value, type_annotation, self.parser)" not in source


# --- the schemas' assertions are all built ----------------------------------------------------

def _paths(schema_paths):
    return (
        schema_paths["core_structure_path"],
        schema_paths["xpath_structure_path"],
        schema_paths["jsonpath_structure_path"],
    )


def test_every_declared_assertion_is_built(schema_paths):
    paths = _paths(schema_paths)
    schema = load_schema(*paths)
    declared = sum((validator.declared_asserts(p) for p in paths), start=Counter())
    assert sum(declared.values()) > 0
    assert validator.built_asserts(schema) == declared


def test_a_missing_assertion_stops_the_load(schema_paths, monkeypatch):
    monkeypatch.setattr(validator, "built_asserts", lambda schema: Counter())
    load_schema.cache_clear()
    try:
        with pytest.raises(SchemaLoadError, match="do not match"):
            load_schema(*_paths(schema_paths))
    finally:
        load_schema.cache_clear()
