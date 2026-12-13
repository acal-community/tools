"""Short-identifier resolution, from acal-rules (shared by every validator)."""
from acal_rules.shortids import (  # noqa: F401  (re-exported for callers and tests)
    IDENTIFIER_PROPERTIES,
    IDENTIFIER_PROPERTIES_BY_PARENT,
    SCOPE_KEYS,
    ShortIdSets,
    Unresolvable,
    identifier_values,
)

__all__ = [
    "IDENTIFIER_PROPERTIES", "IDENTIFIER_PROPERTIES_BY_PARENT", "SCOPE_KEYS", "ShortIdSets",
    "Unresolvable", "identifier_values",
]
