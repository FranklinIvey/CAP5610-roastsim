"""Coffee archetypes: real origin/process types as Gaussians over the coffee's parameters.

A dataset coffee is drawn by picking an archetype, then drawing from its multivariate
normal (mean vector, per-parameter sd, correlation matrix) in a transformed space, then
clipping to physical bounds. Speed factors are Gaussian in log space (×0.8 and ×1.25
equally likely). The parameters are those that change the curve or the color target:

    moisture      green moisture, % wet basis
    log_volume    ln(single-bean volume, mm³); from screen size, V = 143.6 (screen/16)³ mm³
                  (143.6 mm³: Bustos-Vanegas 2025; screen 16 = 6.35 mm, taken as the reference)
    density       intrinsic green density, kg/m³; from bulk density ρ_b (g/L) as 1279 ρ_b / 710
                  (the model's 1279 taken as a ~710 g/L high-grown washed arabica)
    initial_L     ground L* of the green coffee (Anokye-Bempah 2025: 62.4 ± 2.6)
    log_drying    ln(drying-speed factor, Physics.drying_scale)
    log_color     ln(browning-speed factor, Physics.color_scale); with crack by color it also
                  sets the crack temperature (a 0.65 factor cracks ~6 °C hotter)
    crack_L       ground L* at first crack (Physics.first_crack_L; Anokye-Bempah 2025)
    crack_heat    heat the beans absorb as they crack, kJ/kg dry matter (Physics.crack_heat);
                  the same for every type, since the literature disagrees ~10x on its size
                  (ASSUMPTIONS F3): N(12.5, 6.25) clipped to 0-25

Elevation enters through density (higher, cooler farms grow denser beans) and is kept as a
label. Every number here is a rough, sourced estimate, not a measurement of a lot; the
reasoning is in ASSUMPTIONS K1-K3 and LOG 2026-10-28. Sources (trade and research):
bulk densities by origin from roaster/importer tables (Keffa, Mill47, Coffee ad Astra:
Brazil 640-720, Sumatra 650-710, Colombia/Central America 700-760, Ethiopia/Kenya highland
710-780 g/L); moisture from Mutovkina & Bredikhin 2023 (Table 2: Ethiopia washed 9.2,
Brazil natural 8.6, Colombia washed 11.6-11.7, Brazil canephora 11.5 %), the SCA 10-12 %
norm and Indonesian wet-hulled lots at 12-13 %; screen sizes from grading standards
(Kenya AA 17-18, Colombia Supremo 17-18 / Excelso 15-16, Brazil 14-18); sugars (Knopp 2006:
naturals hold more glucose and fructose; robusta ~half arabica's sucrose); decaf roasts
faster, is denser with higher water activity and starts darker (Roast Magazine on ZHAW
work; Swiss Water roasting guide; Sweet Maria's).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import blocks

PARAMS = ("moisture", "log_volume", "density", "initial_L", "log_drying", "log_color", "crack_L", "crack_heat")

REF_VOLUME, REF_SCREEN = 143.6, 16.0  # mm³ at screen 16
REF_DENSITY, REF_BULK = 1279.0, 710.0  # intrinsic kg/m³ at bulk g/L


def screen_volume(screen: float) -> float:
    return REF_VOLUME * (screen / REF_SCREEN) ** 3


def intrinsic_density(bulk: float) -> float:
    return REF_DENSITY * bulk / REF_BULK


# Spread inside one archetype (lot to lot), in the transformed space. Browning speed sd ±25 %
# (ln 1.25 = 0.223; was 0.15 until 2026-10-28): Anokye-Bempah's crack-color spread implies about
# ±34 % across origins and profiles (blocks.COLOR_SCALE_RANGE is ±2 sd), so ±25 % within one type
# keeps types distinct while restoring roughly v0's overall spread (user's choice). Screen sd 0.6 is
# ln-volume sd 3·0.6/16.5 ≈ 0.11; bulk sd 15 g/L is 27 kg/m³; crack color sd as ASSUMPTIONS F2.
WITHIN_SD = dict(moisture=0.6, log_volume=0.11, density=27.0, initial_L=1.2, log_drying=0.12,
                 log_color=0.223, crack_L=1.0, crack_heat=6.25)
# Correlations inside an archetype; all others zero. Wetter lots are denser: Mutovkina 2023
# (Fig. 2) found moisture and density rising together across six origins; 0.5 within is assumed.
WITHIN_CORR = {("moisture", "density"): 0.5}

# Physical bounds after drawing (natural units).
BOUNDS = dict(moisture=(8.0, 14.0), volume=(80.0, 240.0), density=(1100.0, 1420.0), initial_L=(50.0, 66.0),
              drying_scale=(0.6, 1.7), color_scale=blocks.COLOR_SCALE_RANGE, crack_L=(27.2, 32.2),
              crack_heat=blocks.CRACK_HEAT_RANGE)


@dataclass(frozen=True)
class Archetype:
    name: str
    origin: str
    elevation_m: tuple[int, int]  # typical farm elevation, label only
    process: str
    moisture: float  # % wb
    screen: float
    bulk_density: float  # g/L
    initial_L: float
    drying_scale: float = 1.0
    color_scale: float = 1.0
    crack_L: float = blocks.FIRST_CRACK_L
    crack_heat: float = sum(blocks.CRACK_HEAT_RANGE) / 2  # kJ/kg dm
    notes: str = ""

    def mean(self) -> np.ndarray:
        return np.array([self.moisture, np.log(screen_volume(self.screen)), intrinsic_density(self.bulk_density),
                         self.initial_L, np.log(self.drying_scale), np.log(self.color_scale), self.crack_L,
                         self.crack_heat])


ARCHETYPES = (
    Archetype("ethiopia_washed", "Ethiopia (Yirgacheffe, Sidama)", (1800, 2200), "washed", 10.0, 15.0, 745, 62.5,
              notes="small heirloom beans (no standard screen; 15 assumed), highest-grown, densest"),
    Archetype("ethiopia_natural", "Ethiopia (Guji, Harrar)", (1800, 2200), "natural", 10.0, 15.0, 735, 61.0,
              color_scale=1.15, notes="naturals: more glucose/fructose (Knopp 2006), browner green"),
    Archetype("kenya_aa", "Kenya (Nyeri, Kirinyaga) AA", (1600, 1900), "washed", 10.5, 17.5, 740, 62.5,
              notes="large screen 17-18, dense"),
    Archetype("colombia_washed", "Colombia (Huila, Nariño)", (1400, 1900), "washed", 11.3, 16.5, 720, 62.5,
              notes="Supremo/Excelso mix; Mutovkina's washed Colombians 11.6-11.7 % moisture"),
    Archetype("central_america_shb", "Guatemala / Costa Rica SHB", (1200, 1700), "washed", 10.8, 16.5, 715, 62.5,
              notes="strictly hard bean, mid-high elevation"),
    Archetype("brazil_natural", "Brazil (Sul de Minas, Cerrado)", (800, 1200), "natural", 10.0, 16.0, 670, 61.0,
              color_scale=1.15, notes="low-grown, softest arabica; natural"),
    Archetype("sumatra_wet_hulled", "Indonesia (Sumatra, Aceh)", (1100, 1500), "wet-hulled", 12.5, 17.0, 680, 60.0,
              notes="wet-hulled lots dried to 12-13 %; dark bluish-green beans; low density"),
    Archetype("robusta", "Vietnam / Uganda robusta", (300, 900), "natural/washed", 11.8, 15.5, 690, 61.0,
              color_scale=0.65, notes="~half arabica's sucrose; cracks ~6 °C hotter (roaster guides); "
                                      "density sources conflict, mid value"),
    Archetype("decaf_swiss_water", "Decaf (Swiss Water, Colombian base)", (1400, 1900), "decaffeinated", 10.5,
              16.5, 735, 55.0, drying_scale=1.15, color_scale=1.35,
              notes="roasts faster, denser, higher water activity, darker green (ZHAW via Roast Magazine)"),
)
BY_NAME = {a.name: a for a in ARCHETYPES}


def within_cov() -> np.ndarray:
    sd = np.array([WITHIN_SD[p] for p in PARAMS])
    corr = np.eye(len(PARAMS))
    for (a, b), r in WITHIN_CORR.items():
        i, j = PARAMS.index(a), PARAMS.index(b)
        corr[i, j] = corr[j, i] = r
    return corr * np.outer(sd, sd)


_CHOL = np.linalg.cholesky(within_cov())


@dataclass(frozen=True)
class Coffee:
    archetype: str
    moisture_wb: float  # %
    volume: float  # mm³
    density: float  # kg/m³
    initial_L: float
    drying_scale: float
    color_scale: float
    crack_L: float
    crack_heat: float  # kJ/kg dm

    @property
    def moisture_db(self) -> float:
        w = self.moisture_wb / 100
        return w / (1 - w)


def sample_coffee(rng, archetype: Archetype | str | None = None) -> Coffee:
    """One coffee: an archetype (uniform if None), then its Gaussian, clipped to BOUNDS."""
    if archetype is None:
        archetype = ARCHETYPES[int(rng.integers(len(ARCHETYPES)))]
    elif isinstance(archetype, str):
        archetype = BY_NAME[archetype]
    x = archetype.mean() + _CHOL @ rng.standard_normal(len(PARAMS))
    v = dict(zip(PARAMS, x))

    def clip(val, name):
        lo, hi = BOUNDS[name]
        return float(min(max(val, lo), hi))

    return Coffee(
        archetype=archetype.name,
        moisture_wb=clip(v["moisture"], "moisture"),
        volume=clip(np.exp(v["log_volume"]), "volume"),
        density=clip(v["density"], "density"),
        initial_L=clip(v["initial_L"], "initial_L"),
        drying_scale=clip(np.exp(v["log_drying"]), "drying_scale"),
        color_scale=clip(np.exp(v["log_color"]), "color_scale"),
        crack_L=clip(v["crack_L"], "crack_L"),
        crack_heat=clip(v["crack_heat"], "crack_heat"),
    )
