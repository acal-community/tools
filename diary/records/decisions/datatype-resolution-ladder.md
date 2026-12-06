---
{
  "date": "2026-07",
  "id": "datatype-resolution-ladder",
  "kind": "decision",
  "level": "principle"
}
---
## datatype-resolution-ladder (July 2026) (→ ADR-0005)

Source datatypes and extension functions resolve through a three-step ladder, defined per
dialect in the `datatypes:` section of `capabilities/<dialect>.yaml`:

1. a **built-in direct mapping** exists → proceed (exact);
2. else a **datamap entry** exists → proceed; if `fidelity: approximate`, warn (b), error under
   `--strict`;
3. else → **hard error** (c), and the message names the missing entry.

**WHY**: Datatype mismatch is the recurring headache across every spoke, and the two obvious
policies are both wrong. Hard-erroring on every unmapped type makes the tool unusable — Cedar's
`decimal`, `ipaddr` and `datetime` are common, and refusing them refuses most real policies.
Best-effort mapping is worse: a near-miss on a comparison operator silently changes who gets
access. Cedar `decimal` is fixed-point to 4 places and ACAL `double` is IEEE-754 binary float,
so a comparison at a precision boundary decides differently — in an authorization policy, that
means someone gets in who should not.

The ladder makes the unmapped case *actionable* rather than terminal: the error names the one
YAML entry that would fix it. `acal_type: null` in a shipped map is a deliberate refusal to
guess, not an absence of thought — Cedar's `ipaddr` is null because mapping `isInRange` onto
string comparison would turn a subnet check into a text match that fails open.

This also fixes an existing blind spot: the XACML reader remaps datatypes by regex passthrough
(`XMLSchema#foo` → `acal:data-type:foo`) and will happily emit an ACAL datatype that does not
exist, unchecked. Retrofitting XACML and ALFA onto the ladder is follow-up work.