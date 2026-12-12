from __future__ import annotations

from pathlib import Path

import pytest

from food_cost_variance.dataset import STORES, WEEKS, load_dataset, write_dataset
from food_cost_variance.generate import Plants, generate
from food_cost_variance.reference import compute


def test_shape(dataset):
    assert len(dataset.catalog.ingredients) == 24
    assert len(dataset.catalog.items) == 16
    assert len(dataset.sales) == 16
    assert len(dataset.inventory) == 4 * 4 * 24


def test_same_seed_is_identical_and_other_seeds_differ():
    assert generate(7).sales == generate(7).sales
    assert generate(7).inventory == generate(7).inventory
    assert generate(7).sales != generate(8).sales


def test_sales_stay_inside_the_stated_range(dataset):
    values = [u for row in dataset.sales.values() for u in row]
    assert 300 <= min(values) and max(values) <= 2000
    assert all(isinstance(u, int) for u in values)


def test_usage_noise_is_within_three_percent_for_unplanted_ingredients(dataset, reference):
    for ingredient in ("cheddar_shredded", "black_beans", "steak_flank", "lime"):
        for store in STORES:
            for week in WEEKS:
                r = reference.row(store, week, ingredient)
                # 3% noise plus a count rounded to two decimals.
                assert abs(reference.variance_pct[r]) < 0.035, (ingredient, store, week)


def test_avocado_price_rises_eighteen_percent_from_week_three(dataset):
    base = dataset.catalog.ingredient("avocado").case_cost
    costs = [dataset.inventory[("S1", w, "avocado")].case_cost for w in WEEKS]
    assert costs[:2] == [base, base]
    assert costs[2] == costs[3] == pytest.approx(base * 1.18, abs=0.01)
    assert (
        dataset.inventory[("S1", 3, "cheddar_shredded")].case_cost
        == dataset.catalog.ingredient("cheddar_shredded").case_cost
    )


def test_romaine_waste_is_logged_at_every_store_week(dataset, reference):
    for store in STORES:
        for week in WEEKS:
            waste = dataset.inventory[(store, week, "romaine")].waste
            theo = reference.theoretical[reference.row(store, week, "romaine")]
            assert 0.06 * theo * 0.99 <= waste <= 0.09 * theo * 1.01
    assert dataset.inventory[("S1", 1, "cheddar_shredded")].waste == 0


def test_miscount_is_carried_into_the_next_beginning_count(dataset):
    end_w2 = dataset.inventory[("S2", 2, "avocado")].end
    begin_w3 = dataset.inventory[("S2", 3, "avocado")].begin
    assert begin_w3 == end_w2
    clean = generate(plants=Plants(miscount_cases=0))
    assert end_w2 - clean.inventory[("S2", 2, "avocado")].end == pytest.approx(2.0, abs=0.01)


def test_switching_a_plant_off_leaves_other_numbers_alone():
    full = generate()
    no_portion = generate(plants=Plants(over_portion=0))
    assert full.sales == no_portion.sales
    assert (
        full.inventory[("S1", 2, "cheddar_shredded")]
        == no_portion.inventory[("S1", 2, "cheddar_shredded")]
    )
    assert (
        full.inventory[("S3", 2, "chicken_breast")]
        != no_portion.inventory[("S3", 2, "chicken_breast")]
    )


def test_stock_never_goes_negative(dataset):
    assert all(rec.end >= 0 and rec.begin >= 0 for rec in dataset.inventory.values())


def test_csv_round_trip(dataset, tmp_path):
    write_dataset(tmp_path, dataset)
    loaded = load_dataset(tmp_path)
    assert loaded.sales == dataset.sales
    assert loaded.inventory == dataset.inventory
    ref_a, ref_b = compute(dataset), compute(loaded)
    assert ref_a.theoretical == ref_b.theoretical


def test_load_rejects_incomplete_data(dataset, tmp_path):
    write_dataset(tmp_path, dataset)
    lines = (tmp_path / "inventory.csv").read_text().splitlines()
    (tmp_path / "inventory.csv").write_text("\n".join(lines[:-3]) + "\n")
    with pytest.raises(ValueError, match="4 stores x 4 weeks"):
        load_dataset(tmp_path)


def test_committed_data_directory_matches_the_default_seed(dataset):
    from pathlib import Path

    committed = load_dataset(Path(__file__).resolve().parents[1] / "data")
    assert committed.sales == dataset.sales
    assert committed.inventory == dataset.inventory


def test_packaged_catalog_is_identical_to_the_committed_one():
    root = Path(__file__).resolve().parents[1]
    assert (root / "data" / "catalog.yaml").read_bytes() == (
        root / "src" / "food_cost_variance" / "catalog.yaml"
    ).read_bytes()


def test_draws_outside_the_range_are_folded_back_not_clipped(dataset):
    from food_cost_variance.generate import SALES_MAX, SALES_MIN, _fold

    assert _fold(2040) == SALES_MAX - 40
    assert _fold(250) == SALES_MIN + 50
    assert _fold(1500) == 1500
    values = [u for row in dataset.sales.values() for u in row]
    assert values.count(SALES_MAX) <= 1 and values.count(SALES_MIN) <= 1
