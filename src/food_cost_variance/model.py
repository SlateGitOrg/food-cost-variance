"""Recipe catalog: ingredients, sub-recipes and menu items, with unit checks at load time."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from food_cost_variance import units
from food_cost_variance.units import Bridge, UnitError

PACKAGED_CATALOG = Path(__file__).with_name("catalog.yaml")


@dataclass(frozen=True)
class Ingredient:
    """One purchasable ingredient and its unit graph.

    ``ru_per_purchase`` and ``ru_per_count`` are recipe units in one purchase pack and in one
    count unit; they are computed through the unit graph when the catalog loads.
    """

    name: str
    group: str
    recipe_unit: str
    pack_qty: float
    pack_unit: str
    case_cost: float
    count_unit: str
    trim_yield: float
    bridge: Bridge
    ru_per_purchase: float
    ru_per_count: float

    @property
    def dimension(self) -> units.Dim:
        return units.dimension(self.recipe_unit)


@dataclass(frozen=True)
class SubRecipe:
    """A batch recipe. ``batch`` is ingredient -> EP quantity in the ingredient's recipe unit."""

    name: str
    output_qty: float
    output_unit: str
    batch: dict[str, float]


@dataclass(frozen=True)
class MenuItem:
    """A menu item: ``direct`` in ingredient recipe units, ``subs`` in sub-recipe output units."""

    name: str
    price: float
    base_sales: int
    direct: dict[str, float]
    subs: dict[str, float]


@dataclass(frozen=True)
class Catalog:
    ingredients: tuple[Ingredient, ...]
    subrecipes: tuple[SubRecipe, ...]
    items: tuple[MenuItem, ...]
    _ing_index: dict[str, int] = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        self._ing_index.update({ing.name: i for i, ing in enumerate(self.ingredients)})

    def ingredient_index(self, name: str) -> int:
        return self._ing_index[name]

    def ingredient(self, name: str) -> Ingredient:
        return self.ingredients[self._ing_index[name]]

    def with_batch_quantity(
        self, subrecipe: str, ingredient: str, qty: float, unit: str
    ) -> Catalog:
        """Return a copy of the catalog with one batch line rewritten (for example a card fix)."""
        ing = self.ingredient(ingredient)
        new_qty = units.convert(qty, unit, ing.recipe_unit, ing.bridge)
        subs = []
        for sub in self.subrecipes:
            if sub.name == subrecipe:
                if ingredient not in sub.batch:
                    raise KeyError(f"{ingredient} is not a line of {subrecipe}")
                sub = replace(sub, batch={**sub.batch, ingredient: new_qty})
            subs.append(sub)
        return Catalog(self.ingredients, tuple(subs), self.items)


def _bridge(raw: dict[str, Any] | None) -> Bridge:
    raw = raw or {}
    return Bridge(density_g_ml=raw.get("density_g_ml"), piece_oz=raw.get("piece_oz"))


def _load_ingredient(raw: dict[str, Any]) -> Ingredient:
    name = raw["name"]
    bridge = _bridge(raw.get("bridge"))
    recipe_unit = raw["recipe_unit"]
    pack = raw["pack"]
    count_unit = raw["count_unit"]
    try:
        ru_per_purchase = units.convert(pack["qty"], pack["unit"], recipe_unit, bridge)
        if count_unit == "case":
            ru_per_count = ru_per_purchase
        else:
            ru_per_count = units.convert(1.0, count_unit, recipe_unit, bridge)
    except UnitError as exc:
        raise UnitError(f"ingredient {name}: {exc}") from exc
    trim = float(raw["trim_yield"])
    if not 0 < trim <= 1:
        raise ValueError(f"ingredient {name}: trim_yield must be in (0, 1], got {trim}")
    return Ingredient(
        name=name,
        group=raw["group"],
        recipe_unit=recipe_unit,
        pack_qty=float(pack["qty"]),
        pack_unit=pack["unit"],
        case_cost=float(raw["case_cost"]),
        count_unit=count_unit,
        trim_yield=trim,
        bridge=bridge,
        ru_per_purchase=ru_per_purchase,
        ru_per_count=ru_per_count,
    )


def _ingredient_lines(
    owner: str, lines: list[dict[str, Any]], by_name: dict[str, Ingredient]
) -> dict[str, float]:
    out: dict[str, float] = {}
    for line in lines:
        ing = by_name.get(line["ingredient"])
        if ing is None:
            raise ValueError(f"{owner}: unknown ingredient {line['ingredient']!r}")
        if ing.name in out:
            raise ValueError(f"{owner}: ingredient {ing.name} listed twice")
        try:
            out[ing.name] = units.convert(line["qty"], line["unit"], ing.recipe_unit, ing.bridge)
        except UnitError as exc:
            raise UnitError(f"{owner}, ingredient {ing.name}: {exc}") from exc
    return out


def parse_catalog(raw: dict[str, Any]) -> Catalog:
    """Build a catalog from parsed YAML, raising ``UnitError`` on any unbridged conversion."""
    ingredients = tuple(_load_ingredient(r) for r in raw["ingredients"])
    by_name = {ing.name: ing for ing in ingredients}
    if len(by_name) != len(ingredients):
        raise ValueError("duplicate ingredient names")
    subrecipes = tuple(
        SubRecipe(
            name=r["name"],
            output_qty=float(r["output"]["qty"]),
            output_unit=r["output"]["unit"],
            batch=_ingredient_lines(f"sub-recipe {r['name']}", r["lines"], by_name),
        )
        for r in raw["subrecipes"]
    )
    sub_by_name = {s.name: s for s in subrecipes}
    items = []
    for r in raw["items"]:
        subs: dict[str, float] = {}
        for line in r.get("subs", []):
            sub = sub_by_name.get(line["subrecipe"])
            if sub is None:
                raise ValueError(f"item {r['name']}: unknown sub-recipe {line['subrecipe']!r}")
            try:
                subs[sub.name] = units.convert(line["qty"], line["unit"], sub.output_unit)
            except UnitError as exc:
                raise UnitError(f"item {r['name']}, sub-recipe {sub.name}: {exc}") from exc
        items.append(
            MenuItem(
                name=r["name"],
                price=float(r["price"]),
                base_sales=int(r["base_sales"]),
                direct=_ingredient_lines(f"item {r['name']}", r.get("direct", []), by_name),
                subs=subs,
            )
        )
    return Catalog(ingredients, subrecipes, tuple(items))


def load_catalog(path: Path | str = PACKAGED_CATALOG) -> Catalog:
    """Load a catalog YAML file."""
    with open(path, encoding="utf-8") as handle:
        return parse_catalog(yaml.safe_load(handle))
