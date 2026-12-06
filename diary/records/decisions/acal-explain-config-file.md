---
{
  "date": "2026-06",
  "id": "acal-explain-config-file",
  "kind": "decision",
  "level": "principle"
}
---
## acal-explain-config-file (June 2026)

LLM provider, model string, API credentials, and output format defaults are configured via `~/.config/acal-explain/config.toml` with env var overrides (`ACAL_EXPLAIN_MODEL`, `ACAL_EXPLAIN_API_KEY`, `ACAL_EXPLAIN_API_BASE`). No model versions are hardcoded anywhere in the tool.

**WHY**: This is an open-source tool; users run it with their own credentials against their own preferred provider. Hardcoding model strings would make the tool go stale as new versions drop. The `~/.config/acal-explain/` path follows the XDG convention already established by `~/.cache/acal-validator/`. litellm's `provider/model` convention (e.g. `anthropic/claude-sonnet-4-6`, `ollama/llama3`) is used directly so users can switch providers without changing anything except the config file.