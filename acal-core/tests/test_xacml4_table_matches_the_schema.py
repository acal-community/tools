"""The XACML 4.0 element table (shared by the writer and the reader) matches the schema.

For every element the table lists: its attributes, its children in sequence order, which
children repeat, and which attributes and children are required are compared with the
published XSDs. Every non-abstract XACML 4.0 element must be covered by the table. A later
draft that changes the schema fails here, naming the difference.

Needs xacml-validator (for its schema loader) and a spec checkout; skipped without them.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from acal_core.writers.xacml import (
    ELEMENTS, REPEATED, REQUIRED_ATTRIBUTES, REQUIRED_CHILDREN,
)

validator = pytest.importorskip("xacml_validator.validator")

REPO = Path(__file__).resolve().parents[2]
SPEC_DIR = Path(os.environ.get("ACAL_SPEC_DIR", REPO.parent / "xacml-spec"))
NAMESPACES = {
    "urn:oasis:names:tc:xacml:4.0:core:schema",
    "urn:oasis:names:tc:xacml:4.0:xpath:schema",
    "urn:oasis:names:tc:xacml:4.0:jsonpath:schema",
}
# In the table but not in the published schema: the unadopted Metadata proposal.
PROPOSALS = {("Policy", "Metadata"), ("Bundle", "Metadata")}
PROPOSAL_ELEMENTS = {"Metadata"}
# Schema elements the table handles through a slot kind rather than an entry of its own.
BY_SLOT_KIND = {"Condition", "Target", "Content", "Body", "Description", "StatusMessage",
                "ShortIdSetReference", "RequestEntityReference", "Value"}
# What each slot covers in the schema's content model.
EXPRESSION_HEADS = {"Expression", "NonLiteralExpression"}
ITEM_HEADS = {"CombinerInput": ["Policy", "Rule", "PolicyReference"], "Argument": ["Argument"],
              "PolicyDefaults": ["PolicyDefaults"], "RequestDefaults": ["RequestDefaults"]}


def _local(name: str) -> str:
    return name.split("}", 1)[-1]


@pytest.fixture(scope="module")
def schema():
    if not SPEC_DIR.is_dir():
        pytest.skip(f"Spec directory not found: {SPEC_DIR}")
    return validator.load_schema(
        SPEC_DIR / "acal-core-xml-v4.0-schema.xsd",
        SPEC_DIR / "acal-xpath-xml-v4.0-schema.xsd",
        SPEC_DIR / "acal-jsonpath-xml-v4.0-schema.xsd",
    )


def _declared(schema):
    out = {}
    for name, element in schema.maps.elements.items():
        if name.startswith("{") and name[1:].split("}")[0] in NAMESPACES and not element.abstract:
            out[_local(name)] = element
    return out


def _particles(element):
    content = getattr(element.type, "content", None)
    if content is None or not hasattr(content, "iter_elements"):
        return []
    return [(_local(e.name), e.min_occurs, e.max_occurs) for e in content.iter_elements() if e.name]


def test_every_schema_element_is_covered(schema):
    missing = sorted(set(_declared(schema)) - set(ELEMENTS) - BY_SLOT_KIND)
    assert missing == []


@pytest.mark.parametrize("name", sorted(set(ELEMENTS) - PROPOSAL_ELEMENTS))
def test_attributes_match(name, schema):
    element = _declared(schema)[name]
    attributes = {a for a in element.type.attributes if a} if hasattr(element.type, "attributes") else set()
    required = {a for a, d in element.type.attributes.items() if a and d.use == "required"} \
        if hasattr(element.type, "attributes") else set()
    assert set(ELEMENTS[name][0]) == attributes
    assert REQUIRED_ATTRIBUTES.get(name, frozenset()) == required


@pytest.mark.parametrize("name", sorted(set(ELEMENTS) - PROPOSAL_ELEMENTS))
def test_children_match_in_order(name, schema):
    particles = _particles(_declared(schema)[name])
    expected, repeated, required = [], set(), set()
    for key, kind in ELEMENTS[name][1]:
        if (name, key) in PROPOSALS:
            continue
        if kind == "expr":
            heads = None  # one expression particle
        elif kind == "items":
            heads = ITEM_HEADS[key]
        elif kind == "values":
            heads = ["Value"]
        else:
            heads = [key]
        expected.append((key, kind, heads))

    position = 0
    for key, kind, heads in expected:
        if heads is None:
            assert position < len(particles) and particles[position][0] in EXPRESSION_HEADS, (key, particles)
            covered = [particles[position]]
        else:
            covered = particles[position:position + len(heads)]
            assert [p[0] for p in covered] == heads, (key, particles)
        position += len(covered)
        if any(p[2] is None or p[2] > 1 for p in covered) and kind in ("obj", "text", "content"):
            repeated.add((name, key))
        if kind in ("obj", "text", "content", "values", "expr") and all(p[1] >= 1 for p in covered):
            required.add((name, key))
    assert position == len(particles), particles[position:]

    table_repeated = {(n, k) for (n, k) in REPEATED if n == name}
    assert table_repeated == repeated
    table_required = {(n, k) for (n, k) in REQUIRED_CHILDREN if n == name}
    # Condition and Target hold their expression (wrapped); their own presence is optional.
    assert table_required == {r for r in required if r not in PROPOSALS}
