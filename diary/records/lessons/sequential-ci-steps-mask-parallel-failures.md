---
{
  "date": "2026-07",
  "id": "sequential-ci-steps-mask-parallel-failures",
  "kind": "lesson",
  "level": "principle"
}
---
## sequential-ci-steps-mask-parallel-failures (July 2026)

**Rule**: When a CI job runs each package as its own sequential step, guard the test steps with
`if: ${{ !cancelled() }}`. Without it, the first failing package aborts the job and every later
package's result is simply unknown — which reads identically to "those packages are fine."

**Why**: A spec change broke `yacal-validator` and `jacal-validator` in exactly the same way and
for exactly the same reason. CI reported only yacal's five failures; jacal's four were invisible
because the job stopped at the yacal step, and the natural reading of the log was that the
breakage was confined to one package. The real scope was only visible after reproducing locally.
The steps are sequential for a mundane reason — the packages' `tests/test_fixtures.py` modules
share a basename, so pytest cannot collect them in one invocation — so this masking is structural
to how the job is laid out, not a one-off.