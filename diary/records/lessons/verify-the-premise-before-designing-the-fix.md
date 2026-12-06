---
{
  "date": "2026-07",
  "id": "verify-the-premise-before-designing-the-fix",
  "kind": "lesson",
  "level": "principle"
}
---
## verify-the-premise-before-designing-the-fix (July 2026)

**Rule:** When a defect is framed in terms of an assumed cause, spend one probe confirming the cause
before designing around it — especially when the framing implies a policy or contract decision.

**Why:** An "unresolvable attribute" defect presented as *six fixtures reference undeclared
attributes*, which pointed at a CLI-contract question about how leniently to fail. Checking whether
those attributes were actually undeclared showed 17 of 19 were declared all along, in an include
that was already loaded — the reader simply could not resolve the partially-qualified form real
policies are written in. The real defect was a resolver gap; the contract question was secondary and
much smaller. One probe changed the entire shape of the fix. The same session repeated the pattern
in miniature: a "known deferral" blocked on missing type-resolution logic turned out to be
unblocked, because a fix landed earlier that day had built exactly that logic.