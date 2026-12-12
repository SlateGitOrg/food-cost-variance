"""Yield-aware recipe explosion.

For ingredient i and menu item m, the as-purchased quantity per item sold is

    (direct EP[i, m] + sum over sub-recipes s of use[m, s] * batch EP[i, s] / batch output[s])
    / trim yield[i]

Cooking yield lives inside the sub-recipe (the batch output is the cooked weight), trim yield
lives on the ingredient. Dividing by a yield below 1 raises the quantity, which is the point:
a 5 oz cooked portion at 72% yield needs 6.94 oz raw.
"""

from __future__ import annotations

from food_cost_variance.model import Catalog


def per_unit_matrix(catalog: Catalog) -> list[list[float]]:
    """Ingredient quantity per sub-recipe output unit: rows ingredients, cols sub-recipes."""
    return [
        [sub.batch.get(ing.name, 0.0) / sub.output_qty for sub in catalog.subrecipes]
        for ing in catalog.ingredients
    ]


def sub_use_matrix(catalog: Catalog) -> list[list[float]]:
    """Sub-recipe use per item sold: rows items, cols sub-recipes (in sub output units)."""
    return [[item.subs.get(sub.name, 0.0) for sub in catalog.subrecipes] for item in catalog.items]


def explode(catalog: Catalog) -> list[list[float]]:
    """As-purchased quantity per item sold in recipe units: rows ingredients, cols items."""
    per_unit = per_unit_matrix(catalog)
    use = sub_use_matrix(catalog)
    matrix = []
    for i, ing in enumerate(catalog.ingredients):
        row = []
        for m, item in enumerate(catalog.items):
            via_subs = sum(u * p for u, p in zip(use[m], per_unit[i], strict=True))
            row.append((item.direct.get(ing.name, 0.0) + via_subs) / ing.trim_yield)
        matrix.append(row)
    return matrix


def plate_costs(catalog: Catalog, unit_costs: list[float]) -> list[float]:
    """Theoretical plate cost per item given a cost per recipe unit for each ingredient."""
    matrix = explode(catalog)
    return [
        sum(matrix[i][m] * unit_costs[i] for i in range(len(catalog.ingredients)))
        for m in range(len(catalog.items))
    ]
