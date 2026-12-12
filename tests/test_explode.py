from __future__ import annotations

import pytest

from food_cost_variance import explode
from food_cost_variance.model import load_catalog, parse_catalog
from food_cost_variance.units import UnitError


def _ingredient(name, recipe_unit="oz", pack=(40, "lb"), trim=1.0, **extra):
    return {
        "name": name,
        "group": "test",
        "recipe_unit": recipe_unit,
        "pack": {"qty": pack[0], "unit": pack[1]},
        "case_cost": 50.0,
        "count_unit": "case",
        "trim_yield": trim,
        **extra,
    }


def _bowl_catalog(extra_ingredients=(), item_direct=(), item_subs=None):
    return parse_catalog(
        {
            "ingredients": [_ingredient("chicken"), *extra_ingredients],
            "subrecipes": [
                {
                    "name": "grilled_chicken",
                    "output": {"qty": 7.2, "unit": "lb"},
                    "lines": [{"ingredient": "chicken", "qty": 10, "unit": "lb"}],
                }
            ],
            "items": [
                {
                    "name": "bowl",
                    "price": 10,
                    "base_sales": 500,
                    "direct": list(item_direct),
                    "subs": item_subs
                    if item_subs is not None
                    else [{"subrecipe": "grilled_chicken", "qty": 5, "unit": "oz"}],
                }
            ],
        }
    )


def test_cooked_portion_needs_more_raw_chicken():
    catalog = _bowl_catalog()
    raw_per_bowl = explode.explode(catalog)[0][0]
    # 10 lb raw -> 7.2 lb cooked is a 72% yield: 5 oz cooked needs 5 / 0.72 oz raw.
    assert raw_per_bowl == pytest.approx(6.944, abs=1e-3)
    assert raw_per_bowl > 5.0


def test_one_hundred_bowls_use_a_case_and_a_bit():
    catalog = _bowl_catalog()
    cases = 100 * explode.explode(catalog)[0][0] / catalog.ingredient("chicken").ru_per_purchase
    assert catalog.ingredient("chicken").ru_per_purchase == 640.0
    assert cases == pytest.approx(1.085, abs=1e-3)


def test_trim_yield_divides_edible_portion():
    catalog = _bowl_catalog(
        extra_ingredients=[_ingredient("avocado", trim=0.65)],
        item_direct=[{"ingredient": "avocado", "qty": 2, "unit": "oz"}],
    )
    assert explode.explode(catalog)[1][0] == pytest.approx(2 / 0.65)


def test_sub_use_is_converted_to_sub_output_units():
    catalog = _bowl_catalog(
        item_subs=[{"subrecipe": "grilled_chicken", "qty": 0.5, "unit": "lb"}],
    )
    # 0.5 lb cooked at 10 / 7.2 raw per cooked lb.
    assert explode.explode(catalog)[0][0] == pytest.approx(0.5 * 10 / 7.2 * 16)


def test_per_unit_matrix_is_batch_over_output():
    catalog = _bowl_catalog()
    assert explode.per_unit_matrix(catalog) == [[pytest.approx(160 / 7.2)]]
    assert explode.sub_use_matrix(catalog) == [[pytest.approx(5 / 16)]]


def test_plate_cost_uses_unit_costs():
    catalog = _bowl_catalog()
    cost_per_oz = 50.0 / 640.0
    assert explode.plate_costs(catalog, [cost_per_oz])[0] == pytest.approx(
        6.9444 * cost_per_oz, abs=1e-4
    )


def test_sub_recipe_used_in_wrong_dimension_fails_at_load():
    with pytest.raises(UnitError, match="sub-recipe grilled_chicken"):
        _bowl_catalog(item_subs=[{"subrecipe": "grilled_chicken", "qty": 2, "unit": "floz"}])


def test_ingredient_line_across_dimensions_needs_a_density():
    with pytest.raises(UnitError, match="ingredient chicken"):
        _bowl_catalog(item_direct=[{"ingredient": "chicken", "qty": 2, "unit": "cup"}])
    with_density = parse_catalog(
        {
            "ingredients": [_ingredient("oil", recipe_unit="floz", bridge={"density_g_ml": 0.92})],
            "subrecipes": [],
            "items": [
                {
                    "name": "dressed",
                    "price": 1,
                    "base_sales": 400,
                    "direct": [{"ingredient": "oil", "qty": 1, "unit": "oz"}],
                }
            ],
        }
    )
    assert with_density.items[0].direct["oil"] == pytest.approx(1 / (0.92 * 1.0431), rel=1e-3)


def test_packaged_catalog_loads_with_expected_shape():
    catalog = load_catalog()
    assert (len(catalog.ingredients), len(catalog.items), len(catalog.subrecipes)) == (24, 16, 5)
    avocado = catalog.ingredient("avocado")
    assert avocado.trim_yield == 0.65
    assert avocado.ru_per_purchase == 48 * 7.0
    costs = [ing.case_cost for ing in catalog.ingredients]
    assert 18 <= min(costs) and max(costs) <= 160


def test_card_correction_changes_only_the_named_line():
    catalog = load_catalog()
    fixed = catalog.with_batch_quantity("chipotle_dressing", "mayonnaise", 2.5, "qt")
    dressing = {s.name: s for s in catalog.subrecipes}["chipotle_dressing"]
    dressing_fixed = {s.name: s for s in fixed.subrecipes}["chipotle_dressing"]
    assert dressing.batch["mayonnaise"] == 64.0
    assert dressing_fixed.batch["mayonnaise"] == 80.0
    assert dressing.batch["sour_cream"] == dressing_fixed.batch["sour_cream"]
    with pytest.raises(KeyError):
        catalog.with_batch_quantity("salsa", "mayonnaise", 1, "qt")
