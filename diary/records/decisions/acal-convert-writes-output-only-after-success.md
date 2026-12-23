---
{
  "date": "2026-12-23",
  "id": "acal-convert-writes-output-only-after-success",
  "index": "acal-convert builds and encodes the whole output in memory and opens the -o target only once that succeeded, so a refused or failed conversion leaves an existing file as it was; no rename, so a symbolic link and /dev/stdout keep working",
  "kind": "decision",
  "level": "detail"
}
---
## acal-convert-writes-output-only-after-success (December 23, 2026)

`acal-convert` writes the converted document to a string first, encodes it as UTF-8, and opens the
`-o` target only when both have succeeded. A conversion refused while reading, while writing or
while encoding creates no file and leaves an existing one unchanged. A character the output cannot
carry, such as a lone surrogate (a valid JSON escape, which XML cannot hold), is refused with a
message naming it.

**Why:** the target used to be opened before the document was written, so a writer that refused
part-way left an existing file empty. Writing to a temporary file and renaming it into place was
considered and rejected: a rename replaces a symbolic link named by `-o` with a file, cannot write
to `/dev/stdout`, and drops the existing file's permissions; opening the target only after the
document is complete keeps all three.
