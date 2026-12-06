---
{
  "date": "2026-07",
  "id": "acal-explain-reads-every-source-language",
  "kind": "decision",
  "level": "principle"
}
---
## acal-explain-reads-every-source-language (July 2026)

`acal-explain` accepts every format `acal-core` can read, converts non-native input in
memory, and never writes a policy document. Supersedes (→ acal-explain-acal-only-input).

**WHY**: The user asked for explain to "not export a file, simply explain." The old design
forced anyone with an ALFA policy to run `acal-convert` first and materialize a `.yaml` they
did not want, purely to satisfy a restriction at the CLI layer — `acal_core.readers.load()`
had supported ALFA the whole time. Explaining a policy and producing an ACAL artifact are
different jobs; `acal-convert` is the tool for the second one. Making explain refuse a file
it was perfectly capable of reading served no user.

The two jobs stay separate in the code: explain writes only its explanation, and the
conversion exists solely in memory for the duration of the call.