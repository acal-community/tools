"""The data type each argument of an Apply takes, for the XACML 4.0 reader and writer.

In XML every value is text, so an untyped <Value> takes the type its context expects (ACAL
§7.15); for a function argument, the parameter's type. The reader uses this to read such a
value as that type, and the writer to know when a value's own type differs from it and the
DataType must be written. Both use the validators' function-signature table.
"""
from __future__ import annotations

from acal_rules.functions import FUNCTION, SIGNATURES, Signature

ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"
CORE_SET = "urn:oasis:names:tc:acal:1.0:core:identifiers"
DT_PREFIX = "urn:oasis:names:tc:acal:1.0:data-type:"
# Objects whose ShortIdSetReference scopes the short identifiers inside them.
SCOPES = ("Policy", "SharedVariableDefinition", "Request", "Response")


def signature_for(function_id: str | None, scope_refs: list[str] | None) -> Signature | None:
    """The signature of a function named by full URI, or by a core short identifier where the
    nearest scope references the core set (whose names are the functions' own)."""
    if not function_id:
        return None
    if function_id in SIGNATURES:
        return SIGNATURES[function_id]
    if (function_id.startswith("{") and function_id.endswith("}")
            and scope_refs and CORE_SET in scope_refs):
        return SIGNATURES.get(ACAL_FN + function_id[1:-1])
    return None


def argument_types(function_id: str | None, applied_function_id: str | None, count: int,
                   scope_refs: list[str] | None) -> list[str | None]:
    """The full DataType URI each of *count* arguments takes (None where open or unknown).

    For a higher-order function the values take the types of the function it applies
    (*applied_function_id*, the Id of its first argument's Function).
    """
    sig = signature_for(function_id, scope_refs)
    if sig is None:
        return [None] * count
    higher_order = sig.kind_at(0) == FUNCTION
    applied = signature_for(applied_function_id, scope_refs) if higher_order else None
    types: list[str | None] = []
    for i in range(count):
        if higher_order:
            t = applied.type_at(i - 1) if applied is not None and i > 0 else None
        else:
            t = sig.type_at(i)
        types.append(None if t is None else (t if ":" in t else DT_PREFIX + t))
    return types
