"""Weekly sales and inventory records, and their CSV round trip."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from food_cost_variance.model import PACKAGED_CATALOG, Catalog, load_catalog

STORES = ("S1", "S2", "S3", "S4")
WEEKS = (1, 2, 3, 4)

CATALOG_FILE = "catalog.yaml"
SALES_FILE = "sales.csv"
INVENTORY_FILE = "inventory.csv"


@dataclass(frozen=True)
class Inventory:
    """One store-week-ingredient inventory record.

    Counts are in the ingredient's count unit, purchases in purchase packs (cases), waste in
    recipe units and ``case_cost`` is that week's invoice cost of one pack.
    """

    begin: float
    purchases: float
    end: float
    waste: float
    case_cost: float


@dataclass(frozen=True)
class Dataset:
    """A catalog plus 4 stores x 4 weeks of sales and inventory records."""

    catalog: Catalog
    sales: dict[tuple[str, int], list[int]]
    inventory: dict[tuple[str, int, str], Inventory]

    def with_catalog(self, catalog: Catalog) -> Dataset:
        return replace(self, catalog=catalog)

    def unit_cost(self, store: str, week: int, ingredient: str) -> float:
        """Cost of one recipe unit that week."""
        ing = self.catalog.ingredient(ingredient)
        return self.inventory[(store, week, ingredient)].case_cost / ing.ru_per_purchase


def row_index(store: str, week: int, ingredient_idx: int, n_ingredients: int) -> int:
    """Zero-based position of a store-week-ingredient row in the long sheets."""
    return ((STORES.index(store) * len(WEEKS)) + WEEKS.index(week)) * n_ingredients + ingredient_idx


def write_dataset(directory: Path | str, dataset: Dataset) -> None:
    """Write the catalog, sales and inventory files into ``directory``."""
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PACKAGED_CATALOG, out / CATALOG_FILE)
    items = [item.name for item in dataset.catalog.items]
    sales_rows = [
        {"store": s, "week": w, **dict(zip(items, dataset.sales[(s, w)], strict=True))}
        for s in STORES
        for w in WEEKS
    ]
    pd.DataFrame(sales_rows).to_csv(out / SALES_FILE, index=False)
    inv_rows = []
    for s in STORES:
        for w in WEEKS:
            for ing in dataset.catalog.ingredients:
                rec = dataset.inventory[(s, w, ing.name)]
                inv_rows.append(
                    {
                        "store": s,
                        "week": w,
                        "ingredient": ing.name,
                        "begin_count": rec.begin,
                        "purchases": rec.purchases,
                        "end_count": rec.end,
                        "waste": rec.waste,
                        "case_cost": rec.case_cost,
                    }
                )
    pd.DataFrame(inv_rows).to_csv(out / INVENTORY_FILE, index=False)


def load_dataset(directory: Path | str) -> Dataset:
    """Read a dataset directory written by :func:`write_dataset`."""
    src = Path(directory)
    catalog = load_catalog(src / CATALOG_FILE)
    items = [item.name for item in catalog.items]
    sales_df = pd.read_csv(src / SALES_FILE)
    sales = {
        (str(row["store"]), int(row["week"])): [int(row[name]) for name in items]
        for _, row in sales_df.iterrows()
    }
    inv_df = pd.read_csv(src / INVENTORY_FILE)
    inventory = {
        (str(r.store), int(r.week), str(r.ingredient)): Inventory(
            begin=float(r.begin_count),
            purchases=float(r.purchases),
            end=float(r.end_count),
            waste=float(r.waste),
            case_cost=float(r.case_cost),
        )
        for r in inv_df.itertuples(index=False)
    }
    expected = len(STORES) * len(WEEKS) * len(catalog.ingredients)
    if len(inventory) != expected or len(sales) != len(STORES) * len(WEEKS):
        raise ValueError("dataset is not 4 stores x 4 weeks for every ingredient")
    return Dataset(catalog=catalog, sales=sales, inventory=inventory)
