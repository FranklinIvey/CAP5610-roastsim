"""Bean and air properties shared by every block (spec: Bean properties)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .io import Bean

# Bustos-Vanegas 2025, Table 1: measured single-bean geometry. A real bean has
# more surface than the sphere of the same volume; keep that ratio as beans
# vary in size.
_REF_VOLUME = 143.6  # mm³
_REF_AREA = 163.0  # mm²
AREA_RATIO = _REF_AREA / (math.pi * (6 * _REF_VOLUME / math.pi) ** (2 / 3))  # ≈ 1.23


@dataclass(frozen=True)
class Geometry:
    volume: float  # m³
    area: float  # m², measured-shape surface
    radius: float  # m, sphere of equal volume
    d_p: float  # equivalent diameter, mm (drying correlation uses mm)
    char_length: float  # V/A, m
    dry_mass: float  # kg dry matter per bean


def geometry(bean: Bean) -> Geometry:
    """Fixed at the green bean's size; swelling is not modeled."""
    v = bean.volume * 1e-9
    d_p = (6 * bean.volume / math.pi) ** (1 / 3)
    area = AREA_RATIO * math.pi * (d_p * 1e-3) ** 2
    return Geometry(
        volume=v,
        area=area,
        radius=d_p * 1e-3 / 2,
        d_p=d_p,
        char_length=v / area,
        dry_mass=bean.density * v / (1 + bean.moisture),
    )


def specific_heat(T, X):
    """C_B, J per kg dry matter per K (Schwartzberg). T in °C, X dry basis."""
    return (1.099 + 0.0070 * T + 5.0 * X) * 1e3


def air_conductivity(T):
    """W/(m·K), Sutherland form; T in °C."""
    Tk = T + 273.15
    return 0.0241 * (Tk / 273.15) ** 1.5 * (273.15 + 194.0) / (Tk + 194.0)


def air_kinematic_viscosity(T):
    """m²/s at 1 atm; T in °C."""
    Tk = T + 273.15
    mu = 1.716e-5 * (Tk / 273.15) ** 1.5 * (273.15 + 110.4) / (Tk + 110.4)
    rho = 101325.0 / (287.05 * Tk)
    return mu / rho


AIR_PRANDTL = 0.70
