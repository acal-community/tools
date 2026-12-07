---
{
  "date": "2026-12-07",
  "id": "source-language-symbols-ride-document-metadata-in-the-tool-namespace",
  "index": "ALFA declarations ride document Metadata as one JSON attribute in the tool namespace (https://github.com/acal-community/tools/id/), never on ShortIdType.",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "source-language-declarations-ride-document-metadata-not-shortidtype"
  ]
}
---
## source-language-symbols-ride-document-metadata-in-the-tool-namespace (December 7, 2026) (→ ADR-0007)

An ALFA attribute declaration binds four facts — short name, `id`, `category`, `type` — and
`ShortIdType` is `Name` → `Value`, so two of them have nowhere to go. They ride the
document-level `Metadata` instead, as the source language's whole symbol table serialized to
one JSON attribute under `https://github.com/acal-community/tools/id/provenance/source-symbols`.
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

The tool namespace is `https://github.com/acal-community/tools/id/`. It was first written as
`urn:com.github.acal-community.tools:1.0:…`, which is a valid URI but not a valid URN: RFC 8141
allows only letters, digits and hyphens in a namespace identifier (→
spoke-identifiers-stay-if-valid-and-are-qualified-otherwise). The project owns no domain; the
GitHub URL is under the organization's control and needs no registration.
