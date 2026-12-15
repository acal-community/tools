"""Structured reporting of what a conversion lost on the way in.

Readers signal fidelity loss by emitting ``UserWarning``. ``load_with_report``
captures those into a ``ConversionReport`` so callers can present them as data
instead of scraping stderr.

The report stays outside the ACAL document by default. The ACAL schemas set
``additionalProperties`` / ``unevaluatedProperties`` to false in several places,
so stamping provenance into the document makes acal-convert emit output that
fails our own validators.

``acal_core.metadata`` implements the way out of that — a `Metadata` property a
PDP must ignore — but the spec change it depends on is proposed, not adopted
(acal-community/tools#12). Until it lands, stamping is opt-in
(``acal-convert --provenance``) and this report remains the default channel.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# A construct was translated, but the translation is not faithful.
LOSSY = "lossy"
# A construct has no ACAL equivalent and was dropped or rejected.
UNSUPPORTED = "unsupported"
# A construct was mapped onto a near-equivalent that behaves differently at the edges.
APPROXIMATED = "approximated"
# A *value* was changed so the output conforms: an identifier, issuer or category that
# requests, PEPs or other documents share with the policy. Not syntax: whoever sends
# requests, or names the policy, must use the new value.
CONTENT = "content"


class ContentChangeWarning(UserWarning):
    """A reader changed a value (not only its form) so the output conforms.

    Carries what changed, so the report can list it as data: *kind* (such as "rule id"),
    the source value and the new one.
    """

    def __init__(self, message: str, kind: str | None = None, old: str | None = None,
                 new: str | None = None) -> None:
        super().__init__(message)
        self.kind, self.old, self.new = kind, old, new


@dataclass(frozen=True)
class ConversionNote:
    kind: str
    message: str
    construct: str | None = None


@dataclass
class ConversionReport:
    """What the reader had to compromise on to produce the neutral document."""

    source_format: str
    # The dialect actually detected, e.g. "xacml-3.0" vs "xacml-4.0". The format alone is
    # not enough: an .xml file may be a foreign XACML 3.0 policy or the native ACAL XML
    # serialization, and only the dialect says which capability matrix applies.
    source_dialect: str | None = None
    strict: bool = False
    notes: list[ConversionNote] = field(default_factory=list)
    # Declarations the source language bound and the conversion spent — currently only
    # ALFA's symbol table. Not a note: nothing was lost in a way that compromises the
    # policy, so reporting it as fidelity loss would cry wolf. It is source material a
    # writer back to that language would need, and it is empty for every other reader.
    source_symbols: dict = field(default_factory=dict)
    # Attribute ids the conversion gave a base, {source id: ACAL id}. Not a note: whoever
    # builds requests for the converted policy must send these ids, which is a contract to
    # publish, not necessarily a loss (for Cedar the reader made the id up). Where it is a loss
    # (ALFA, whose author chose the id) the reader also adds a note.
    attribute_ids: dict = field(default_factory=dict)
    # Policy ids the conversion made URIs of, {source name: ACAL PolicyId}, for spokes whose
    # policies have names, not ids (ALFA). Never a loss: the reader made the id up. Recorded
    # because a reference from another file, or a response's policy list, carries the new id.
    policy_ids: dict = field(default_factory=dict)
    # Values a spoke's policies share with its requests and PEPs, rewritten so ACAL can hold
    # them (XACML 2.0/3.0): {source value: ACAL value}. Each is also a note.
    issuers: dict = field(default_factory=dict)
    # Other values a reader changed, as (kind, source value, new value), from the
    # ContentChangeWarnings it raised (rule and variable ids made local identifiers).
    content: list = field(default_factory=list)
    category_ids: dict = field(default_factory=dict)
    notice_ids: dict = field(default_factory=dict)

    # (label, the report field holding the mapping) for every kind of content change.
    CONTENT_FIELDS = (
        ("attribute id", "attribute_ids"), ("policy id", "policy_ids"), ("issuer", "issuers"),
        ("category", "category_ids"), ("notice id", "notice_ids"),
    )

    def content_changes(self) -> list[tuple[str, str, str]]:
        """Every value the conversion changed, as (kind, source value, new value)."""
        out = [(label, old, new)
               for label, name in self.CONTENT_FIELDS
               for old, new in sorted(getattr(self, name).items())]
        seen = {(kind, old) for kind, old, _ in out}
        out += [c for c in self.content if (c[0], c[1]) not in seen]
        return out

    @property
    def lossy(self) -> bool:
        return bool(self.notes)

    def add(self, kind: str, message: str, construct: str | None = None) -> None:
        self.notes.append(ConversionNote(kind=kind, message=message, construct=construct))

    def as_dict(self) -> dict:
        return {
            "source_format": self.source_format,
            "source_dialect": self.source_dialect,
            "strict": self.strict,
            "lossy": self.lossy,
            "notes": [
                {"kind": n.kind, "construct": n.construct, "message": n.message}
                for n in self.notes
            ],
            "attribute_ids": dict(self.attribute_ids),
            "policy_ids": dict(self.policy_ids),
            "issuers": dict(self.issuers),
            "category_ids": dict(self.category_ids),
            "notice_ids": dict(self.notice_ids),
            "content_changes": [
                {"kind": kind, "from": old, "to": new} for kind, old, new in self.content_changes()
            ],
        }
