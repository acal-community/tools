---
{
  "date": "2026-06",
  "id": "content-sniff-first-detection",
  "kind": "decision",
  "level": "principle"
}
---
## content-sniff-first-detection (June 2026)

Format detection sniffs the file content first and uses the file extension only as a fallback when the content produces no clear signal.

**Why:** The stated product goal is language-first detection — a `.json` file that actually contains XML should be validated as XACML, not JACAL. Extension-first would silently send it to the wrong validator and report a syntax error. One special case: a `.yaml`/`.yml` file whose content starts with `{` is treated as YACAL (not JACAL) because YAML is a strict superset of JSON and YACAL documents may use JSON-compatible syntax.