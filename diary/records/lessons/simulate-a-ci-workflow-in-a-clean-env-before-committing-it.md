---
{
  "date": "2026-07",
  "id": "simulate-a-ci-workflow-in-a-clean-env-before-committing-it",
  "kind": "lesson",
  "level": "principle"
}
---
## simulate-a-ci-workflow-in-a-clean-env-before-committing-it (July 2026)

**Rule**: Before committing a CI workflow, run its exact install-and-test sequence in a throwaway
clean environment (fresh venv, isolated `$HOME` for an empty cache, freshly cloned dependencies).
A dependency already present on the dev machine hides an install failure that a fresh runner will
hit on the first run.

**Why**: The CI setup installed `acal-explain`, whose `litellm` dependency pulls a heavy sdist
stack (openai, tokenizers, tiktoken, aiohttp). On the dev machine litellm was already installed
(anaconda), so `pip install -e ./acal-explain[dev]` "worked". In a fresh venv it failed to build,
and — because it is a hard dependency — took acal-explain's own install down with it, which would
have been a red first CI run debugged in the Actions UI instead of locally. The simulation caught
it, and the fix was better than a workaround: litellm became an optional `[llm]` extra, since the
code already imports it lazily and the tests mock it. The general trap: "it installs on my
machine" is not evidence it installs on a clean one. (→ conversion-report-never-enters-the-document
is unrelated; this pairs with a-content-blind-cache-makes-a-test-suite-lie — both are "green here,
red there" failures.)