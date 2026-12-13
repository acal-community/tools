# acal-rules

The ACAL model rules, written once and shared by every validator in this repo
(`yacal-validator`, `jacal-validator`, and next `xacml-validator`):

- the engine for the specification's machine-readable constraint catalog;
- short-identifier expansion and resolution;
- the supplementary model checks that cover what the catalog does not: rule-id uniqueness,
  variable scope, bag versus single value, supported XPath versions, and value
  representation.

They run over a document in the ACAL document model (the JACAL shape). YACAL and JACAL
documents are already that shape once parsed; XACML 4.0 documents are read into it by
acal-core's XACML 4.0 reader.

```python
from acal_rules.constraints import evaluate, load_catalog

issues, total, evaluated, skipped = evaluate(
    document, load_catalog(catalog_path), prefix="jacal", serialization="JACAL",
)
```

`prefix` and `serialization` name the caller in rule ids (`jacal:…`, `jacal-skip:…`) and spec
references. This package has no command line; it is used through the validators.
