"""Seeded synthetic data with planted causes.

Planted causes (all configurable through :class:`Plants`):

* the chipotle dressing card lists 2 qt of mayonnaise per batch but kitchens use 2.5 qt, so
  mayonnaise runs about 25% over theoretical in every store;
* store S3 over-portions chicken by about 15% every week;
* store S2's week-2 ending avocado count is overstated by 2 cases, which is also next week's
  beginning count: a negative variance in week 2 and a positive one in week 3;
* romaine waste is logged at every store, so it is explained and must not be flagged;
* the avocado case price rises 18% from week 3.

Random draws are keyed by (seed, purpose, store, week, ingredient) so switching one plant off
leaves every other number unchanged.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from food_cost_variance.dataset import STORES, WEEKS, Dataset, Inventory
from food_cost_variance.explode import explode
from food_cost_variance.model import Catalog, load_catalog

DEFAULT_SEED = 2026
STORE_SIZE = {"S1": 1.05, "S2": 0.92, "S3": 1.0, "S4": 0.88}
SALES_MIN, SALES_MAX = 300, 2000
NOISE_AMPLITUDES = (0.02, 0.025, 0.03)
LOGGED_WASTE_RANGE = {"romaine": (0.06, 0.09)}


@dataclass(frozen=True)
class Plants:
    """Which causes are planted into the data."""

    kitchen_mayo_qt: float | None = 2.5
    over_portion: float = 0.15
    over_portion_store: str = "S3"
    over_portion_ingredient: str = "chicken_breast"
    miscount_cases: float = 2.0
    miscount_store: str = "S2"
    miscount_ingredient: str = "avocado"
    miscount_week: int = 2
    price_rise: float = 0.18
    price_rise_ingredient: str = "avocado"
    price_rise_week: int = 3


def _rng(seed: int, *key: object) -> random.Random:
    return random.Random("/".join([str(seed), *map(str, key)]))


def _fold(units: int) -> int:
    """Reflect a draw that leaves [SALES_MIN, SALES_MAX] back inside, so there is no flat top."""
    if units > SALES_MAX:
        units = 2 * SALES_MAX - units
    elif units < SALES_MIN:
        units = 2 * SALES_MIN - units
    return min(SALES_MAX, max(SALES_MIN, units))


def _sales(catalog: Catalog, seed: int) -> dict[tuple[str, int], list[int]]:
    sales = {}
    for store in STORES:
        for week in WEEKS:
            rng = _rng(seed, "sales", store, week)
            row = []
            for item in catalog.items:
                units = item.base_sales * STORE_SIZE[store] * (1 + rng.uniform(-0.08, 0.08))
                row.append(_fold(round(units)))
            sales[(store, week)] = row
    return sales


def kitchen_catalog(catalog: Catalog, plants: Plants) -> Catalog:
    """The recipes kitchens really follow, which differ from the card where a plant says so."""
    if plants.kitchen_mayo_qt is None:
        return catalog
    return catalog.with_batch_quantity(
        "chipotle_dressing", "mayonnaise", plants.kitchen_mayo_qt, "qt"
    )


def generate(
    seed: int = DEFAULT_SEED, plants: Plants | None = None, catalog: Catalog | None = None
) -> Dataset:
    """Generate 4 stores x 4 weeks of sales and inventory records."""
    plants = plants or Plants()
    catalog = catalog or load_catalog()
    sales = _sales(catalog, seed)
    kitchen = explode(kitchen_catalog(catalog, plants))
    items_n = len(catalog.items)
    inventory: dict[tuple[str, int, str], Inventory] = {}
    for i, ing in enumerate(catalog.ingredients):
        amplitude = _rng(seed, "amplitude", ing.name).choice(NOISE_AMPLITUDES)
        for store in STORES:
            stock_rng = _rng(seed, "stock", store, ing.name)
            first_use = sum(sales[(store, WEEKS[0])][m] * kitchen[i][m] for m in range(items_n))
            reported_begin = round(first_use * stock_rng.uniform(0.4, 0.8) / ing.ru_per_count, 2)
            true_begin_ru = reported_begin * ing.ru_per_count
            for week in WEEKS:
                theo = sum(sales[(store, week)][m] * kitchen[i][m] for m in range(items_n))
                noise = _rng(seed, "noise", store, week, ing.name).uniform(-amplitude, amplitude)
                use = theo * (1 + noise)
                if (
                    plants.over_portion
                    and store == plants.over_portion_store
                    and ing.name == plants.over_portion_ingredient
                ):
                    jitter = _rng(seed, "portion", store, week).uniform(0.93, 1.07)
                    use *= 1 + plants.over_portion * jitter
                waste = 0.0
                if ing.name in LOGGED_WASTE_RANGE:
                    low, high = LOGGED_WASTE_RANGE[ing.name]
                    waste = round(theo * _rng(seed, "waste", store, week).uniform(low, high), 2)
                    use += waste
                target_end = use * stock_rng.uniform(0.15, 0.4)
                purchases = max(
                    0, math.ceil((use + target_end - true_begin_ru) / ing.ru_per_purchase)
                )
                true_end_ru = true_begin_ru + purchases * ing.ru_per_purchase - use
                reported_end = round(true_end_ru / ing.ru_per_count, 2)
                if (
                    plants.miscount_cases
                    and store == plants.miscount_store
                    and ing.name == plants.miscount_ingredient
                    and week == plants.miscount_week
                ):
                    overstated = plants.miscount_cases * ing.ru_per_purchase / ing.ru_per_count
                    reported_end = round(reported_end + overstated, 2)
                case_cost = ing.case_cost
                if ing.name == plants.price_rise_ingredient and week >= plants.price_rise_week:
                    case_cost = round(case_cost * (1 + plants.price_rise), 2)
                inventory[(store, week, ing.name)] = Inventory(
                    begin=reported_begin,
                    purchases=float(purchases),
                    end=reported_end,
                    waste=waste,
                    case_cost=case_cost,
                )
                # The shelf holds the true stock; the next count sheet starts from what was written.
                true_begin_ru = true_end_ru
                reported_begin = reported_end
    return Dataset(catalog=catalog, sales=sales, inventory=inventory)
