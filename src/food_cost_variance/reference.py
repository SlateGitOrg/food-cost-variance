"""Pure-Python reference for every number the workbook computes."""

from __future__ import annotations

from dataclasses import dataclass

from food_cost_variance import classify
from food_cost_variance.classify import CellVariance
from food_cost_variance.dataset import STORES, WEEKS, Dataset, row_index
from food_cost_variance.explode import explode, plate_costs


@dataclass(frozen=True)
class SummaryRow:
    store: str
    week: int
    sales_dollars: float
    theoretical_dollars: float
    actual_dollars: float
    waste_dollars: float
    variance_dollars: float

    @property
    def theoretical_pct(self) -> float:
        return self.theoretical_dollars / self.sales_dollars

    @property
    def actual_pct(self) -> float:
        return self.actual_dollars / self.sales_dollars


@dataclass(frozen=True)
class Finding:
    """One classified finding.

    ``store`` is None when a systematic cause qualifies in every store, and a comma-separated list
    of the qualifying stores when only some do. ``pct`` and ``dollars`` cover the four weeks; for a
    count error ``pair_pct`` and ``pair_dollars`` hold the two weeks of the swing (the real signal,
    since the four-week total nets to almost nothing).
    """

    kind: str
    ingredient: str
    store: str | None
    weeks: str
    pct: float
    dollars: float
    pair_pct: tuple[float, float] | None = None
    pair_dollars: tuple[float, float] | None = None


@dataclass(frozen=True)
class Reference:
    dataset: Dataset
    explosion: list[list[float]]
    theoretical: list[float]
    actual: list[float]
    variance_units: list[float]
    variance_dollars: list[float]
    variance_pct: list[float]
    v4: dict[tuple[int, str], float]
    labels: dict[tuple[int, str], str]
    summary: list[SummaryRow]

    def row(self, store: str, week: int, ingredient: str) -> int:
        cat = self.dataset.catalog
        return row_index(store, week, cat.ingredient_index(ingredient), len(cat.ingredients))

    def label(self, store: str, ingredient: str) -> str:
        return self.labels[(self.dataset.catalog.ingredient_index(ingredient), store)]


def compute(dataset: Dataset) -> Reference:
    """Compute theoretical and actual usage, variances, classification and the summary."""
    cat = dataset.catalog
    n = len(cat.ingredients)
    matrix = explode(cat)
    size = len(STORES) * len(WEEKS) * n
    theo = [0.0] * size
    actual = [0.0] * size
    var_u = [0.0] * size
    var_d = [0.0] * size
    var_p = [0.0] * size
    waste_d = [0.0] * size
    summary = []
    for store in STORES:
        for week in WEEKS:
            sold = dataset.sales[(store, week)]
            theo_d = act_d = wst_d = var_dollars = 0.0
            for i, ing in enumerate(cat.ingredients):
                r = row_index(store, week, i, n)
                inv = dataset.inventory[(store, week, ing.name)]
                unit_cost = inv.case_cost / ing.ru_per_purchase
                theo[r] = sum(s * q for s, q in zip(sold, matrix[i], strict=True))
                actual[r] = (
                    inv.begin * ing.ru_per_count
                    + inv.purchases * ing.ru_per_purchase
                    - inv.end * ing.ru_per_count
                )
                var_u[r] = actual[r] - theo[r] - inv.waste
                var_d[r] = var_u[r] * unit_cost
                var_p[r] = var_u[r] / theo[r] if theo[r] else 0.0
                waste_d[r] = inv.waste * unit_cost
                theo_d += theo[r] * unit_cost
                act_d += actual[r] * unit_cost
                wst_d += waste_d[r]
                var_dollars += var_d[r]
            sales_d = sum(s * item.price for s, item in zip(sold, cat.items, strict=True))
            summary.append(SummaryRow(store, week, sales_d, theo_d, act_d, wst_d, var_dollars))
    v4: dict[tuple[int, str], float] = {}
    labels: dict[tuple[int, str], str] = {}
    for i in range(n):
        cells = []
        for store in STORES:
            rows = [row_index(store, w, i, n) for w in WEEKS]
            total_theo = sum(theo[r] for r in rows)
            four = sum(var_u[r] for r in rows) / total_theo
            v4[(i, store)] = four
            cells.append(CellVariance([var_u[r] for r in rows], [var_p[r] for r in rows], four))
        for store, label in zip(STORES, classify.classify_ingredient(cells), strict=True):
            labels[(i, store)] = label
    return Reference(dataset, matrix, theo, actual, var_u, var_d, var_p, v4, labels, summary)


