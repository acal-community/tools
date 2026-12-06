---
{
  "date": "2026-06",
  "id": "per-language-tools-no-xml",
  "kind": "decision",
  "level": "principle"
}
---
## per-language-tools-no-xml (June 2026)

The tools repo ships one focused tool per policy language: `yacal-validator` (YAML) and `jacal-validator` (JSON). There is no combined multi-format validator and no XML validation.

**Why:** Saxon EE (commercial license) is required for XSD 1.1 schema processing of XACML v4.0 documents. The `saxonche` pip package provides Saxon HE, which cannot perform schema validation at all. Since the tools repo is open source, a commercial license dependency is a non-starter. XML/XACML validation is deferred to a separate effort (potentially Java-based). Each per-language tool is self-contained with its own `pyproject.toml`, `src/` layout, `tests/`, config file (`{tool}.toml`), and cache dir (`~/.cache/{tool}/`). No shared library between tools.