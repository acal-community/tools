"""CLI integration tests for acal-converter.

Reader/writer unit tests and format-detection tests live in acal-core/tests/test_core.py.
This file tests only the CLI plumbing: argument handling, --strict/--no-strict, --include,
--debug, --output, and end-to-end conversion via the CLI entrypoint.
"""
import json
import warnings
from pathlib import Path

import pytest
import ruamel.yaml
from click.testing import CliRunner

from acal_core.readers import DEFAULT_ATTRIBUTE_ID_BASE, DEFAULT_POLICY_ID_BASE

from acal_converter import cli
from acal_converter.cli import main
from acal_core.readers.yacal import load as load_yacal
from acal_core.readers.jacal import load as load_jacal
from acal_core import metadata

# Fixtures live in acal-core (canonical fixture set; acal-converter is a thin wrapper)
_TOOLS_DIR = Path(__file__).parent.parent.parent
FIXTURES = _TOOLS_DIR / "acal-core" / "tests" / "fixtures"
XACML3 = FIXTURES / "xacml3"
ALFA = FIXTURES / "alfa"  # Axiomatics PDP 7.x ALFA dialect fixtures

_PAIRS = [
    ("ex01-simple-permit.yaml", "ex01-simple-permit.json"),
    ("ex02-condition.yaml", "ex02-condition.json"),
]


@pytest.fixture
def runner():
    return CliRunner()


# ---------------------------------------------------------------------------
# Basic format conversion via CLI
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("yaml_file,json_file", _PAIRS)
def test_cli_yacal_to_jacal(runner, yaml_file, json_file):
    result = runner.invoke(main, ["--to", "jacal", str(FIXTURES / yaml_file)])
    assert result.exit_code == 0, result.output
    actual = json.loads(result.stdout)
    expected = load_jacal(str(FIXTURES / json_file))
    assert actual == expected


@pytest.mark.parametrize("yaml_file,json_file", _PAIRS)
def test_cli_jacal_to_yacal(runner, yaml_file, json_file):
    result = runner.invoke(main, ["--to", "yacal", str(FIXTURES / json_file)])
    assert result.exit_code == 0, result.output
    yaml = ruamel.yaml.YAML()
    actual = dict(yaml.load(result.stdout))
    expected = load_yacal(str(FIXTURES / yaml_file))
    assert actual == expected


def test_cli_missing_format_empty_file_no_known_extension(runner, tmp_path):
    f = tmp_path / "policy.txt"
    f.write_bytes(b"")
    result = runner.invoke(main, ["--to", "yacal", str(f)])
    assert result.exit_code != 0
    assert "Cannot determine input format" in result.output


def test_cli_explicit_from_overrides_extension(runner, tmp_path):
    import shutil
    src = FIXTURES / "ex01-simple-permit.yaml"
    dst = tmp_path / "policy.txt"
    shutil.copy(src, dst)
    result = runner.invoke(main, ["--from", "yacal", "--to", "jacal", str(dst)])
    assert result.exit_code == 0
    actual = json.loads(result.stdout)
    expected = load_jacal(str(FIXTURES / "ex01-simple-permit.json"))
    assert actual == expected


def test_cli_output_to_file(runner, tmp_path):
    out = tmp_path / "out.json"
    result = runner.invoke(main, ["--to", "jacal", "-o", str(out), str(FIXTURES / "ex01-simple-permit.yaml")])
    assert result.exit_code == 0
    assert out.exists()
    actual = json.loads(out.read_text())
    expected = load_jacal(str(FIXTURES / "ex01-simple-permit.json"))
    assert actual == expected


# ---------------------------------------------------------------------------
# XACML → JACAL via CLI
# ---------------------------------------------------------------------------

def test_cli_xacml_to_jacal(runner):
    result = runner.invoke(main, [
        "--from", "xacml", "--to", "jacal",
        str(XACML3 / "simple-policy.xml"),
    ])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.stdout)
    assert "Policy" in doc


def test_cli_xacml_combiner_parameters_exits_nonzero(runner):
    result = runner.invoke(main, [
        "--from", "xacml", "--to", "jacal",
        str(XACML3 / "combiner-parameters.xml"),
    ])
    assert result.exit_code != 0
    assert "CombinerParameters" in result.output


def test_cli_xacml_request_converts(runner):
    """An XACML 3.0 request converts, IncludeInResult and all, under --strict too."""
    for flag in ("--no-strict", "--strict"):
        result = runner.invoke(main, [
            "--from", "xacml", "--to", "jacal", flag, str(XACML3 / "include-in-result.xml")])
        assert result.exit_code == 0, result.output
        request = json.loads(result.stdout)["Request"]
        assert request["RequestEntity"][0]["RequestAttribute"][0]["IncludeInResult"] is True


