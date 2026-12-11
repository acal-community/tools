---
{
  "date": "2026-12-10",
  "id": "validators-require-every-published-schema",
  "index": "Every validator requires the core schema, both profile schemas and the catalog; a missing one is a tool error, never a smaller validation",
  "kind": "decision",
  "level": "detail"
}
---
## validators-require-every-published-schema (December 10, 2026)

Each validator requires every schema file it validates against: the core structure schema,
the XPath and JSONPath profile schemas, and the constraint catalog. A missing or unreadable
file is a tool error (exit 2) that names the file. A run never goes ahead with fewer schemas
than the published set. The hint to run `--refresh-schemas` appears only for a URL source,
because a local checkout has nothing to refresh.

The predefined short-identifier sets are different. A document that references one which
cannot be loaded is reported INCOMPLETE, naming the file
(→ validator-supplements-are-shared-model-rules).

**Why:** The profile schemas define shapes the core schema refers to. When a missing profile
schema was skipped, the run validated less than the published schema set and still reported
a result as if it had not. An outside review raised this for `xacml-validator`, and the owner
extended the rule to all three validators.
