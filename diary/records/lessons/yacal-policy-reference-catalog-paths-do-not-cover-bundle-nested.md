---
{
  "date": "2026-06",
  "id": "yacal-policy-reference-catalog-paths-do-not-cover-bundle-nested",
  "kind": "lesson",
  "level": "principle",
  "retired": {
    "date": "2026-12-12",
    "reason": "The catalog now locates PolicyReference with $..PolicyReference, which matches at any depth, including inside a Bundle's policies."
  }
}
---
## yacal-policy-reference-catalog-paths-do-not-cover-bundle-nested (June 2026)

**Rule:** The catalog paths `$.Policy.CombinerInput[].PolicyReference` and `$.Bundle.PolicyReference` do NOT cover `PolicyReference` inside `$.Bundle.Policy[i].CombinerInput[j].PolicyReference`. Test fixtures exercising `policyreference-argument-datatype-agreement` must use a standalone PolicyDocument (root key `Policy`), not a Bundle.

**Why:** The eval_path evaluator matches exact absolute paths. A PolicyReference nested two levels deep inside a Bundle's Policy's CombinerInput is at `$.Bundle.Policy[0].CombinerInput[0].PolicyReference`, which matches neither catalog location. Discovered when Phase 2 test fixtures produced 0 skips instead of 1 because the checker never visited the PolicyReference.