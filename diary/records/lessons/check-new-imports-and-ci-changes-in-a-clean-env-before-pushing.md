---
{
  "date": "2026-12-06",
  "id": "check-new-imports-and-ci-changes-in-a-clean-env-before-pushing",
  "index": "Before pushing a CI change or a new import, run CI's exact install-and-test steps in a clean venv",
  "kind": "lesson",
  "level": "principle",
  "supersedes": [
    "simulate-a-ci-workflow-in-a-clean-env-before-committing-it"
  ]
}
---
## check-new-imports-and-ci-changes-in-a-clean-env-before-pushing (December 6, 2026)

**Rule**: Before pushing a change that edits a CI workflow, adds an `import` (in source *or*
tests), or adds a dependency, run CI's exact install-and-test sequence in a throwaway clean
environment: a fresh venv, the workflow's own `pip install` lines, an isolated `$HOME` for an
empty cache, and the spec checked out at the ref CI pins. Confirm that a package imports when it
is installed *alone*, not only beside its siblings. A dependency already on the dev machine, or
pulled in by a sibling package, hides a failure that a fresh runner hits on the first run.

**Why**: It happened twice, and the second time slipped through because the rule's wording
was too narrow.

- The CI setup installed `acal-explain`, whose `litellm` dependency failed to build in a fresh
  venv. On the dev machine (anaconda) it was already installed, so the install "worked". The
  simulation caught it, and litellm became an optional `[llm]` extra.
- A new validator test imported PyYAML. Neither validator declares it, and the conda `base` env
  has it, so every local run passed and the pushed commit failed CI at collection. The old rule
  said "before committing a CI workflow", and this was a test file, so it was never applied. The
  clean-venv run that confirmed the fix also exposed a second hidden dependency:
  `jacal-validator` imported `ruamel.yaml` without declaring it and worked only when installed
  beside `yacal-validator`.

"It passes on my machine" is not evidence that it passes on a clean one. This pairs with
`a-content-blind-cache-makes-a-test-suite-lie`: both are "green here, red there" failures.
