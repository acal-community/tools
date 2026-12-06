---
{
  "date": "2026-06",
  "id": "lark-visit-error-wrapping",
  "kind": "lesson",
  "level": "principle"
}
---
## lark-visit-error-wrapping (June 2026)

**Rule**: In Lark Transformers, any exception raised inside a transformer method is caught by Lark and re-raised wrapped in `lark.exceptions.VisitError`. Catch `VisitError` in the `load()` entry point and unwrap the inner exception before propagating.

**Why**: `ALFAUnsupportedFeatureError` raised inside `applying_kw()` surfaced to callers as `VisitError`, not as the expected exception type. The `strict=True` test that called `pytest.raises(ALFAUnsupportedFeatureError)` would have failed silently — the exception IS raised but under a different type. The fix is a single try/except around `transformer.transform(tree)` that checks `exc.__context__` for known application exception types and re-raises them directly. Without this unwrap, every downstream caller (CLI, tests, external code) would need to know about `VisitError` — a Lark implementation detail that should not leak.