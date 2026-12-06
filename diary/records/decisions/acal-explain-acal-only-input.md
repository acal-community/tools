---
{
  "date": "2026-06",
  "id": "acal-explain-acal-only-input",
  "kind": "decision",
  "level": "principle"
}
---
## acal-explain-acal-only-input (June 2026) — SUPERSEDED July 2026

**Superseded by (→ acal-explain-reads-every-source-language). Kept because the reasoning
was sound and only one premise turned out to be wrong.**

`acal-explain` accepts only XACML, YACAL, and JACAL as input — ALFA is explicitly rejected with a message directing the user to convert first.

**WHY**: `acal-explain` explains what an ACAL policy is expressing. ALFA is a source language that gets *converted into* ACAL; explaining an ALFA file directly would require running the ALFA reader and then explaining the resulting ACAL neutral dict anyway. The tool's purpose is ACAL-family insight, not ALFA parsing. Making the rejection explicit (with a `acal-convert … | acal-explain` hint) is clearer than silently accepting ALFA and potentially confusing users who expected ALFA-level semantics.

**What was wrong with it**: the argument "you'd just run the reader and explain the neutral
dict anyway" is *correct*, and is precisely the reason to accept ALFA rather than reject it —
the work is identical either way, so the only thing the rejection bought was making the user
do it by hand and leave a `.yaml` on disk they never wanted. The premise that the user wanted
an ACAL artifact was never checked.