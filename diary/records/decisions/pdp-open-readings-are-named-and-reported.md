---
{
  "date": "2026-12-20",
  "id": "pdp-open-readings-are-named-and-reported",
  "index": "Where the text leaves a choice open, acal-pdp takes one reading, names it in its README and code with the sentence it rests on, makes it configurable where cheap, and reports the configuration with every result",
  "kind": "decision",
  "level": "detail"
}
---
## pdp-open-readings-are-named-and-reported (December 20, 2026)

Where ACAL Core leaves a choice open, `acal-pdp` implements one reading, numbered in
`acal-pdp/README.md` ("Readings") and cited at the code it governs, with the section it rests on.
Where switching is cheap it is an option: the status an Indeterminate deny- or permit-overrides
result carries (`--indeterminate-status`), the supported integer interval, refusal of a request
holding an out-of-interval integer, the implicit timezone, the request's date and time,
missing-attribute detail, optional functions declared unsupported, and what an invalid input gives.
`evaluator.configuration` reports every setting with each result. The implementation-defined
conditions Annex C.2.6 requires to be documented (the supported integer interval, input acceptance
limits, whether out-of-interval requests are refused) are in the README.

**Why:** a result can then be checked against the text, and a disagreement settled there, instead
of against a choice nobody stated.
