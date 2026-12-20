"""Evaluate JSON Schema `pattern` with ECMA-262 semantics.

JSON Schema patterns are ECMA-262 regular expressions, and ACAL writes every RestrictedString
pattern in that dialect, with the Unicode flag (ACAL Core 7.1.2.2; "A concrete representation
that uses another dialect SHALL accept exactly the language of the pattern"). The jsonschema
library hands patterns to Python's `re`, whose meaning differs for a few escapes:

- `.` matches U+2028 and U+2029 in Python; in ECMA-262 it matches no line terminator.
- `\\d`, `\\w` are ASCII in ECMA-262 (the `u` flag without `i` keeps them so); Python's are Unicode.
- `\\s` is ECMA-262's WhiteSpace and LineTerminator set, which differs from Python's.

This module rewrites those constructs to explicit classes before compiling, so the published
schemas are applied as written, in their own dialect. The schemas themselves are not changed.
"""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager
from functools import lru_cache

from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import ValidationError

_LINE_TERMINATORS = "\\n\\r\\u2028\\u2029"
_ECMA_SPACE = ("\\t\\n\\x0b\\x0c\\r \\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f"
               "\\u205f\\u3000\\ufeff")
_IN_CLASS = {"d": "0-9", "w": "A-Za-z0-9_", "s": _ECMA_SPACE}
_OUT_CLASS = {
    "d": "[0-9]", "D": "[^0-9]", "w": "[A-Za-z0-9_]", "W": "[^A-Za-z0-9_]",
    "s": f"[{_ECMA_SPACE}]", "S": f"[^{_ECMA_SPACE}]",
}


def translate(pattern: str) -> str:
    """The Python regular expression with the meaning of ECMA-262 *pattern* (u flag)."""
    out: list[str] = []
    i, in_class = 0, False
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            n = pattern[i + 1]
            if in_class and n in _IN_CLASS:
                out.append(_IN_CLASS[n])
            elif not in_class and n in _OUT_CLASS:
                out.append(_OUT_CLASS[n])
            elif in_class and n in "DWS":
                # A negated escape inside a class has no simple rewrite; keep Python's.
                out.append(c + n)
            else:
                out.append(c + n)
            i += 2
            continue
        if c == "[" and not in_class:
            in_class = True
        elif c == "]" and in_class:
            in_class = False
        elif c == "." and not in_class:
            out.append(f"[^{_LINE_TERMINATORS}]")
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


@lru_cache(maxsize=None)
def _compiled(pattern: str) -> re.Pattern:
    return re.compile(translate(pattern))


def _pattern(validator, pattern, instance, schema):
    if validator.is_type(instance, "string") and not _compiled(pattern).search(instance):
        yield ValidationError(f"{instance!r} does not match {pattern!r}")


ECMAValidator = validators.extend(Draft202012Validator, {"pattern": _pattern})


@contextmanager
def ecma_patterns():
    """Evaluate `pattern` with ECMA-262 semantics for the duration of a validation.

    Following a $ref into a resource that declares "$schema", jsonschema validates it with the
    class registered for that dialect, the stock Draft202012Validator, not the class the
    validation began with. So the keyword is swapped on that class while the block runs and
    restored afterwards. A lock serializes the blocks, so a validation in another thread of the
    same process never sees the keyword in a half-swapped state; code that validates without
    this block while one runs in another thread does see the ECMA semantics.
    """
    with _SWAP:
        original = Draft202012Validator.VALIDATORS["pattern"]
        Draft202012Validator.VALIDATORS["pattern"] = _pattern
        try:
            yield
        finally:
            Draft202012Validator.VALIDATORS["pattern"] = original


_SWAP = threading.RLock()
