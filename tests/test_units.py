from __future__ import annotations

import pytest

from food_cost_variance import units
from food_cost_variance.units import Bridge, Dim, UnitError


def test_same_dimension_factors():
    assert units.convert(1, "lb", "oz") == 16
    assert units.convert(1, "gal", "qt") == 4
    assert units.convert(2, "qt", "floz") == 64
    assert units.convert(1, "dozen", "each") == 12


def test_dimensions_are_declared():
    assert units.dimension("lb") is Dim.MASS
    assert units.dimension("cup") is Dim.VOLUME
    assert units.dimension("each") is Dim.COUNT


def test_unknown_unit_raises():
    with pytest.raises(UnitError, match="unknown unit"):
        units.convert(1, "bushel", "oz")


def test_cups_to_pounds_without_density_raises():
    with pytest.raises(UnitError, match="no density"):
        units.convert(2, "cup", "lb")
    with pytest.raises(UnitError, match="no density"):
        units.convert(2, "lb", "cup")


def test_cups_to_pounds_with_density_round_trips():
    bridge = Bridge(density_g_ml=0.95)
    pounds = units.convert(3.0, "cup", "lb", bridge)
    # 3 cups = 709.76 mL, at 0.95 g/mL that is 674.27 g = 1.4866 lb.
    assert pounds == pytest.approx(1.4865, abs=1e-3)
    assert units.convert(pounds, "lb", "cup", bridge) == pytest.approx(3.0, abs=1e-9)


def test_count_to_mass_needs_a_piece_weight():
    with pytest.raises(UnitError, match="no piece weight"):
        units.convert(4, "each", "oz")
    assert units.convert(4, "each", "oz", Bridge(piece_oz=7.0)) == 28.0
    assert units.convert(28, "oz", "each", Bridge(piece_oz=7.0)) == pytest.approx(4.0, abs=1e-12)


def test_count_to_volume_needs_both_bridges():
    with pytest.raises(UnitError):
        units.convert(1, "each", "cup", Bridge(piece_oz=7.0))
    with pytest.raises(UnitError):
        units.convert(1, "each", "cup", Bridge(density_g_ml=1.0))
    both = Bridge(density_g_ml=1.0, piece_oz=8.0)
    # 8 oz of water is 7.67 floz, 0.959 cup.
    assert units.convert(1, "each", "cup", both) == pytest.approx(0.959, abs=1e-3)


def test_bridge_rejects_non_positive_values():
    with pytest.raises(UnitError):
        Bridge(density_g_ml=0)
    with pytest.raises(UnitError):
        Bridge(piece_oz=-1)


def test_metric_units():
    assert units.convert(1000, "g", "kg") == pytest.approx(1.0)
    assert units.convert(1, "l", "ml") == pytest.approx(1000.0)
    assert units.convert(1, "lb", "g") == pytest.approx(453.59237, rel=1e-9)
