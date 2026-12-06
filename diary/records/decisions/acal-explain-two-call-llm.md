---
{
  "date": "2026-06",
  "id": "acal-explain-two-call-llm",
  "kind": "decision",
  "level": "principle"
}
---
## acal-explain-two-call-llm (June 2026)

`acal-explain` makes two separate LLM calls: (1) structural summary (what the policy does, given the full neutral dict as JSON), (2) observations/nuances (given only the structured analysis findings — shadowed rules, default-deny gaps, obligation gaps, unresolved attrs).

**WHY**: A single call mixing "explain what it does" and "find the problems" produces unfocused output — the model tends to either narrate the JSON or make generic observations without grounding. Separating the calls keeps each prompt tightly scoped. The second call receives pre-computed structured findings rather than raw JSON, which prevents the model from hallucinating issues that aren't there and keeps the observations section factual and specific.