# ---------------------------------------------------------------------------
# Axiomatics PDP 7.x ALFA dialect → YACAL/JACAL via CLI
# ---------------------------------------------------------------------------

def test_cli_alfa_to_yacal(runner):
    """Axiomatics PDP 7.x ALFA dialect policy converts to YACAL."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        str(ALFA / "simple-permit.alfa"),
    ])
    assert result.exit_code == 0, result.output
    yaml = ruamel.yaml.YAML()
    doc = dict(yaml.load(result.stdout))
    assert "Policy" in doc
    assert doc["Policy"]["PolicyId"] == DEFAULT_POLICY_ID_BASE + "com.example.SimplePermit"


def test_cli_policy_id_base(runner):
    """--policy-id-base sets the base an ALFA policy's name is qualified with."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal", "--strict",
        "--policy-id-base", "urn:example:policy:",
        str(ALFA / "simple-permit.alfa"),
    ])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.stdout)
    assert doc["Policy"]["PolicyId"] == "urn:example:policy:com.example.SimplePermit"


def test_cli_alfa_to_jacal(runner):
    """Axiomatics PDP 7.x ALFA dialect policy converts to JACAL."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal",
        str(ALFA / "condition.alfa"),
    ])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.stdout)
    # Non-URI ALFA attribute ids are written {attr}<name>, and the set defining `attr` can
    # only live in a Bundle, so the single policy arrives wrapped in one.
    assert [s["ShortId"] for s in doc["Bundle"]["ShortIdSet"]] == [
        [{"Name": "attr", "Value": DEFAULT_ATTRIBUTE_ID_BASE}]]
    assert len(doc["Bundle"]["Policy"]) == 1


def test_cli_full_uris_writes_attribute_ids_out(runner):
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal", "--full-uris",
        str(ALFA / "condition.alfa"),
    ])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.stdout)
    assert "Policy" in doc and "{attr}" not in result.output
    assert DEFAULT_ATTRIBUTE_ID_BASE in result.output


def test_cli_id_base_sets_the_base(runner):
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal", "--full-uris", "--id-base", "urn:acme:attr:",
        str(ALFA / "condition.alfa"),
    ])
    assert result.exit_code == 0, result.output
    assert "urn:acme:attr:" in result.output and DEFAULT_ATTRIBUTE_ID_BASE not in result.output


def test_cli_id_base_must_be_an_absolute_uri(runner):
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal", "--id-base", "attributes/",
        str(ALFA / "condition.alfa"),
    ])
    assert result.exit_code != 0
    assert "not a valid absolute URI" in result.output


def test_cli_alfa_strict_warns_exit_nonzero(runner):
    """--strict turns custom combining algorithm warning into error for Axiomatics PDP 7.x ALFA dialect."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--strict",
        str(ALFA / "custom-combining-algo.alfa"),
    ])
    assert result.exit_code != 0
    assert "myCustomAlgorithm" in result.output


def test_cli_alfa_no_strict_succeeds_with_warning(runner):
    """--no-strict allows custom combining algorithm warning for Axiomatics PDP 7.x ALFA dialect."""
    with warnings.catch_warnings(record=True):
        warnings.simplefilter("always")
        result = runner.invoke(main, [
            "--from", "alfa", "--to", "yacal",
            "--no-strict",
            str(ALFA / "custom-combining-algo.alfa"),
        ])
    assert result.exit_code == 0, result.output


def _first_designator(node):
    """The first AttributeDesignator anywhere under `node`, in document order."""
    if isinstance(node, dict):
        found = node.get("AttributeDesignator")
        if found is not None:
            return found
        for value in node.values():
            hit = _first_designator(value)
            if hit is not None:
                return hit
    elif isinstance(node, list):
        for item in node:
            hit = _first_designator(item)
            if hit is not None:
                return hit
    return None


