# 1. Set up

## What you need

- **Python 3.11 or later.** Check with `python3 --version`.
- **git**, to get the tools.
- **Network access the first time you validate.** The validators download the published ACAL
  schemas once and keep them in `~/.cache/` (see [Where the schemas come from](#where-the-schemas-come-from)).

## Install

```bash
git clone https://github.com/acal-community/tools.git acal-tools
cd acal-tools

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

python -m pip install --upgrade pip
pip install -e ./acal-rules
pip install -e ./acal-core
pip install -e ./acal-converter
pip install -e ./yacal-validator
pip install -e ./jacal-validator
pip install -e ./xacml-validator
pip install -e ./acal-validator
```

Install them in this order: each package uses the ones before it. A virtual environment is not
required, but it keeps the tools apart from anything else you have installed. pip may print a
`BuildBackendWarning` about `project.license` for each package; it is harmless.

This gives you these commands:

| Command | What it does |
|---|---|
| `acal-validate` | validates an XACML 4.0, JACAL or YACAL document, telling them apart by content |
| `xacml-validate`, `jacal-validate`, `yacal-validate` | the same checks, for one serialization each |
| `acal-convert` | converts XACML 1.0–4.0, JACAL and YACAL (and, in progress, ALFA and Cedar) into XACML 4.0, JACAL or YACAL |

`acal-explain`, which describes a policy in plain English using a language model of your
choice, is a separate install (`pip install -e ./acal-explain`) and needs a model configured; see
its [README](../../acal-explain/README.md). Nothing in this guide needs it.

## Check that it works

From the repository root:

```bash
acal-convert docs/guide/examples/records-policy.xml --to yacal -o /tmp/records.yaml
acal-validate /tmp/records.yaml
```

The conversion prints one note (about the combining algorithm; [page 3](3-convert-xacml.md)
explains it), and validation prints:

```text
PASS  YACAL v1.0 (YAML) — /tmp/records.yaml
        Schemas: https://github.com/oasis-tcs/xacml-spec @ v1.0-csd02 (commit 4313f0fa80af)
        Constraints: 45/45 evaluated
```

## Where the schemas come from

By default every validator checks against the ACAL 1.0 committee specification draft (the
`v1.0-csd02` tag of the [specification repository](https://github.com/oasis-tcs/xacml-spec)),
downloaded on first use and cached under `~/.cache/<validator>/schemas`. Each result names the
schemas it used, so a result can always be traced to a specification version.

To make `acal-validate` use a local checkout of the specification, or a different branch,
create `acal-validator.toml` in the current directory, or `~/.config/acal-validator/config.toml`
(the per-serialization validators have their own configuration files; see their READMEs):

```toml
[schemas]
source = "/path/to/xacml-spec"   # or a repository URL
branch = "v1.0-csd02"            # the default; any other branch draws a warning
```

## Updating

```bash
git pull
```

The packages are installed in editable mode (`-e`), so pulling is enough. Repeat the
`pip install -e` lines only if a package's dependencies changed.
