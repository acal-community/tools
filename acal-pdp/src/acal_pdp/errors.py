"""How an evaluation that cannot produce a value is carried.

``Indeterminate`` is the specification's result of an invalid expression or an operational
error (Section 8.5): it carries the status code the specification gives for that case, an
optional message (Section 7.42 allows one) and, for a missing attribute, the detail of
Section 7.45.

A ``gap`` is something this implementation does not do although the specification makes it
mandatory (Section 11.2). It is evaluated as the specification treats an unsupported function
(Section 8.17.1), so the decision is the one an implementation without that function would
return, and it is reported separately, so a gap is never mistaken for a result the
specification defines.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .ids import STATUS_MISSING_ATTRIBUTE, STATUS_PROCESSING_ERROR, STATUS_SYNTAX_ERROR


@dataclass(frozen=True)
class MissingAttribute:
    """One entry of a MissingAttributeDetail (Section 7.45). ``category`` is None for an entity
    attribute designator whose expression gave an entity value, which names no category."""

    attribute_id: str
    data_type: str
    category: str | None = None
    issuer: str | None = None

    def as_json(self) -> dict:
        out: dict = {}
        if self.category is not None:
            out["Category"] = self.category
        out["AttributeId"] = self.attribute_id
        out["DataType"] = self.data_type
        if self.issuer is not None:
            out["Issuer"] = self.issuer
        return out


@dataclass
class Status:
    code: str
    message: str | None = None
    missing: list[MissingAttribute] = field(default_factory=list)


class Indeterminate(Exception):
    """An expression, rule or policy whose evaluation is Indeterminate."""

    def __init__(self, code: str, message: str | None = None,
                 missing: list[MissingAttribute] | None = None, gap: str | None = None) -> None:
        super().__init__(message or code)
        self.status = Status(code, message, list(missing or []))
        # Set when the cause is a gap in this implementation, not the document.
        self.gap = gap


def processing_error(message: str) -> Indeterminate:
    return Indeterminate(STATUS_PROCESSING_ERROR, message)


def syntax_error(message: str) -> Indeterminate:
    return Indeterminate(STATUS_SYNTAX_ERROR, message)


def missing_attribute(detail: MissingAttribute, message: str) -> Indeterminate:
    return Indeterminate(STATUS_MISSING_ATTRIBUTE, message, [detail])


def gap(what: str) -> Indeterminate:
    """A mandatory feature not implemented yet: evaluated as an unsupported function is
    (Section 8.17.1, processing-error), and reported as a gap."""
    return Indeterminate(
        STATUS_PROCESSING_ERROR,
        f"{what} is not implemented by this evaluator yet (an implementation gap, not a "
        "result the specification defines).",
        gap=what,
    )