def findings(ref: Reference) -> list[Finding]:
    """Group the per-cell labels into findings: one per systematic ingredient, one per cell else."""
    cat = ref.dataset.catalog
    out: list[Finding] = []
    for i, ing in enumerate(cat.ingredients):
        stores = [(s, ref.labels[(i, s)]) for s in STORES]
        flagged = [st for st, label in stores if label == classify.SYSTEMATIC]
        if flagged:
            pcts = [ref.v4[(i, st)] for st in flagged]
            dollars = sum(_cell_dollars(ref, st, i) for st in flagged)
            where = None if len(flagged) == len(STORES) else ",".join(flagged)
            out.append(
                Finding(
                    classify.SYSTEMATIC, ing.name, where, "w1-w4", sum(pcts) / len(pcts), dollars
                )
            )
        for store, label in stores:
            if label == classify.SYSTEMATIC or not label:
                continue
            kind, _, weeks = label.partition(":")
            pair_pct = pair_dollars = None
            if kind == classify.COUNT_ERROR:
                first = int(weeks[1]) - 1
                n = len(cat.ingredients)
                rows = [row_index(store, w, i, n) for w in WEEKS[first : first + 2]]
                pair_pct = (ref.variance_pct[rows[0]], ref.variance_pct[rows[1]])
                pair_dollars = (ref.variance_dollars[rows[0]], ref.variance_dollars[rows[1]])
            out.append(
                Finding(
                    kind,
                    ing.name,
                    store,
                    weeks or "w1-w4",
                    ref.v4[(i, store)],
                    _cell_dollars(ref, store, i),
                    pair_pct,
                    pair_dollars,
                )
            )
    kind_order = {classify.COUNT_ERROR: 0, classify.SYSTEMATIC: 1, classify.STORE_EXECUTION: 2}
    return sorted(out, key=lambda f: (kind_order[f.kind], f.ingredient, f.store or ""))


def _cell_dollars(ref: Reference, store: str, ingredient_idx: int) -> float:
    n = len(ref.dataset.catalog.ingredients)
    return sum(ref.variance_dollars[row_index(store, w, ingredient_idx, n)] for w in WEEKS)


def ranked_variances(ref: Reference) -> list[tuple[str, str, float, float]]:
    """(store, ingredient, 4-week variance dollars, 4-week variance %) by size of dollars."""
    cat = ref.dataset.catalog
    rows = [
        (store, ing.name, _cell_dollars(ref, store, i), ref.v4[(i, store)])
        for i, ing in enumerate(cat.ingredients)
        for store in STORES
    ]
    return sorted(rows, key=lambda r: (-abs(r[2]), r[0], r[1]))


def cost_conservation_gaps(ref: Reference) -> dict[tuple[str, int], float]:
    """Per store-week dollar gap: sales x plate cost minus theoretical usage x unit cost."""
    cat = ref.dataset.catalog
    gaps = {}
    for store in STORES:
        for week in WEEKS:
            unit_costs = [dataset_cost for dataset_cost in _unit_costs(ref.dataset, store, week)]
            by_plate = sum(
                s * c
                for s, c in zip(
                    ref.dataset.sales[(store, week)], plate_costs(cat, unit_costs), strict=True
                )
            )
            n = len(cat.ingredients)
            by_usage = sum(
                ref.theoretical[row_index(store, week, i, n)] * unit_costs[i] for i in range(n)
            )
            gaps[(store, week)] = by_plate - by_usage
    return gaps


def _unit_costs(dataset: Dataset, store: str, week: int) -> list[float]:
    return [dataset.unit_cost(store, week, ing.name) for ing in dataset.catalog.ingredients]
