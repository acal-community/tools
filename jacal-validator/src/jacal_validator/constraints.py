"""The ACAL model rules, from acal-rules, named for JACAL.

The constraint-catalog engine and the supplementary checks are written once, in acal-rules,
and shared by every validator. This module binds them to JACAL's rule-id prefix ("jacal:") and
serialization name; everything else is acal-rules' own.
"""
from __future__ import annotations

from typing import Any

from acal_rules import constraints as _engine
from acal_rules.constraints import (  # noqa: F401  (re-exported for callers and tests)
    _SUPPLEMENTARY_CHECKS,
    eval_path,
    eval_relative,
    load_catalog,
)

__all__ = ["_SUPPLEMENTARY_CHECKS", "eval_path", "eval_relative", "evaluate", "load_catalog"]


def evaluate(*args: Any, **kwargs: Any):
    """acal_rules.constraints.evaluate, with JACAL's rule-id prefix and name."""
    kwargs.setdefault("prefix", "jacal")
    kwargs.setdefault("serialization", "JACAL")
    return _engine.evaluate(*args, **kwargs)