def test_cli_alfa_include_resolves_shorthands(runner):
    """--include resolves shorthand attributes in Axiomatics PDP 7.x ALFA dialect policies."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--include", str(ALFA / "acal-attributes.alfa"),
        str(ALFA / "shorthand-policy.alfa"),
    ])
    assert result.exit_code == 0, result.output
    yaml = ruamel.yaml.YAML()
    doc = dict(yaml.load(result.stdout))
    rule = doc["Policy"]["CombinerInput"][0]["Rule"]
    # Located structurally: a comparison against a designator is wrapped to bridge
    # bag-to-single-value, so the designator's argument index depends on that shape.
    user_desig = _first_designator(rule["Condition"])
    assert user_desig["Category"] == "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"
    assert user_desig["AttributeId"] == "urn:example:attribute:user-id"


def test_cli_alfa_include_multiple_files(runner):
    """--include can be repeated; all files contribute to the symbol table (Axiomatics PDP 7.x ALFA dialect)."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal",
        "--include", str(ALFA / "acal-attributes.alfa"),
        "--include", str(ALFA / "acal-attributes.alfa"),
        str(ALFA / "shorthand-policy.alfa"),
    ])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.stdout)
    assert "Policy" in doc


def test_cli_alfa_import_stmt_does_not_error(runner):
    """'import' statements in Axiomatics PDP 7.x ALFA dialect do not cause errors when --include is provided."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--include", str(ALFA / "acal-attributes.alfa"),
        str(ALFA / "shorthand-policy.alfa"),
    ])
    assert result.exit_code == 0, result.output


_AX_INCLUDES = [
    str(ALFA / "system.alfa"),
    str(ALFA / "standard-attributes.alfa"),
    str(ALFA / "adaf_standard_attributes.alfa"),
    str(ALFA / "demo-attributes.alfa"),
]  # Axiomatics PDP 7.x ALFA dialect standard include files


def test_cli_alfa_axiomatics_portal(runner):
    """CLI converts portal.alfa (Axiomatics PDP 7.x ALFA dialect) with include chain."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal",
        *[arg for f in _AX_INCLUDES for arg in ("--include", f)],
        str(ALFA / "portal.alfa"),
    ])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.stdout)
    assert "Policy" in doc or "Policy" in doc.get("Bundle", {})


# ---------------------------------------------------------------------------
# --include warning for non-Axiomatics-PDP-7.x-ALFA formats
# ---------------------------------------------------------------------------

def test_cli_include_warns_for_non_alfa(runner, tmp_path):
    """--include with non-Axiomatics PDP 7.x ALFA input emits a warning."""
    yacal_file = tmp_path / "policy.yaml"
    yacal_file.write_text(
        "Policy:\n  PolicyId: test\n  CombinerInput: []\n"
    )
    result = runner.invoke(main, [
        "--from", "yacal", "--to", "jacal",
        "--include", str(ALFA / "acal-attributes.alfa"),
        str(yacal_file),
    ])
    assert "--include is only meaningful for an input that reads declarations" in result.output


# ---------------------------------------------------------------------------
# --debug symbol table dump
# ---------------------------------------------------------------------------

def test_cli_debug_dumps_symbol_table(runner):
    """--debug dumps the symbol table for Axiomatics PDP 7.x ALFA dialect input."""
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal",
        "--debug",
        "--include", str(ALFA / "acal-attributes.alfa"),
        str(ALFA / "shorthand-policy.alfa"),
    ])
    assert result.exit_code == 0, result.output
    assert "ALFA symbol table" in result.output


def test_from_and_to_choices_track_the_registry():
    """acal-convert must offer exactly the formats acal-core declares.

    Guards the drift class that left ALFA out of acal-explain's --from while
    acal_core.load() supported it.
    """
    from acal_core.languages import READ_FORMATS, WRITE_FORMATS

    params = {p.name: p for p in main.params}
    assert tuple(params["from_fmt"].type.choices) == READ_FORMATS
    assert tuple(params["to_fmt"].type.choices) == WRITE_FORMATS


# ---------------------------------------------------------------------------
# --provenance (acal-community/tools#12)
# ---------------------------------------------------------------------------

def test_provenance_stamps_the_source_language(runner, tmp_path):
    out = tmp_path / "out.yaml"
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--provenance", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert result.exit_code == 0, result.output

    doc = load_yacal(str(out))
    recovered = metadata.provenance(doc)
    assert recovered["source_format"] == "alfa"
    assert recovered["tool"].startswith("acal-convert")


def test_provenance_carries_the_fidelity_notes(runner, tmp_path):
    """The whole point of #12: the lossy note outlives the process that found it."""
    out = tmp_path / "out.json"
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "jacal",
        "--provenance", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert result.exit_code == 0, result.output

    recovered = metadata.provenance(load_jacal(str(out)))
    assert recovered["lossy"] is True
    assert any("xpath" in n["message"] for n in recovered["notes"])


def test_provenance_still_reports_fidelity_on_stderr(runner, tmp_path):
    """Stamping must add a record, not swap the one the user already got."""
    out = tmp_path / "out.yaml"
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--provenance", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert result.exit_code == 0
    assert "xpath" in result.output, "fidelity warning disappeared from stderr"


