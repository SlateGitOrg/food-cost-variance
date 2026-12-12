"""Unit graph with dimension checks.

Three dimensions are modelled: mass (base unit ounce), volume (base unit fluid ounce) and count
(base unit each). Converting inside a dimension is a ratio of base factors. Converting across
dimensions is only possible through a declared density (mass <-> volume) or piece weight
(count <-> mass); anything else raises ``UnitError``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class UnitError(ValueError):
    """A unit is unknown or a conversion has no declared bridge."""


class Dim(Enum):
    MASS = "mass"
    VOLUME = "volume"
    COUNT = "count"


GRAMS_PER_OZ = 28.349523125
ML_PER_FLOZ = 29.5735295625
# Ounces of mass in one fluid ounce of a liquid whose density is 1 g/mL.
OZ_PER_FLOZ_AT_UNIT_DENSITY = ML_PER_FLOZ / GRAMS_PER_OZ

UNITS: dict[str, tuple[Dim, float]] = {
    "oz": (Dim.MASS, 1.0),
    "lb": (Dim.MASS, 16.0),
    "g": (Dim.MASS, 1.0 / GRAMS_PER_OZ),
    "kg": (Dim.MASS, 1000.0 / GRAMS_PER_OZ),
    "floz": (Dim.VOLUME, 1.0),
    "tsp": (Dim.VOLUME, 1.0 / 6.0),
    "tbsp": (Dim.VOLUME, 0.5),
    "cup": (Dim.VOLUME, 8.0),
    "pt": (Dim.VOLUME, 16.0),
    "qt": (Dim.VOLUME, 32.0),
    "gal": (Dim.VOLUME, 128.0),
    "ml": (Dim.VOLUME, 1.0 / ML_PER_FLOZ),
    "l": (Dim.VOLUME, 1000.0 / ML_PER_FLOZ),
    "each": (Dim.COUNT, 1.0),
    "dozen": (Dim.COUNT, 12.0),
}


def dimension(unit: str) -> Dim:
    """Return the dimension of ``unit``."""
    try:
        return UNITS[unit][0]
    except KeyError:
        raise UnitError(f"unknown unit {unit!r}") from None


def _base_factor(unit: str) -> float:
    dimension(unit)
    return UNITS[unit][1]


@dataclass(frozen=True)
class Bridge:
    """Declared cross-dimension conversions for one ingredient.

    ``density_g_ml`` bridges mass and volume. ``piece_oz`` is the mass in ounces of one counted
    piece and bridges count and mass.
    """

    density_g_ml: float | None = None
    piece_oz: float | None = None

    def __post_init__(self) -> None:
        for name, value in (("density_g_ml", self.density_g_ml), ("piece_oz", self.piece_oz)):
            if value is not None and value <= 0:
                raise UnitError(f"{name} must be positive, got {value}")


NO_BRIDGE = Bridge()


def _to_mass_oz(value_base: float, dim: Dim, bridge: Bridge, src: str, dst: str) -> float:
    if dim is Dim.MASS:
        return value_base
    if dim is Dim.VOLUME:
        if bridge.density_g_ml is None:
            raise UnitError(f"cannot convert {src} to {dst}: no density declared")
        return value_base * bridge.density_g_ml * OZ_PER_FLOZ_AT_UNIT_DENSITY
    if bridge.piece_oz is None:
        raise UnitError(f"cannot convert {src} to {dst}: no piece weight declared")
    return value_base * bridge.piece_oz


def _from_mass_oz(mass_oz: float, dim: Dim, bridge: Bridge, src: str, dst: str) -> float:
    if dim is Dim.MASS:
        return mass_oz
    if dim is Dim.VOLUME:
        if bridge.density_g_ml is None:
            raise UnitError(f"cannot convert {src} to {dst}: no density declared")
        return mass_oz / (bridge.density_g_ml * OZ_PER_FLOZ_AT_UNIT_DENSITY)
    if bridge.piece_oz is None:
        raise UnitError(f"cannot convert {src} to {dst}: no piece weight declared")
    return mass_oz / bridge.piece_oz


def convert(value: float, src: str, dst: str, bridge: Bridge = NO_BRIDGE) -> float:
    """Convert ``value`` from ``src`` to ``dst``, bridging dimensions only when declared."""
    src_dim, dst_dim = dimension(src), dimension(dst)
    base = value * _base_factor(src)
    if src_dim is dst_dim:
        return base / _base_factor(dst)
    mass_oz = _to_mass_oz(base, src_dim, bridge, src, dst)
    return _from_mass_oz(mass_oz, dst_dim, bridge, src, dst) / _base_factor(dst)


def factor(src: str, dst: str, bridge: Bridge = NO_BRIDGE) -> float:
    """Return how many ``dst`` units one ``src`` unit is worth."""
    return convert(1.0, src, dst, bridge)
