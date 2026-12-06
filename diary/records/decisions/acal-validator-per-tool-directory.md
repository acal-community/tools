---
{
  "date": "2026-06",
  "id": "acal-validator-per-tool-directory",
  "kind": "decision",
  "level": "principle"
}
---
## acal-validator-per-tool-directory (June 2026)

Each tool in this repo lives in its own self-contained subdirectory with its own `pyproject.toml` and `src/` layout, rather than sharing a monorepo package manifest.

**Why:** The tools repo is intended to host tools written in different languages. Forcing a single manifest would require choosing one build system and one language. Per-tool directories allow each tool to be installed, tested, and released independently.