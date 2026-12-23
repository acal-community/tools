"""The shared JSON reader refuses an object that repeats a name (JACAL 5.2, ACAL Core 7.1.1 and
7.36), and YAML key identity follows the YAML 1.2.2 Core Schema (Section 3.2.1.1)."""
from __future__ import annotations

from io import StringIO

import pytest
from ruamel.yaml import YAML

from acal_rules import json_text, yaml_core


@pytest.mark.parametrize("text, name, path", [
    ('{"a": 1, "a": 2}', "a", "$"),
    ('{"Rule": {"Id": "r", "Effect": "Permit", "Effect": "Deny"}}', "Effect", "$.Rule"),
    # Equal once escapes are processed.
    ('{"Effect": "Permit", "Eff\\u0065ct": "Deny"}', "Effect", "$"),
    ('{"CombinerInput": [{"Rule": {}, "Rule": {}}]}', "Rule", "$.CombinerInput[0]"),
    ('[{"x": 1}, {"y": 1, "y": 1}]', "y", "$[1]"),
    ('{"a b": {"c": 1, "c": 1}}', "c", "$['a b']"),
    # The same name in two different objects is not a repeat; a repeat in either is.
    ('{"a": {"n": 1}, "b": {"n": 1, "n": 2}}', "n", "$.b"),
])
def test_a_repeated_name_is_refused_and_located(text, name, path):
    with pytest.raises(json_text.DuplicateName) as exc:
        json_text.loads(text)
    assert (exc.value.name, exc.value.path) == (name, path)
    assert repr(name) in str(exc.value) and "JACAL 5.2" in str(exc.value)


def test_distinct_names_read_as_json_does():
    text = '{"a": {"n": 1}, "b": [{"n": 2}, {"n": 3}], "c": "\\u00e9"}'
    import json
    assert json_text.loads(text) == json.loads(text)


def test_options_pass_through():
    from decimal import Decimal
    assert json_text.loads('{"x": 0.10000000000000000001}', parse_float=Decimal) == {
        "x": Decimal("0.10000000000000000001")}
    with pytest.raises(TypeError):
        json_text.loads("{}", object_pairs_hook=dict)


def test_a_duplicate_name_is_a_value_error():
    # Callers that turn any ValueError into a refusal of the input keep doing so.
    assert issubclass(json_text.DuplicateName, ValueError)


def _events(text):
    return list(YAML(typ="rt").parse(StringIO(text)))


@pytest.mark.parametrize("text, repeated", [
    ("a: 1\na: 2\n", "a"),
    ("a: 1\n'a': 2\n", "a"),            # a quoted and a plain string are the same string
    ("1: x\n0x1: y\n", "0x1"),           # the same integer, written in two bases
    ("~: x\nnull: y\n", "null"),         # the same null
    ("!!str 1: x\n'1': y\n", "1"),       # an explicit tag decides the type
    ("- k: 1\n  k: 2\n", "k"),           # inside a sequence
    ("outer:\n  k: 1\n  k: 2\n", "k"),   # inside a nested mapping
    ("1: x\n'1': y\n", None),            # an integer and a string are different keys
    ("1: x\n1.0: y\n", None),            # an integer and a float are different keys
    ("true: x\n'true': y\n", None),
    ("a: {k: 1}\nb: {k: 1}\n", None),    # the same key in two mappings
    ("? [1]\n: x\n? [1]\n: y\n", None),  # collection keys are not compared
])
def test_yaml_key_identity(text, repeated):
    assert yaml_core.repeated_key(_events(text)) == repeated


def test_a_very_long_integer_key_is_compared_without_converting_it():
    # Explicit keys: YAML limits an implicit key to 1024 characters.
    big = "9" * 5000
    assert yaml_core.repeated_key(_events(f"? {big}\n: x\n? +{big}\n: y\n")) == f"+{big}"


def test_long_keys_in_other_bases_are_compared_without_decimal_text():
    # Integers are compared by value; a long hexadecimal or octal key is never written as
    # decimal text, which CPython refuses past 4300 digits.
    hexkey, octkey = "0x" + "f" * 6000, "0o" + "7" * 6000
    assert yaml_core.repeated_key(_events(f"? {hexkey}\n: x\n? {octkey}\n: y\n")) is None
    assert yaml_core.repeated_key(_events(f"? {hexkey}\n: x\n? {hexkey}\n: y\n")) == hexkey
    assert yaml_core.repeated_key(_events("16: x\n0x10: y\n")) == "0x10"


@pytest.mark.parametrize("key", ["9" * 1_000_000, "0x" + "f" * 1_000_000, "0o" + "7" * 1_000_000],
                         ids=["decimal", "hexadecimal", "octal"])
def test_a_key_of_a_million_digits_is_compared_promptly(key):
    # Time in proportion to the key's length, in every base: a decimal of more than 4300
    # significant digits is compared by its digits, not converted (a quadratic conversion).
    import time
    events = _events(f"? {key}\n: x\n? {key}\n: y\n")
    start = time.perf_counter()
    assert yaml_core.repeated_key(events) == key
    assert time.perf_counter() - start < 5


def test_long_decimal_keys_compare_by_sign_and_digits():
    long = "1" + "0" * 5000
    assert yaml_core.repeated_key(_events(f"? {long}\n: x\n? +000{long}\n: y\n")) == f"+000{long}"
    assert yaml_core.repeated_key(_events(f"? {long}\n: x\n? -{long}\n: y\n")) is None
