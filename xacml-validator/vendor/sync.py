"""Re-create the vendored xmlschema and elementpath from upstream checkouts.

    python vendor/sync.py --xmlschema PATH --elementpath PATH

Each PATH is a git checkout of the upstream repository at the release recorded in
``src/xacml_validator/_vendor/NOTICE.md``. The script:

1. copies each upstream package (``xmlschema/``, ``elementpath/``) whole, without caches;
2. applies every patch in ``vendor/patches/`` to the copy, while it is still upstream code;
3. rewrites the packages' imports of each other, and of themselves, to the private
   ``xacml_validator._vendor`` namespace, so the vendored copies never mix with an installed
   xmlschema or elementpath;
4. copies each project's LICENSE beside its package.

Nothing else is changed. Re-running it against the same releases reproduces the vendored tree
exactly, so a diff against the tree in git shows only what an upstream release changed.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE.parent / "src" / "xacml_validator" / "_vendor"
PATCHES = HERE / "patches"
PREFIX = "xacml_validator._vendor"
PACKAGES = ("elementpath", "xmlschema")

_NAMES = "|".join(PACKAGES)
# `import pkg` binds the name pkg: keep that binding.
_BARE_IMPORT = re.compile(rf"^(\s*)import ({_NAMES})\s*$", re.MULTILINE)
# `import pkg.mod as x`
_DOTTED_IMPORT = re.compile(rf"^(\s*)import ({_NAMES})(\.[\w.]+\s+as\s+\w+)", re.MULTILINE)
# `from pkg import x` and `from pkg.mod import x`
_FROM_IMPORT = re.compile(rf"^(\s*)from ({_NAMES})([\s.])", re.MULTILINE)
# importlib.import_module('pkg.mod') and similar dotted module names in strings
_MODULE_STRING = re.compile(rf"""(['"])({_NAMES})(\.[\w.]+)\1""")


def rewrite(source: str) -> str:
    source = _BARE_IMPORT.sub(rf"\1from {PREFIX} import \2", source)
    source = _DOTTED_IMPORT.sub(rf"\1import {PREFIX}.\2\3", source)
    source = _FROM_IMPORT.sub(rf"\1from {PREFIX}.\2\3", source)
    source = _MODULE_STRING.sub(rf"\1{PREFIX}.\2\3\1", source)
    return source


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in PACKAGES:
        parser.add_argument(f"--{name}", type=Path, required=True, metavar="CHECKOUT")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp)
        for name in PACKAGES:
            checkout: Path = getattr(args, name)
            shutil.copytree(
                checkout / name, staging / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            shutil.copy2(checkout / "LICENSE", staging / name / "LICENSE")

        for patch in sorted(PATCHES.glob("*.patch")):
            subprocess.run(
                ["patch", "-p1", "--forward", "--no-backup-if-mismatch", "-d", str(staging),
                 "-i", str(patch)],
                check=True,
            )

        for path in staging.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            new = rewrite(text)
            if new != text:
                path.write_text(new, encoding="utf-8")

        for name in PACKAGES:
            target = VENDOR / name
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(staging / name, target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
