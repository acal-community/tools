from __future__ import annotations

from dataclasses import dataclass, field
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


@dataclass
class ValidationResult:
    format: str  # "xacml"
    profiles: list[str] = field(default_factory=list)
    # Where the schemas came from: a URL and reference, or a local path.
    schema_source: str | None = None
    valid: bool = True
    issues: list[ValidationIssue] = field(default_factory=list)
    constraints_total: int = 0
    constraints_evaluated: int = 0
    constraints_skipped: int = 0

    def add_issue(self, issue: ValidationIssue) -> None:
        self.issues.append(issue)
        if issue.severity == Severity.ERROR:
            self.valid = False

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == Severity.WARNING)

    @property
    def constraints_ran(self) -> bool:
        return self.constraints_total > 0

    @property
    def incomplete(self) -> bool:
        """True when constraints_skipped > 0 — validation could not fully evaluate all rules."""
        return self.constraints_skipped > 0
