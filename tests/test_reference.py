from __future__ import annotations

import pytest

from food_cost_variance import classify
from food_cost_variance.dataset import STORES, WEEKS
from food_cost_variance.generate import Plants, generate
from food_cost_variance.reference import (
    compute,
    cost_conservation_gaps,
    findings,
    ranked_variances,
)


def _labelled(ref):
    cat = ref.dataset.catalog
    return {
        (cat.ingredients[i].name, store): label for (i, store), label in ref.labels.items() if label
    }


def test_classifier_returns_exactly_the_planted_causes(reference):
    labels = _labelled(reference)
    assert labels == {
        ("mayonnaise", "S1"): classify.SYSTEMATIC,
        ("mayonnaise", "S2"): classify.SYSTEMATIC,
        ("mayonnaise", "S3"): classify.SYSTEMATIC,
        ("mayonnaise", "S4"): classify.SYSTEMATIC,
        ("chicken_breast", "S3"): classify.STORE_EXECUTION,
        ("avocado", "S2"): "count_error:w2-w3",
    }


def test_findings_are_three_and_romaine_is_not_among_them(reference):
    found = findings(reference)
    assert [(f.kind, f.ingredient, f.store) for f in found] == [
        (classify.COUNT_ERROR, "avocado", "S2"),
        (classify.SYSTEMATIC, "mayonnaise", None),
        (classify.STORE_EXECUTION, "chicken_breast", "S3"),
    ]
    assert all(f.ingredient != "romaine" for f in found)
    first = found[0]
    week2, week3 = first.pair_pct
    assert week2 < -0.05 < 0.05 < week3
    assert first.pair_dollars[0] < 0 < first.pair_dollars[1]
    assert abs(first.pct) < 0.05 and abs(sum(first.pair_dollars)) < 0.25 * max(
        abs(d) for d in first.pair_dollars
    )
    assert found[1].pair_pct is None and found[2].pair_pct is None
    assert found[1].pct == pytest.approx(0.25, abs=0.02)
    assert found[2].pct == pytest.approx(0.15, abs=0.02)


def test_romaine_would_be_flagged_if_waste_were_not_logged(dataset, reference):
    # Without subtracting the logged waste, romaine runs about 7.5% over in every store.
    for store in STORES:
        waste = sum(dataset.inventory[(store, w, "romaine")].waste for w in WEEKS)
        theo = sum(reference.theoretical[reference.row(store, w, "romaine")] for w in WEEKS)
        assert waste / theo > classify.PCT_THRESHOLD
        assert abs(reference.v4[(dataset.catalog.ingredient_index("romaine"), store)]) < 0.03


def test_avocado_miscount_reverses_the_following_week(reference):
    w2 = reference.variance_units[reference.row("S2", 2, "avocado")]
    w3 = reference.variance_units[reference.row("S2", 3, "avocado")]
    case_oz = 48 * 7.0
    assert w2 == pytest.approx(-2 * case_oz, rel=0.15)
    assert w3 == pytest.approx(2 * case_oz, rel=0.15)
    assert reference.variance_pct[reference.row("S2", 2, "avocado")] < -0.05
    assert reference.variance_pct[reference.row("S2", 3, "avocado")] > 0.05


def test_cost_conservation_holds_for_every_store_week(reference):
    gaps = cost_conservation_gaps(reference)
    assert len(gaps) == 16
    assert max(abs(g) for g in gaps.values()) < 0.01


def test_food_cost_identity(reference):
    for row in reference.summary:
        gap_pct = row.actual_pct - row.theoretical_pct
        assert gap_pct == pytest.approx(
            (row.variance_dollars + row.waste_dollars) / row.sales_dollars, abs=1e-12
        )


def test_summary_food_cost_is_plausible(reference):
    for row in reference.summary:
        assert 0.22 < row.theoretical_pct < 0.30
        assert row.actual_pct > row.theoretical_pct  # every store runs over theoretical


def test_counterfactual_without_the_miscount_unflags_s2_avocado():
    ref = compute(generate(plants=Plants(miscount_cases=0)))
    assert ref.label("S2", "avocado") == ""
    assert ref.label("S3", "chicken_breast") == classify.STORE_EXECUTION
    assert ref.label("S1", "mayonnaise") == classify.SYSTEMATIC


def test_counterfactual_correcting_the_dressing_card_removes_the_mayonnaise_flag(dataset):
    fixed = dataset.catalog.with_batch_quantity("chipotle_dressing", "mayonnaise", 2.5, "qt")
    ref = compute(dataset.with_catalog(fixed))
    assert all(ref.label(store, "mayonnaise") == "" for store in STORES)
    assert ref.label("S3", "chicken_breast") == classify.STORE_EXECUTION
    assert ref.label("S2", "avocado") == "count_error:w2-w3"


def test_counterfactual_without_over_portioning_unflags_chicken():
    ref = compute(generate(plants=Plants(over_portion=0)))
    assert ref.label("S3", "chicken_breast") == ""


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6])
def test_classification_is_stable_across_seeds(seed):
    ref = compute(generate(seed))
    assert [(f.kind, f.ingredient, f.store) for f in findings(ref)] == [
        (classify.COUNT_ERROR, "avocado", "S2"),
        (classify.SYSTEMATIC, "mayonnaise", None),
        (classify.STORE_EXECUTION, "chicken_breast", "S3"),
    ]


def test_ranked_variances_sorted_by_dollar_size_with_stable_ties(reference):
    ranked = ranked_variances(reference)
    sizes = [abs(r[2]) for r in ranked]
    assert sizes == sorted(sizes, reverse=True)
    assert ranked[0][:2] == ("S3", "chicken_breast")
    assert {r[1] for r in ranked[1:5]} == {"mayonnaise"}
    assert len(ranked) == 24 * 4
