---
{
  "date": "2026-12-20",
  "id": "yacal-is-read-from-parser-events",
  "index": "yacal-validator builds the document from ruamel.yaml's event stream under the exact YAML 1.2.2 Core Schema, checking tags, anchors, nulls, merge keys and keys as nodes",
  "kind": "decision",
  "level": "detail"
}
---
## yacal-is-read-from-parser-events (December 20, 2026)

`yacal-validator` reads a YACAL document from ruamel.yaml's parse events
(`yacal_validator.yaml_loader`), not through a YAML constructor:

- A plain scalar resolves only by the YAML 1.2.2 Core Schema's regular expressions (YACAL 5.1.2):
  no timestamps, `0o`/`0x` integers, a quoted or block scalar always a string. A folded (`>`)
  scalar has ruamel's BEL fold markers removed.
- Two mapping keys are the same key when they are the same Core Schema value, so `1` and `true`
  are distinct and `0x10` and `16` are duplicates.
- Tags, anchors, aliases, nulls and the `<<` key are checked where each node's position is known:
  below the root of a native `Body` a null and a non-string key are content and `<<` is a string
  key (YACAL 5.4.11); tags, anchors and aliases are refused everywhere.
- Two written facts survive into the values, as subclasses that behave as `str` and `int`: a
  plain-scalar string (URIs and versions must be quoted, YACAL 5.1.3, 5.3.3) and an octal or
  hexadecimal integer (refused under the standard Double, YACAL 5.4.4.3).
- An integer CPython cannot convert, or nesting past the recursion limit, leaves the run
  INCOMPLETE as a documented acceptance limit, never a syntax error.

**Why:** The round-trip constructor applied YAML 1.1 resolutions (an unquoted date became a date),
compared keys with Python equality, and discarded the presentation the YACAL rules are about, so
it rejected valid YACAL in five ways and could not check quoting at all.