def test_provenance_is_opt_in(runner, tmp_path):
    """Default output must stay schema-valid, so it cannot carry Metadata."""
    out = tmp_path / "out.yaml"
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert result.exit_code == 0, result.output
    assert metadata.read(load_yacal(str(out))) is None


def test_provenance_with_validate_says_the_pass_is_not_conformance(runner, tmp_path):
    """--validate now succeeds on stamped output, so the caveat matters more, not less:
    it is the only thing standing between a PASS and someone reading it as conformance."""
    out = tmp_path / "out.yaml"
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--provenance", "--validate", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert "proposed, not adopted" in result.output
    assert "not a conformance result" in result.output


def test_provenance_validation_applies_the_metadata_proposal(runner, tmp_path, monkeypatch):
    """The converter wrote the Metadata, so it is the one that has to name the proposal
    admitting it — rather than asking the validator to be lenient in general."""
    seen: list[list[str]] = []

    class _Result:
        returncode = 0

    monkeypatch.setattr(
        cli.subprocess, "run",
        lambda argv, **kw: seen.append(argv) or _Result(),
    )

    out = tmp_path / "out.yaml"
    runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--provenance", "--validate", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert seen and seen[0][0] == "yacal-validate"
    assert seen[0][-2:] == ["--proposal", "metadata"]


