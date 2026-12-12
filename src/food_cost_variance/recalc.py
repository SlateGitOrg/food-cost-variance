"""Recalculate the workbook with the ``formulas`` engine and compare it with the reference."""

from __future__ import annotations

import contextlib
import io
import re
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from food_cost_variance import layout as L
from food_cost_variance.dataset import STORES, WEEKS, Dataset
from food_cost_variance.layout import Layout
from food_cost_variance.reference import Reference, compute
from food_cost_variance.workbook import layout_for

UNIT_TOLERANCE = 1e-6
DOLLAR_TOLERANCE = 0.01
COMPARED_SHEETS = (L.EXPLODE, L.THEORETICAL, L.ACTUAL, L.VARIANCE, L.FLAGS)

_KEY = re.compile(r"^'\[[^\]]+\](?P<sheet>[^']+)'!(?P<cell>[A-Z]+[0-9]+)$")


@dataclass(frozen=True)
class Difference:
    sheet: str
    cell: str
    expected: Any
    got: Any


def recalculate(path: Path | str) -> dict[tuple[str, str], Any]:
    """Recalculate every formula and return ``{(SHEET, "A1"): value}`` for single cells.

    The engine prints a progress bar to stderr and, on some Python versions, emits syntax
    warnings while importing its own modules. Both are suppressed here and nowhere else.
    """
    with warnings.catch_warnings(), contextlib.redirect_stderr(io.StringIO()):
        warnings.simplefilter("ignore")
        import formulas

        model = formulas.ExcelModel().loads(str(path)).finish()
        solution = model.calculate()
    cells: dict[tuple[str, str], Any] = {}
    for key, value in solution.items():
        match = _KEY.match(str(key))
        if match is None:
            continue
        raw = getattr(value, "value", value)
        try:
            cell = raw[0][0]
        except (TypeError, IndexError):
            cell = raw
        cells[(match["sheet"].upper(), match["cell"])] = cell
    return cells


def _as_python(value: Any) -> Any:
    if hasattr(value, "item"):
        return value.item()
    return value


def expected_cells(ref: Reference, lay: Layout) -> dict[tuple[str, str], Any]:
    """Reference value of every Explode, Theoretical, Actual, Variance and Flags cell."""
    cells: dict[tuple[str, str], Any] = {}
    for i in range(lay.n_ing):
        for m in range(lay.n_items):
            cells[(L.EXPLODE.upper(), f"{lay.item_col(m)}{lay.ing_row(i)}")] = ref.explosion[i][m]
    for store in STORES:
        for week in WEEKS:
            for i in range(lay.n_ing):
                r = lay.long_row(store, week, i)
                idx = r - L.FIRST_ROW
                cells[(L.THEORETICAL.upper(), f"D{r}")] = ref.theoretical[idx]
                cells[(L.ACTUAL.upper(), f"D{r}")] = ref.actual[idx]
                cells[(L.VARIANCE.upper(), f"D{r}")] = ref.variance_units[idx]
                cells[(L.VARIANCE.upper(), f"E{r}")] = ref.variance_dollars[idx]
                cells[(L.VARIANCE.upper(), f"F{r}")] = ref.variance_pct[idx]
    for i in range(lay.n_ing):
        for store in STORES:
            r = lay.flag_row(i, store)
            cells[(L.FLAGS.upper(), f"C{r}")] = ref.v4[(i, store)]
            cells[(L.FLAGS.upper(), f"D{r}")] = ref.labels[(i, store)]
    return cells


def compare(
    recalculated: dict[tuple[str, str], Any], expected: dict[tuple[str, str], Any]
) -> list[Difference]:
    """Differences between recalculated workbook cells and the reference."""
    diffs = []
    for (sheet, cell), want in sorted(expected.items()):
        got = _as_python(recalculated.get((sheet, cell)))
        if isinstance(want, str):
            same = isinstance(got, str) and got == want
        else:
            tolerance = (
                DOLLAR_TOLERANCE
                if (sheet == L.VARIANCE.upper() and cell[0] == "E")
                else (UNIT_TOLERANCE)
            )
            same = isinstance(got, int | float) and abs(got - want) <= tolerance
        if not same:
            diffs.append(Difference(sheet, cell, want, got))
    return diffs


def verify(dataset: Dataset, path: Path | str) -> list[Difference]:
    """Recalculate the workbook at ``path`` and compare it with the reference for ``dataset``."""
    return compare(recalculate(path), expected_cells(compute(dataset), layout_for(dataset)))
