---
{
  "date": "2026-07",
  "id": "source-language-declarations-ride-document-metadata-not-shortidtype",
  "kind": "decision",
  "level": "principle"
}
---
## source-language-declarations-ride-document-metadata-not-shortidtype (July 2026) (→ ADR-0007)

An ALFA attribute declaration binds four facts — short name, `id`, `category`, `type` — and
`ShortIdType` is `Name` → `Value`, so two of them have nowhere to go. They ride the
document-level `Metadata` instead, as the source language's whole symbol table serialized to
one JSON attribute under `urn:com.github.acal-community.tools:1.0:provenance:source-symbols`.
`ShortIdType` is left alone.

**WHY**: the obvious fix — `Metadata` on `ShortIdType` — was the wrong ask twice over.
Mechanically, `ShortIdType` is attribute-only in the XSD, so a child element converts it from
an empty complexType into one with a content model, in the type with the most instances per
document. Structurally, it would put the same fact in two places, since the transformer must
stamp `category` and datatype onto every referencing `AttributeDesignator` regardless.

The alternative on the table — model each declaration as a `SharedVariableDefinition` wrapping
an `AttributeDesignator` — needs no schema change at all, and was still rejected: a
`SharedVariableDefinition` is normative and evaluable. It fabricates policy content to store
facts that are not policy, so the document gains variables its author never wrote and no reader
can afterwards tell a synthesised one from an intended one. Same category error as
`PolicyIssuer`, one level down.

The payoff is that the *ask* shrinks. With ALFA solved inside the container, the required
attachment points drop from five (`Bundle`, `Policy`, `ShortIdSet`, `ShortId`,
`SharedVariableDefinition`) to two — one new type, one sentence of normative text.
`ShortIdSetType` and `SharedVariableDefinitionType` remain reasonable and are documented as
not-required rather than dropped.

Two notes on honesty here: the payload uses the **tool** namespace, not
`urn:oasis:names:tc:acal:1.0:`, because an identifier in the OASIS namespace claims TC
assignment and this payload's shape is defined only by this repository. And this **preserves**
what a writer back to ALFA would need — it does not restore ALFA. There is no ALFA writer
(`languages.py`: `can_write=False`), so calling it round-tripping would overclaim.