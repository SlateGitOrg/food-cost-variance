"""Variance classifier.

Rules are applied per (store, ingredient) in this order, and the first match wins:

1. count error: in consecutive weeks w and w+1 both |v%| > 5%, the signs are opposite and
   |v_w + v_(w+1)| (units) is below 25% of the larger of |v_w| and |v_(w+1)|;
2. systematic: the 4-week v% is beyond 5% with the same sign in at least 3 of the 4 stores and
   the spread across stores is small (population standard deviation below 0.35 times the mean's
   magnitude, the coefficient of variation; all four stores enter it, including a dissenter).
   Only the stores that themselves show the majority sign beyond 5% are labelled; a dissenting
   store falls through to the next rule;
3. store execution: the store's 4-week v% is above 5%, above twice the median of the other
   stores, and positive in at least 3 of the 4 weeks.

The same rules are written as worksheet formulas in the ``Flags`` sheet; ``verify`` checks that
both agree.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

PCT_THRESHOLD = 0.05
COUNT_ERROR_CANCEL = 0.25
SYSTEMATIC_MIN_STORES = 3
SYSTEMATIC_MAX_CV = 0.35
EXECUTION_MEDIAN_MULTIPLE = 2.0
EXECUTION_MIN_POSITIVE_WEEKS = 3

COUNT_ERROR = "count_error"
SYSTEMATIC = "systematic"
STORE_EXECUTION = "store_execution"


def count_error_label(first_week_index: int) -> str:
    """Label for a pair starting at zero-based week index, such as ``count_error:w2-w3``."""
    return f"{COUNT_ERROR}:w{first_week_index + 1}-w{first_week_index + 2}"


def count_error_pair(units: list[float], pct: list[float]) -> int | None:
    """Zero-based index of the first week of the first count-error pair, or None."""
    for w in range(len(units) - 1):
        a, b = units[w], units[w + 1]
        if (
            abs(pct[w]) > PCT_THRESHOLD
            and abs(pct[w + 1]) > PCT_THRESHOLD
            and pct[w] * pct[w + 1] < 0
            and abs(a + b) < COUNT_ERROR_CANCEL * max(abs(a), abs(b))
        ):
            return w
    return None


def systematic_sign(v4_by_store: list[float]) -> int:
    """+1 or -1 when the ingredient is systematic in that direction, else 0."""
    positive = sum(v > PCT_THRESHOLD for v in v4_by_store)
    negative = sum(v < -PCT_THRESHOLD for v in v4_by_store)
    if max(positive, negative) < SYSTEMATIC_MIN_STORES:
        return 0
    mean = sum(v4_by_store) / len(v4_by_store)
    if statistics.pstdev(v4_by_store) >= SYSTEMATIC_MAX_CV * abs(mean):
        return 0
    return 1 if positive > negative else -1


def is_systematic(v4_by_store: list[float]) -> bool:
    """Same-sign, similar-size variance in most stores."""
    return systematic_sign(v4_by_store) != 0


def store_is_systematic(v4: float, sign: int) -> bool:
    """A store carries the systematic label only if its own 4-week v% shows the majority sign."""
    return v4 * sign > PCT_THRESHOLD


def is_store_execution(v4: float, others_v4: list[float], weekly_pct: list[float]) -> bool:
    """One store persistently above its peers."""
    return (
        v4 > PCT_THRESHOLD
        and v4 > EXECUTION_MEDIAN_MULTIPLE * statistics.median(others_v4)
        and sum(p > 0 for p in weekly_pct) >= EXECUTION_MIN_POSITIVE_WEEKS
    )


@dataclass(frozen=True)
class CellVariance:
    """Weekly variance of one store and ingredient."""

    units: list[float]
    pct: list[float]
    v4: float


def classify_ingredient(cells: list[CellVariance]) -> list[str]:
    """Classify one ingredient in every store; returns a label per store ('' when clean)."""
    v4s = [c.v4 for c in cells]
    sign = systematic_sign(v4s)
    labels = []
    for s, cell in enumerate(cells):
        pair = count_error_pair(cell.units, cell.pct)
        if pair is not None:
            labels.append(count_error_label(pair))
        elif sign and store_is_systematic(cell.v4, sign):
            labels.append(SYSTEMATIC)
        elif is_store_execution(cell.v4, v4s[:s] + v4s[s + 1 :], cell.pct):
            labels.append(STORE_EXECUTION)
        else:
            labels.append("")
    return labels
