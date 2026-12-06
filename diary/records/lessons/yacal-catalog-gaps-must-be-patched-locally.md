---
{
  "date": "2026-06",
  "id": "yacal-catalog-gaps-must-be-patched-locally",
  "kind": "lesson",
  "level": "principle"
}
---
## yacal-catalog-gaps-must-be-patched-locally (June 2026)

**Rule:** When the upstream constraint catalog is wrong or incomplete, implement supplementary checks in `constraints.py` and increment `constraints_total`/`constraints_evaluated`. Never document a silent false negative as a "known gap."

**Why:** yacal-validator is positioned as the gold-standard reference implementation. Two catalog defects were found: (1) no rule for duplicate Rule IDs within a Policy CombinerInput, (2) `shortidset-shortid-name-unique` has path `$.ShortIdSet[].ShortId` matching no real document form. Both were implemented locally. Coverage reporting must stay accurate — supplementary checks must increment counters. (→ constraint-coverage-always-surfaced)