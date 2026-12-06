---
{
  "date": "2026-07",
  "id": "alfa-bag-overloading-private-marker",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-bag-overloading-private-marker (July 2026)

Bag-typed attributes signal their multiplicity to `cmp_expr` via a private `"_bag": True` key on the outer `{"AttributeDesignator": {...}}` wrapper dict. `cmp_expr` consumes the marker and strips it before returning in all code paths.

**WHY**: `_resolve_attr_path` returns a plain dict; changing it to return a tuple `(dict, is_bag)` would require updating every caller in the transformer. The `_bag` key on the outer wrapper is invisible to downstream consumers (neutral dict writers, `acal-explain` analyzer) because they access the inner `"AttributeDesignator"` key, not the wrapper. The only other option — reverse-looking up from the symbol table inside `cmp_expr` by AttributeId — would require iterating all symbol table entries and comparing full URNs, which is fragile if the URN was synthesized from the namespace. The private marker is cheap, local, and always stripped at the boundary.