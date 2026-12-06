---
{
  "date": "2026-07",
  "id": "central-language-registry",
  "kind": "decision",
  "level": "principle"
}
---
## central-language-registry (July 2026)

Every policy language is declared exactly once, in `acal-core/src/acal_core/languages.py`.
Format detection, reader dispatch, writer dispatch, and both CLIs' `--from` / `--to` choices
are all derived from it. Adding a language is one registry entry.

**WHY**: A format was previously declared in five places (`_VALID_FORMATS`, `_EXT_TO_FORMAT`,
the `load()` dispatch, and a hand-written `click.Choice` in each of the two CLIs). Five
declarations of one fact is four opportunities for them to disagree, and with Cedar and IAM
queued that number was about to grow. Parity tests in each tool's suite now fail if a CLI's
choices diverge from the registry, so the drift cannot return silently.