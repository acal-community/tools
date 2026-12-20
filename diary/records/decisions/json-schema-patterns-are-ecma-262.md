---
{
  "date": "2026-12-20",
  "id": "json-schema-patterns-are-ecma-262",
  "index": "The JSON and YAML validators evaluate JSON Schema pattern with ECMA-262 semantics; the published schemas are unchanged",
  "kind": "decision",
  "level": "detail"
}
---
## json-schema-patterns-are-ecma-262 (December 20, 2026)

`jacal-validator` and `yacal-validator` evaluate every JSON Schema `pattern` with ECMA-262
semantics (`acal_rules.ecma_regex`): `.` matches no line terminator, and `\d`, `\w` and `\s` take
their ECMA-262 sets. Each pattern is rewritten to explicit classes before Python compiles it. The
schemas themselves are not changed (→ validators-use-the-published-schemas-as-published): only the
dialect they are evaluated in is now theirs.

The keyword is swapped on jsonschema's Draft 2020-12 class for the duration of a validation, under
a lock, because following a `$ref` into a resource that declares `$schema` uses the class
registered for that dialect, not the class the validation began with.

**Why:** JSON Schema patterns are ECMA-262 regular expressions, and ACAL writes every
RestrictedString pattern in that dialect; "A concrete representation that uses another dialect
SHALL accept exactly the language of the pattern" (ACAL Core 7.1.2.2). Python's `re` let a Path
containing U+2028 pass the AttributeSelectorPathType pattern, which ECMA-262 rejects.
