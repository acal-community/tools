---
{
  "date": "2026-12-14",
  "id": "alfa-declaration-libraries-are-refused-as-policies",
  "index": "An ALFA file that declares no policy raises ALFANoPolicyError naming --include, instead of converting to {}",
  "kind": "decision",
  "level": "detail"
}
---
## alfa-declaration-libraries-are-refused-as-policies (December 14, 2026)

An ALFA file that declares no policy or policyset is a declaration library: attributes,
obligations, advice, categories and functions. When such a file is converted as the main file,
the reader raises `ALFANoPolicyError`, a `ValueError`. The message says the file is a declaration
library and is meant to be passed with `--include`. This applies whether or not `--strict` is
set. A declaration library passed with `--include` is read as before, for its declarations, and
now also for the policies it declares (→ alfa-policy-ids-are-qualified-with-a-base).

**Why:** the reader converted such files to `{}`. That is neither a Policy nor a Bundle, so every
validator rejected it with a bare schema error that didn't say what was wrong. Five of the ALFA
fixtures are libraries of this kind. A file with nothing to convert is a usage mistake, not a
loss, so it is refused with a message that names the fix.
