---
{
  "date": "2026-06",
  "id": "schema-source-configurable",
  "kind": "decision",
  "level": "principle"
}
---
## schema-source-configurable (June 2026)

Schema files are not vendored into the tool. Instead, a configurable source (local path or GitHub URL) is resolved at runtime, with schemas cached in `~/.cache/acal-validator/` and refreshed on demand with `--refresh-schemas`.

**Why:** The ACAL/JACAL/YACAL specifications are still in active development. Vendoring would require a tool release for every spec update. The cache means network access is only required on first use or explicit refresh, which is acceptable for a developer tool. This also allows contributors to point the tool at a local spec checkout for offline work.