"""Unit tests for the constraint-catalog evaluator itself, using synthetic catalogs.

These pin how the evaluator reads the catalog notation, independent of whichever spec
version the fixture suite runs against. The same tests exist, word for word, in both
validators: the evaluator constrains the ACAL model, not one serialization of it.
"""
from __future__ import annotations

from jacal_validator.constraints import evaluate


def _rule_ids(issues):
    return [i.rule_id for i in issues]


# ---------------------------------------------------------------------------
# Coverage: a rule that was not evaluated is never reported as evaluated
# ---------------------------------------------------------------------------

def test_unknown_rule_kind_is_reported_and_counted_as_skipped():
    catalog = {"Rule": [{"Id": "future-rule", "Kind": "someKindFromALaterCatalog"}]}

    issues, total, evaluated, skipped = evaluate({}, catalog)

    assert (total, evaluated, skipped) == (1 + _supplementary_count(), _supplementary_count(), 1)
    assert "jacal-skip:future-rule" in _rule_ids(issues)
    assert any("someKindFromALaterCatalog" in i.message for i in issues)


def test_rule_that_raises_is_counted_as_skipped_not_evaluated():
    # A path without '$' and without ObjectLocations is malformed: evaluating it raises.
    catalog = {"Rule": [{
        "Id": "broken-rule",
        "Kind": "uniqueByProperty",
        "AppliesTo": {"CollectionPath": "Policy.Parameter"},
        "KeyProperties": ["Name"],
    }]}

    issues, total, evaluated, skipped = evaluate({"Policy": {"Parameter": []}}, catalog)

    assert skipped == 1
    assert evaluated == total - 1
    assert "jacal-eval-error:broken-rule" in _rule_ids(issues)


def test_empty_catalog_evaluates_only_supplementary_checks():
    issues, total, evaluated, skipped = evaluate({}, {"Rule": []})

    assert (total, evaluated, skipped) == (_supplementary_count(),) * 2 + (0,)
    assert issues == []


def _supplementary_count() -> int:
    from jacal_validator.constraints import _SUPPLEMENTARY_CHECKS
    return len(_SUPPLEMENTARY_CHECKS)