def test_validation_without_provenance_names_no_proposal(runner, tmp_path, monkeypatch):
    seen: list[list[str]] = []

    class _Result:
        returncode = 0

    monkeypatch.setattr(
        cli.subprocess, "run",
        lambda argv, **kw: seen.append(argv) or _Result(),
    )

    out = tmp_path / "out.yaml"
    runner.invoke(main, [
        "--from", "alfa", "--to", "yacal", "--validate", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert seen and "--proposal" not in seen[0]


def test_provenance_preserves_alfa_attribute_declarations(runner, tmp_path):
    """The ALFA answer to #12's ShortIdType question.

    An ALFA declaration binds a short name to an id, a category and a type. Conversion
    resolves the name away and copies category and type onto every referencing
    designator, so the declaration itself does not survive. Carrying the symbol table in
    the document-level Metadata preserves it without asking the TC to change ShortIdType.
    """
    out = tmp_path / "out.yaml"
    result = runner.invoke(main, [
        "--from", "alfa", "--to", "yacal",
        "--provenance", "-o", str(out),
        str(ALFA / "xpath-datatype.alfa"),
    ])
    assert result.exit_code == 0, result.output

    decl = metadata.provenance(load_yacal(str(out)))["source_symbols"]["attributes"]["docPath"]
    assert decl["id"] == "urn:example:attribute:doc-path"
    assert decl["category"].endswith("attribute-category:resource")
    assert decl["type"] == "xpath"


# ---------------------------------------------------------------------------
# XACML 4.0 output
# ---------------------------------------------------------------------------

def test_cli_writes_xacml_4(runner):
    """--to xacml writes XACML 4.0, the hub's XML serialization (never 2.0 or 3.0)."""
    result = runner.invoke(main, ["--to", "xacml", str(FIXTURES / "ex01-simple-permit.yaml")])
    assert result.exit_code == 0, result.output
    assert result.output.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert 'xmlns="urn:oasis:names:tc:xacml:4.0:core:schema"' in result.output


def test_cli_validate_routes_xacml_output_to_xacml_validate(runner, tmp_path, monkeypatch):
    calls = []

    def fake_run(argv, capture_output=False):
        calls.append(argv)

        class Done:
            returncode = 2
        return Done()

    monkeypatch.setattr("acal_converter.cli.subprocess.run", fake_run)
    out = tmp_path / "out.xml"
    result = runner.invoke(main, [
        "--to", "xacml", "-o", str(out), "--validate", str(FIXTURES / "ex01-simple-permit.yaml"),
    ])
    assert calls and calls[0][0] == "xacml-validate"
    assert result.exit_code == 2  # a schema-valid XACML 4.0 document is INCOMPLETE, never PASS


def test_cli_alfa_declaration_library_is_refused(runner):
    """A file with only declarations has no ACAL document; the error says to --include it."""
    result = runner.invoke(main, ["--from", "alfa", "--to", "jacal", str(ALFA / "system.alfa")])
    assert result.exit_code != 0
    assert "declaration library" in result.output and "--include" in result.output


def test_cli_lists_content_changes_apart_from_other_notes(tmp_path):
    """A value changed so the output conforms is shown as content, old -> new, on its own."""
    src = tmp_path / "p.xml"
    src.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="root" '
        'Version="1.0" RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:'
        'deny-overrides"><Target/><Rule RuleId="r" Effect="Permit"/></Policy>', encoding="utf-8")
    result = CliRunner().invoke(main, [str(src), "--to", "yacal", "-o", str(tmp_path / "o.yaml")])
    assert result.exit_code == 0, result.output
    err = result.stderr
    content, _, notes = err.partition("Conversion notes")
    assert "Content changed so the output conforms" in content
    assert "policy id  'root'  ->  'https://github.com/acal-community/tools/id/policy/root'" in content
    assert "combining" in notes
    # The content change is not repeated among the other notes. (A note may still name the
    # policy a redefined construct is used in, by its source id.)
    assert "not a valid absolute URI" not in notes and "id/policy/root" not in notes


_X500_POLICY = """<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
 PolicyId="urn:example:p" Version="1.0"
 RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">
 <Target><AnyOf><AllOf>
  <Match MatchId="urn:oasis:names:tc:xacml:1.0:function:x500Name-equal">
   <AttributeValue DataType="urn:oasis:names:tc:xacml:1.0:data-type:x500Name">cn=a</AttributeValue>
   <AttributeDesignator AttributeId="urn:example:dn" MustBePresent="false"
    Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject"
    DataType="urn:oasis:names:tc:xacml:1.0:data-type:x500Name"/>
  </Match>
 </AllOf></AnyOf></Target>
 <Rule RuleId="r" Effect="Permit"/>
</Policy>"""


def test_cli_semantic_change_is_refused_by_default(runner, tmp_path):
    src = tmp_path / "x500.xml"
    src.write_text(_X500_POLICY)
    result = runner.invoke(main, ["--from", "xacml", "--to", "yacal", str(src)])
    assert result.exit_code != 0
    assert "--accept-semantic-changes" in result.output


def test_cli_refusal_shows_the_notes_made_before_it(runner, tmp_path):
    src = tmp_path / "issuer.xml"
    src.write_text(_X500_POLICY.replace('MustBePresent="false"', 'MustBePresent="false" Issuer=""')
                   .replace("x500Name-equal", "string-equal")
                   .replace("urn:oasis:names:tc:xacml:1.0:data-type:x500Name",
                            "http://www.w3.org/2001/XMLSchema#string"))
    result = runner.invoke(main, ["--from", "xacml", "--to", "yacal", str(src)])
    assert result.exit_code != 0
    assert "empty Issuer" in result.stderr
    # What was noted before the refusal is shown beside it, as notes, not raw warnings.
    assert "Conversion notes before the refusal:" in result.stderr
    assert "deny-overrides" in result.stderr
    assert "UserWarning" not in result.stderr


def test_cli_accept_semantic_changes_converts_and_reports(runner, tmp_path):
    src = tmp_path / "x500.xml"
    src.write_text(_X500_POLICY)
    result = runner.invoke(main, ["--from", "xacml", "--to", "yacal",
                                  "--accept-semantic-changes", str(src)])
    assert result.exit_code == 0, result.output
    assert "x500Name-equal" in result.stderr


# ---------------------------------------------------------------------------
# The user guide's examples (docs/guide/examples) convert as the guide shows
# ---------------------------------------------------------------------------

_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide" / "examples"


@pytest.mark.parametrize("name", sorted(p.name for p in _GUIDE.glob("*.xml")))
@pytest.mark.parametrize("to", ["xacml", "jacal", "yacal"])
def test_user_guide_example_converts(runner, tmp_path, name, to):
    result = runner.invoke(main, [str(_GUIDE / name), "--to", to, "-o", str(tmp_path / "out")])
    assert result.exit_code == 0, result.output
    if "xacml2" in name:
        # The guide's content-change example: the issuer URL becomes an XML Name.
        assert ("issuer  'https://directory.hospital.example'  ->  "
                "'https::directory.hospital.example'") in result.stderr
        # An issuer is shared with requests and PEPs, so the report says to change it there too.
        assert ("Make the same change in the requests, PEPs and other documents that use them: "
                "issuer.") in result.stderr
    if "policy" in name:
        assert "deny-overrides was converted to its ACAL namesake" in result.stderr


# ---------------------------------------------------------------------------
# TRYME.md's examples (docs/tryme) convert as TRYME shows
# ---------------------------------------------------------------------------

_TRYME = Path(__file__).resolve().parents[2] / "docs" / "tryme"


@pytest.mark.parametrize("version", ["xacml3", "xacml2", "xacml1"])
def test_tryme_policy_converts_to_the_same_acal_from_every_xacml_version(runner, tmp_path, version):
    """TRYME step 6: the XACML 3.0, 2.0 and 1.0 versions of the policy give one ACAL policy, with
    the report TRYME shows for each."""
    ref = tmp_path / "ref.yaml"
    out = tmp_path / f"{version}.yaml"
    assert runner.invoke(main, [str(_TRYME / "chart-policy-xacml3.xml"), "--to", "yacal",
                                "-o", str(ref)]).exit_code == 0
    result = runner.invoke(main, [str(_TRYME / f"chart-policy-{version}.xml"), "--to", "yacal",
                                  "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert out.read_text() == ref.read_text()
    assert ("rule id  'urn:example:tryme:rule:rivera-chart'  ->  "
            "'urn.example.tryme.rule.rivera-chart'") in result.stderr
    # A rule id is local to the policy: the report says nothing outside it changes.
    assert "Rule and variable ids are used only inside the policy" in result.stderr
    assert "Make the same change" not in result.stderr
    assert "deny-overrides was converted to its ACAL namesake" in result.stderr
    assert ("legacy XACML 1.0/1.1 algorithm" in result.stderr) == (version != "xacml3")
    assert ("XACML 1.x policies carry no Version" in result.stderr) == (version == "xacml1")
    # TRYME step 2: the three AnyOf groups are all required.
    assert "function:and" in ref.read_text()


@pytest.mark.parametrize("to", ["xacml", "jacal", "yacal"])
def test_tryme_request_converts_exactly(runner, tmp_path, to):
    result = runner.invoke(main, [str(_TRYME / "chart-request-xacml3.xml"), "--to", to,
                                  "-o", str(tmp_path / "out")])
    assert result.exit_code == 0, result.output
    assert result.stderr == ""


def _tryme_blocks(language: str) -> list[str]:
    import re
    text = (_TRYME.parents[1] / "TRYME.md").read_text(encoding="utf-8")
    return re.findall(rf"```{language}\n(.*?)```", text, re.S)


def test_tryme_shows_the_request_exactly_as_converted(runner, tmp_path):
    out = tmp_path / "chart-request.yaml"
    assert runner.invoke(main, [str(_TRYME / "chart-request-xacml3.xml"), "--to", "yacal",
                                "-o", str(out)]).exit_code == 0
    assert out.read_text() in _tryme_blocks("yaml")


def test_tryme_shows_the_report_exactly_as_printed(runner, tmp_path):
    result = runner.invoke(main, [str(_TRYME / "chart-policy-xacml3.xml"), "--to", "yacal",
                                  "-o", str(tmp_path / "out.yaml")])
    assert result.stderr in _tryme_blocks("text")


def test_a_mixed_content_change_report_says_which_values_change_elsewhere(runner, tmp_path):
    """An issuer and a rule id rewritten together: the issuer must change in requests and PEPs,
    the rule id is local; the report says both, and does not list rule id as shared."""
    src = tmp_path / "p.xml"
    src.write_text(
        '<Policy xmlns="urn:oasis:names:tc:xacml:3.0:core:schema:wd-17" PolicyId="urn:example:p" '
        'Version="1.0" RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:'
        'deny-overrides"><Target/><Rule RuleId="urn:example:rule" Effect="Permit"><Condition>'
        '<Apply FunctionId="urn:oasis:names:tc:xacml:3.0:function:any-of">'
        '<Function FunctionId="urn:oasis:names:tc:xacml:1.0:function:string-equal"/>'
        '<AttributeValue DataType="http://www.w3.org/2001/XMLSchema#string">a</AttributeValue>'
        '<AttributeDesignator AttributeId="urn:example:a" Issuer="https://idp.example" '
        'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
        'DataType="http://www.w3.org/2001/XMLSchema#string" MustBePresent="false"/>'
        '</Apply></Condition></Rule></Policy>', encoding="utf-8")
    result = runner.invoke(main, [str(src), "--to", "yacal", "-o", str(tmp_path / "o.yaml")])
    assert result.exit_code == 0, result.output
    assert ("Make the same change in the requests, PEPs and other documents that use them: "
            "issuer.") in result.stderr
    assert "Rule and variable ids are used only inside the policy" in result.stderr


# ---------------------------------------------------------------------------
# The XACML 3.0 Entities Profile converts to every ACAL serialization, valid
# ---------------------------------------------------------------------------

_ENTITIES = Path(__file__).resolve().parents[2] / "acal-core" / "tests" / "fixtures" / "xacml3" / "entities-profile.xml"


@pytest.mark.parametrize("to, ext", [("xacml", "xml"), ("jacal", "json"), ("yacal", "yaml")])
def test_the_entities_profile_converts_to_valid_acal(runner, tmp_path, to, ext):
    """Quantified expressions, entity designators and selectors, PolicyIssuer: each written and
    accepted by that serialization's validator."""
    import shutil
    import subprocess
    if shutil.which("acal-validate") is None:
        pytest.skip("acal-validate is not installed")
    out = tmp_path / f"entities.{ext}"
    result = runner.invoke(main, [str(_ENTITIES), "--to", to, "-o", str(out)])
    assert result.exit_code == 0, result.output
    checked = subprocess.run(["acal-validate", str(out)], capture_output=True, text=True)
    assert checked.returncode == 0, checked.stdout + checked.stderr


def test_a_rewritten_block_name_is_reported_as_local_to_the_policy(tmp_path):
    x3 = "urn:oasis:names:tc:xacml:3.0:core:schema:wd-17"
    f1 = "urn:oasis:names:tc:xacml:1.0:function:"
    string = "http://www.w3.org/2001/XMLSchema#string"
    src = tmp_path / "p.xml"
    src.write_text(
        f'<Policy xmlns="{x3}" PolicyId="urn:example:p" Version="1.0" '
        'RuleCombiningAlgId="urn:oasis:names:tc:xacml:3.0:rule-combining-algorithm:deny-overrides">'
        '<Target/><Rule RuleId="r" Effect="Permit"><Condition>'
        f'<Apply FunctionId="{f1}string-regexp-match">'
        f'<AttributeValue DataType="{string}">^\\p{{IsGreek}}+$</AttributeValue>'
        f'<Apply FunctionId="{f1}string-one-and-only"><AttributeDesignator '
        'Category="urn:oasis:names:tc:xacml:1.0:subject-category:access-subject" '
        f'AttributeId="urn:example:name" DataType="{string}" MustBePresent="false"/></Apply>'
        "</Apply></Condition></Rule></Policy>", encoding="utf-8")
    result = CliRunner().invoke(main, [str(src), "--to", "jacal"])
    assert result.exit_code == 0, result.output
    assert "regular expression" in result.stderr
    assert "'^\\\\p{IsGreek}+$'  ->  '^\\\\p{IsGreekandCoptic}+$'" in result.stderr
    assert "a pattern a request supplies must use current block names" in result.stderr
    assert "Make the same change" not in result.stderr
    assert "IsGreekandCoptic" in result.stdout


# --- A refusal writes nothing, and an existing output file survives it ----------------------

_REPEATED_EFFECT = (
    '{"Policy": {"PolicyId": "urn:example:p", "Version": "1", "CombiningAlgId": '
    '"urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides", "CombinerInput": '
    '[{"Rule": {"Id": "r", "Effect": "Permit", "Effect": "Deny"}}]}}')
# Read without complaint, but the XACML 4.0 writer refuses it: the string "42" cannot denote an
# Integer, and XML has no other form to write it in.
_UNWRITABLE_IN_XML = (
    '{"Request": {"RequestEntity": [{"Category": '
    '"urn:oasis:names:tc:acal:1.0:subject-category:access-subject", "RequestAttribute": '
    '[{"AttributeId": "urn:example:a", "DataType": "urn:oasis:names:tc:acal:1.0:data-type:integer", '
    '"Value": ["42"]}]}]}}')


@pytest.mark.parametrize("to", ["jacal", "yacal", "xacml"])
def test_a_repeated_name_is_refused_naming_it_and_no_output_is_written(runner, tmp_path, to):
    src = tmp_path / "p.json"
    src.write_text(_REPEATED_EFFECT, encoding="utf-8")
    out = tmp_path / "out"
    result = runner.invoke(main, [str(src), "--to", to, "-o", str(out)])
    assert result.exit_code == 1
    assert "repeats the name 'Effect'" in result.stderr
    assert not out.exists()
    strict = runner.invoke(main, [str(src), "--to", to, "--strict"])
    assert strict.exit_code == 1 and strict.stdout == ""


@pytest.mark.parametrize("source, to", [(_REPEATED_EFFECT, "yacal"), (_UNWRITABLE_IN_XML, "xacml")],
                         ids=["refused-when-read", "refused-by-the-writer"])
def test_a_failed_conversion_leaves_an_existing_output_file_as_it_was(runner, tmp_path, source, to):
    src = tmp_path / "in.json"
    src.write_text(source, encoding="utf-8")
    out = tmp_path / "out"
    out.write_text("PREVIOUS CONTENT\n", encoding="utf-8")
    result = runner.invoke(main, [str(src), "--to", to, "-o", str(out)])
    assert result.exit_code == 1, result.output
    assert out.read_text(encoding="utf-8") == "PREVIOUS CONTENT\n"


def test_output_through_a_symbolic_link_goes_to_its_target(runner, tmp_path):
    yaml_file = FIXTURES / "ex01-simple-permit.yaml"
    target = tmp_path / "target.json"
    target.write_text("old\n", encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    result = runner.invoke(main, [str(yaml_file), "--to", "jacal", "-o", str(link)])
    assert result.exit_code == 0, result.output
    assert link.is_symlink()
    assert json.loads(target.read_text(encoding="utf-8"))
    # A refusal leaves the target as it was, through the link too.
    bad = tmp_path / "bad.json"
    bad.write_text(_REPEATED_EFFECT, encoding="utf-8")
    before = target.read_text(encoding="utf-8")
    assert runner.invoke(main, [str(bad), "--to", "jacal", "-o", str(link)]).exit_code == 1
    assert link.is_symlink() and target.read_text(encoding="utf-8") == before


def test_a_character_the_target_cannot_carry_is_refused_and_writes_nothing(runner, tmp_path):
    # A lone surrogate, written as a JSON escape, is a valid JACAL string. JSON and YAML can
    # escape it; XML cannot hold it at all. The refusal comes before the output is opened.
    src = tmp_path / "p.json"
    src.write_text(
        '{"Policy": {"PolicyId": "urn:example:p", "Version": "1", "Description": "a\\ud800b", '
        '"CombiningAlgId": "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides", '
        '"CombinerInput": [{"Rule": {"Id": "r", "Effect": "Permit"}}]}}', encoding="utf-8")
    out = tmp_path / "out.xml"
    out.write_text("PREVIOUS CONTENT\n", encoding="utf-8")
    result = runner.invoke(main, [str(src), "--to", "xacml", "-o", str(out)])
    assert result.exit_code == 1, result.output
    assert "U+D800" in result.stderr and "XML cannot carry" in result.stderr
    assert out.read_text(encoding="utf-8") == "PREVIOUS CONTENT\n"
    for to in ("jacal", "yacal"):
        assert runner.invoke(main, [str(src), "--to", to]).exit_code == 0


# --- Content in the target's form (ACAL Core 7.36) --------------------------------------------

_SUBJECT = "urn:oasis:names:tc:acal:1.0:subject-category:access-subject"


def test_an_omitted_media_type_keeps_its_meaning_across_representations(runner, tmp_path):
    # JACAL's default is application/json, YACAL's application/yaml: the output states it.
    src = tmp_path / "r.json"
    src.write_text('{"Request": {"RequestEntity": [{"Category": "%s", "Content": '
                   '{"Body": {"role": "auditor"}}}]}}' % _SUBJECT, encoding="utf-8")
    result = runner.invoke(main, [str(src), "--to", "yacal"])
    assert result.exit_code == 0, result.output
    content = ruamel.yaml.YAML(typ="safe").load(result.stdout)["Request"]["RequestEntity"][0]["Content"]
    assert content == {"MediaType": "application/json", "Body": '{"role": "auditor"}'}


def test_native_data_xacml_cannot_hold_is_refused_and_nothing_is_written(runner, tmp_path):
    src = tmp_path / "r.json"
    src.write_text('{"Request": {"RequestEntity": [{"Category": "%s", "Content": '
                   '{"MediaType": "application/vnd.example+json", "Body": {"a": 1}}}]}}' % _SUBJECT,
                   encoding="utf-8")
    out = tmp_path / "out.xml"
    result = runner.invoke(main, [str(src), "--to", "xacml", "-o", str(out)])
    assert result.exit_code == 1
    assert "application/vnd.example+json" in result.stderr
    assert not out.exists()


def test_nesting_deeper_than_the_converter_can_follow_is_refused_by_name(runner, tmp_path):
    src = tmp_path / "deep.json"
    src.write_text('{"Request": {"RequestEntity": [{"Category": "%s", "Content": {"Body": %s}}]}}'
                   % (_SUBJECT, "[" * 3000 + "]" * 3000), encoding="utf-8")
    result = runner.invoke(main, [str(src), "--to", "jacal"])
    assert result.exit_code == 1
    assert "nests deeper than this converter can follow" in result.stderr
