"""The issue types every validator reports, defined once."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass
class ValidationIssue:
    severity: Severity
    message: str
    path: str | None = None
    rule_id: str | None = None
    hint: str | None = None
    spec_ref: str | None = None
