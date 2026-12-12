from __future__ import annotations

from food_cost_variance import classify
from food_cost_variance.classify import CellVariance


def _cell(units, theo=100.0):
    pct = [u / theo for u in units]
    return CellVariance(units, pct, sum(units) / (theo * len(units)))


def test_count_error_pair_found_when_following_week_reverses():
    units = [1.0, -20.0, 19.0, 0.5]
    pct = [u / 100 for u in units]
    assert classify.count_error_pair(units, pct) == 1
    assert classify.count_error_label(1) == "count_error:w2-w3"


def test_count_error_needs_the_reversal_to_cancel():
    units = [-20.0, 10.0, 1.0, 1.0]  # opposite signs but only half cancels
    assert classify.count_error_pair(units, [u / 100 for u in units]) is None


def test_count_error_needs_both_weeks_beyond_five_percent():
    units = [-20.0, 4.0, 1.0, 1.0]  # second week is only 4%
    assert classify.count_error_pair(units, [u / 100 for u in units]) is None


def test_same_sign_pair_is_not_a_count_error():
    units = [20.0, 21.0, 0.0, 0.0]
    assert classify.count_error_pair(units, [u / 100 for u in units]) is None


def test_systematic_needs_three_stores_with_similar_size():
    assert classify.is_systematic([0.25, 0.24, 0.26, 0.27])
    assert classify.is_systematic([0.12, 0.12, 0.12, 0.045])  # three of four is enough
    assert classify.is_systematic([-0.12, -0.10, -0.11, -0.13])
    assert not classify.is_systematic([0.25, 0.24, 0.0, 0.0])  # only two stores
    assert not classify.is_systematic([0.25, 0.24, 0.26, 0.0])  # fourth store spreads it out
    assert not classify.is_systematic([0.06, 0.40, 0.06, 0.40])  # same sign, wildly different size


def test_systematic_ignores_small_variances():
    assert not classify.is_systematic([0.04, 0.03, 0.04, 0.045])


def test_store_execution_needs_twice_the_median_and_persistence():
    others = [0.01, 0.0, 0.02]
    steady = [0.15, 0.14, 0.16, 0.15]
    assert classify.is_store_execution(0.15, others, steady)
    assert not classify.is_store_execution(0.15, [0.10, 0.09, 0.08], steady)  # peers also high
    one_week = [0.60, -0.01, 0.0, 0.0]
    assert not classify.is_store_execution(0.15, others, one_week)  # one bad week only
    assert not classify.is_store_execution(0.04, others, steady)  # under the 5% floor


def test_precedence_count_error_beats_systematic_and_execution():
    reversing = _cell([30.0, -29.0, 30.0, 25.0])  # pair w1-w2 is first
    steady = _cell([20.0, 20.0, 20.0, 20.0])
    labels = classify.classify_ingredient([reversing, steady, steady, steady])
    assert labels[0] == "count_error:w1-w2"
    assert labels[1:] == [classify.SYSTEMATIC] * 3


def test_clean_ingredient_has_no_labels():
    quiet = _cell([1.0, -2.0, 1.5, 0.5])
    assert classify.classify_ingredient([quiet] * 4) == [""] * 4


def test_single_store_over_run_is_execution_not_systematic():
    over = _cell([15.0, 14.0, 16.0, 15.0])
    quiet = _cell([1.0, -1.0, 1.0, 0.0])
    labels = classify.classify_ingredient([quiet, quiet, over, quiet])
    assert labels == ["", "", classify.STORE_EXECUTION, ""]


def test_dissenting_store_is_not_labelled_systematic():
    quiet = _cell([4.5, 4.5, 4.5, 4.5])  # 4.5%: under the 5% bar, as in the CV-passing case
    over = _cell([12.0, 12.0, 12.0, 12.0])
    assert classify.classify_ingredient([over, over, over, quiet]) == [
        classify.SYSTEMATIC,
        classify.SYSTEMATIC,
        classify.SYSTEMATIC,
        "",
    ]
    under = _cell([-12.0, -12.0, -12.0, -12.0])
    labels = classify.classify_ingredient([under, under, under, _cell([-4.5] * 4)])
    assert labels == [classify.SYSTEMATIC] * 3 + [""]
