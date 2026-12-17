"""The optional importers (readers outside the XACML family and ACAL) are separable from the core.

With their modules absent, everything the core does must still work: reading XACML 1.x–4.0,
YACAL and JACAL, writing all three ACAL serializations, detecting formats, and the command-line
tools. The test blocks the modules in a fresh process (a module set to None in sys.modules
cannot be imported), as in an installation without them.
"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

from acal_core.languages import LANGUAGES

FIXTURES = Path(__file__).parent / "fixtures"
OPTIONAL = [lang.reader for lang in LANGUAGES if lang.optional]

_SCRIPT = textwrap.dedent('''
    import sys, warnings
    for module in {optional!r}:
        sys.modules["acal_core.readers." + module] = None

    from acal_core.languages import READ_FORMATS, EXT_TO_FORMAT
    assert READ_FORMATS == ("xacml", "yacal", "jacal"), READ_FORMATS
    assert sorted(EXT_TO_FORMAT) == [".json", ".xml", ".yaml", ".yml"], EXT_TO_FORMAT

    import acal_core.readers as readers
    from acal_core.compare import normalize
    from acal_core.readers import detect_format, load, load_with_report
    from acal_core.writers import write_to_string
    for name in ("ALFAUnsupportedFeatureError", "CedarSyntaxError"):
        assert not hasattr(readers, name), name

    fixtures = {fixtures!r}
    sources = [
        ("xacml3/simple-policy.xml", "xacml"), ("xacml2/simple-policy.xml", "xacml"),
        ("xacml4/simple-policy.xml", "xacml"), ("ex01-simple-permit.yaml", "yacal"),
        ("ex02-condition.json", "jacal"),
    ]
    import tempfile, os, json
    out = tempfile.mkdtemp()
    for rel, fmt in sources:
        path = os.path.join(fixtures, rel)
        assert detect_format(path) == fmt, rel
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            doc, _ = load_with_report(path, fmt)
        for target, ext in (("xacml", ".xml"), ("jacal", ".json"), ("yacal", ".yaml")):
            target_path = os.path.join(out, os.path.basename(rel) + ext)
            with open(target_path, "w") as fh:
                fh.write(write_to_string(doc, target))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                back = load(target_path, target)
            assert normalize(back) == normalize(doc), (rel, target)

    from click.testing import CliRunner
    runner = CliRunner()
    try:
        from acal_converter.cli import main as convert
    except ModuleNotFoundError as exc:
        if exc.name != "acal_converter":
            raise
        convert = None
    if convert is not None:
        help_text = runner.invoke(convert, ["--help"]).output
        for option in ("--include", "--debug", "--fail-closed"):
            assert option not in help_text, option
        result = runner.invoke(convert, [os.path.join(fixtures, "xacml3/simple-policy.xml"),
                                         "--to", "yacal"])
        assert result.exit_code == 0, result.output
    try:
        from acal_explain.cli import main as explain
    except ModuleNotFoundError as exc:
        if exc.name != "acal_explain":
            raise
        explain = None
    if explain is not None:
        assert runner.invoke(explain, ["--help"]).exit_code == 0
    try:
        from acal_validator.cli import main as validate
    except ModuleNotFoundError as exc:
        if exc.name != "acal_validator":
            raise
        validate = None
    if validate is not None:
        assert runner.invoke(validate, ["--help"]).exit_code == 0

    # The optional importers' own dependencies were never needed.
    assert "lark" not in sys.modules, "an optional importer's dependency was imported"
    print("ok")
''')


def test_core_works_with_the_optional_importers_absent():
    script = _SCRIPT.format(optional=OPTIONAL, fixtures=str(FIXTURES))
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr[-3000:]
    assert result.stdout.strip().endswith("ok")


_NO_PARSERS = textwrap.dedent('''
    import sys, os
    for package in ("lark", "cedarpy"):
        sys.modules[package] = None

    from acal_core.languages import READ_FORMATS
    assert "alfa" in READ_FORMATS and "cedar" in READ_FORMATS, READ_FORMATS

    from acal_core.readers import detect_format, load, ALFAUnsupportedFeatureError
    fixtures = {fixtures!r}
    alfa_file = os.path.join(fixtures, "alfa", "api.alfa")
    assert detect_format(alfa_file) == "alfa"
    assert load(os.path.join(fixtures, "ex01-simple-permit.yaml"), "yacal")
    try:
        load(alfa_file, "alfa")
    except ALFAUnsupportedFeatureError as exc:
        assert "acal-core[alfa]" in str(exc), exc
    else:
        raise AssertionError("an ALFA file loaded without lark")

    from acal_core.readers import CedarUnsupportedFeatureError
    cedar_file = os.path.join(fixtures, "cedar", {cedar!r})
    assert detect_format(cedar_file) == "cedar"
    try:
        load(cedar_file, "cedar")
    except CedarUnsupportedFeatureError as exc:
        assert "acal-core[cedar]" in str(exc), exc
    else:
        raise AssertionError("a Cedar file loaded without cedarpy")

    from click.testing import CliRunner
    runner = CliRunner()
    try:
        from acal_converter.cli import main as convert
    except ModuleNotFoundError as exc:
        if exc.name != "acal_converter":
            raise
        convert = None
    if convert is not None:
        result = runner.invoke(convert, [alfa_file, "--to", "yacal"])
        assert result.exit_code == 1, (result.exit_code, result.output)
        assert "acal-core[alfa]" in result.output, result.output
        result = runner.invoke(convert, [os.path.join(fixtures, "xacml3/simple-policy.xml"),
                                         "--to", "yacal"])
        assert result.exit_code == 0, result.output
    print("ok")
''')


def test_an_optional_importer_without_its_parser_refuses_with_an_install_hint():
    """Without its extra installed, an importer still recognises its files and says what to install."""
    cedar = sorted(p.name for p in (FIXTURES / "cedar").glob("*.cedar"))[0]
    script = _NO_PARSERS.format(fixtures=str(FIXTURES), cedar=cedar)
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr[-3000:]
    assert result.stdout.strip().endswith("ok")


def test_the_optional_importers_are_the_registered_ones():
    """What 'optional' covers: every reader outside the XACML family and ACAL, and nothing in it."""
    assert sorted(OPTIONAL) == ["alfa", "cedar"]
    for lang in LANGUAGES:
        assert lang.optional == (lang.name not in ("xacml", "yacal", "jacal")), lang.name
