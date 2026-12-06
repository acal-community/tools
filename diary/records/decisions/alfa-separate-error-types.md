---
{
  "date": "2026-06",
  "id": "alfa-separate-error-types",
  "kind": "decision",
  "level": "principle"
}
---
## alfa-separate-error-types (June 2026)

The ALFA reader defines two distinct exception classes: `ALFASyntaxError(ValueError)` for parse failures and `ALFAUnsupportedFeatureError(ValueError)` for semantic conversion failures. Both inherit `ValueError`, matching `XACMLUnsupportedFeatureError`.

**WHY**: Callers need to distinguish "this file is not valid ALFA syntax" (user supplied wrong input) from "this ALFA construct has no ACAL equivalent" (language gap, user needs to redesign). These require different user actions and different error messages. Inheriting `ValueError` rather than stdlib `SyntaxError` keeps the exceptions in application-error territory rather than interpreter-error territory, avoiding the need to populate interpreter-specific attributes (`lineno`, `filename`, `offset`) that `SyntaxError` carries.