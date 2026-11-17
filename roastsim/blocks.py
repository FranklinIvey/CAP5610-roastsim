"""Physics blocks 1, 3, 4 and 5 as plain functions of the local state.

Blocks 2 (bean heat balance) and 6 (probe) are the model's ODEs and live in
the version modules. Units: SI unless noted; temperatures in °C.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import brentq

from .io import ColorModel, Physics
from .properties import AIR_PRANDTL, air_conductivity, air_kinematic_viscosity

# --- Block 1: heat into the bean surface --------------------------------------
#
# Batch (default). Schwartzberg 2005 (AIChE annual meeting, paper 600b), Eqs. 3-4:
# the bean pile receives what the gas gives up, G·Cg·E·(T_gi - T_b), with heat
# transfer efficiency E = (T_gi - T_go)/(T_gi - T_b). Taking ET as the gas leaving
# the pile (T_go), the same heat is G·Cg·E/(1-E)·(ET - T_b).

GAS_CP = 1310.0  # J/(kg·K), mean roaster-gas heat capacity in rotating drums (Schwartzberg 2005)
# Both batch-rotary-drum rows of Schwartzberg 2005 Table 1 give SGR / roast time = 1/600 s and
# 0.7/420 s, i.e. 0.1 kg gas per kg green beans per minute. E is anchored at this flow.
REFERENCE_GAS_FLOW = 0.10  # kg gas / (kg green · min)
# Regular roasts use G/R = 0.9-3.3 kg gas per kg beans (Schwartzberg, undated); over a 600 s
# roast that is 0.09-0.33 kg/(kg·min).
# The default roaster is a gas-heated shop drum: inlet ET 200-280 °C (Method.charge_bounds) needs
# high flow. Genio 6: 0.705 measured hot (Vosloo 2017). Industrial drums run ~0.1 with 455 °C+
# inlet gas (Schwartzberg Fig. 2, Mahlman, Stefanucci); a different roaster class.
GAS_FLOW_RANGE = (0.3, 0.75)  # kg gas / (kg green · min), shop drum
INDUSTRIAL_GAS_FLOW_RANGE = (0.09, 0.33)
# Drum efficiency at the reference flow, per roaster. 0.72: Schwartzberg 2005's drum estimate,
# derived from Mahlman's roaster at 0.1 kg/(kg·min). 0.975: what Schwartzberg's Fig. 2 roaster
# needs, with U independent of flow, to fit the first 180 s (validation/schwartzberg_fig2.py:
# g ≈ 0.29, E = 0.72 there). Two roasters, so a range to sample, not a distribution.
BED_EFFICIENCY_RANGE = (0.72, 0.975)
# U ∝ G^a. Industrial drums (0.1, 0.72), Schwartzberg Fig. 2 (0.29, ≈0.72) and the Genio 6
# (0.705, 0.82) keep E high over a 7x range of flow, i.e. a near 1; Schwartzberg's E-vs-G slide
# implies 0.4-0.7; his text says drum U barely depends on flow (a ≈ 0). Sample 0.4-1.0.
FLOW_EXPONENT_RANGE = (0.4, 1.0)


def bed_efficiency(gas_flow, physics: Physics):
    """E = 1 - exp(-U·A/(G·Cg)) (Schwartzberg 2005, Eq. 3), anchored at physics.bed_efficiency
    for the reference flow, with U ∝ G^a so NTU ∝ G^(a-1)."""
    ntu_ref = -np.log(1.0 - physics.bed_efficiency)
    ntu = ntu_ref * (gas_flow / REFERENCE_GAS_FLOW) ** (physics.flow_exponent - 1.0)
    return 1.0 - np.exp(-ntu)


def exit_gas_temp(T_bean, T_inlet, E, bed_share=1.0):
    """Exhaust gas, °C: a mix of gas that passed through the bean pile, T_go = T_b + (1 - E)(T_gi - T_b)
    (Schwartzberg 2005), with share bed_share, and gas that bypassed it at the inlet temperature."""
    return T_inlet - bed_share * E * (T_inlet - T_bean)


def first_order_lag(t, x, x0, K):
    """A probe's reading of signal x(t): dy/dt = K (x - y), y(t0) = x0. Exact for x linear between samples."""
    t, x = np.asarray(t, dtype=float), np.asarray(x, dtype=float)
    y = np.empty_like(x)
    y[0] = x0
    dt = np.diff(t)
    a = np.exp(-K * dt)
    lag = np.diff(x) / dt / K  # slope / K: how far a probe trails a steady ramp
    for k in range(1, len(x)):
        y[k] = x[k] - lag[k - 1] + (y[k - 1] - x[k - 1] + lag[k - 1]) * a[k - 1]
    return y


def batch_heat_coeff(gas_flow, moisture0, physics: Physics):
    """Heat into the beans per kg dry matter per K of (ET - T_s), W/(kg·K).

    gas_flow is per kg green beans per minute; the bed's dry matter is green / (1 + X0).
    ET as inlet gas: G·Cg·E. ET as outlet gas: G·Cg·E/(1-E), since T_go - T_b = (1-E)(T_gi - T_b).
    With a drum's flow-independent U, the outlet form falls slowly as gas flow rises: at a fixed
    outlet temperature, more gas means a cooler inlet.
    """
    g = gas_flow / 60.0 * (1.0 + moisture0)  # kg gas / (kg dry matter · s)
    E = bed_efficiency(gas_flow, physics)
    if physics.et_location == "inlet":
        return g * GAS_CP * E
    return g * GAS_CP * E / (1.0 - E)


# Single bean (validation only).

# Bustos-Vanegas et al. 2025: single bean in a 45 rpm drum, overall h (convection + radiation).
H_TABLE_T = np.array([200.0, 220.0, 240.0, 260.0, 280.0])  # air temperature, °C
H_TABLE_H = np.array([60.20, 72.36, 68.00, 81.62, 102.55])  # W/(m²·K)
ET_MIN, ET_MAX = float(H_TABLE_T[0]), float(H_TABLE_T[-1])
BASELINE_AIR_SPEED = 0.02  # m/s, the Bustos-Vanegas experiments (from Fabbri et al.)


def convective_h(T_a, v, d):
    """Ranz–Marshall convective coefficient, W/(m²·K). d = sphere diameter, m."""
    k_a = air_conductivity(T_a)
    re = v * d / air_kinematic_viscosity(T_a)
    nu = 2.0 + 0.6 * np.sqrt(re) * AIR_PRANDTL ** 0.33
    return nu * k_a / d


def heat_transfer_coeff(T_a, v, d, physics: Physics):
    """Overall h at air temperature T_a and air speed v.

    The table is clamped at its ends; callers must keep T_a inside 200-280 °C
    (the simulator fails a roast that leaves it). The fan only changes the
    convective part, as a difference from the 0.02 m/s baseline.
    """
    h_table = physics.h_scale * np.interp(T_a, H_TABLE_T, H_TABLE_H)
    return h_table + convective_h(T_a, v, d) - convective_h(T_a, BASELINE_AIR_SPEED, d)


def lumped_h(h, char_length, k, eta_A):
    """Al-Shemmeri et al. 2025 internal-gradient correction for a one-temperature bean."""
    return h / (1.0 + eta_A * h * char_length / k)


# --- Block 3: drying ---------------------------------------------------------


# Schwartzberg's form, -dX/dt = A X² / d_p² exp(-B / (T + 273.2)). His constants (A = 4.32e9,
# B = 9889 K; via Bustos-Vanegas 2025, confirmed by Hernández 2007) dry almost nothing below
# ~150 °C. Measured roasts lose water steadily from the start (Vosloo 2017, Genio 6 drum) and
# have lost half of it by ~160 °C (Schwartzberg, undated). Refitted jointly with E and K to
# Vosloo's 4 kg roast (validation/vosloo_genio6.py): moisture within 0.14 wt%.
DRYING_A = 922.2  # mm² / s
DRYING_B = 2500.0  # K
SCHWARTZBERG_DRYING = (4.32e9, 9889.0)  # original constants, kept for reference and tests
# Checked across coffees (validation/drying_multi_fit.py, Schenker 2000): the same constants
# predict a Costa Rica arabica at 5-14.4 % starting moisture (220 °C fluid bed) to
# 0.2-0.3 g/100 g, and a refit returns A 920, B 2536 K, n 1.9. Coffees still differ:
# a commercial arabica blend dries at 0.75-0.82x the Costa Rica rate (lab and 320 kg Probat).
# Physics.drying_scale carries that; the range's low end is the blend, the high end its mirror
# image (no coffee drying faster than Costa Rica/Vosloo's Brazil has been measured yet).
DRYING_SCALE_RANGE = (0.75, 1.33)


def drying_rate(T, X, d_p_mm, constants=(DRYING_A, DRYING_B)):
    """-dX/dt, 1/s. d_p in mm, T in °C, X dry basis."""
    A, B = constants
    X = np.maximum(X, 0.0)
    return A * X**2 / d_p_mm**2 * np.exp(-B / (T + 273.2))


# --- Block 4: reaction heat ----------------------------------------------------

# Refitted (validation/exotherm_fit.py) to measured exotherms at 1 K/min (Raemy; Raemy &
# Lambelet; in Schwartzberg's slides, slide 17): onset ~140 °C, peak 0.15 kW/kg at 200-207 °C.
# The published constants (A = 116,200 kW/kg, H_a/R = 5500 K, H_et = 232 kJ/kg, switched on
# at 150 °C; Schwartzberg 2002 via Bustos-Vanegas 2025) released the heat at 150-160 °C.
# At roasting rates (~10 K/min) the refit peaks near 245 °C: after first crack.
REACTION_A = 5.729e12  # kW per kg dry matter
REACTION_HA_R = 14686.0  # K
REACTION_H_ET = 327.0  # kJ per kg dry matter


def reaction_rate(T, H_e):
    """Unscaled reaction heat rate, W per kg dry matter, and dH_e/dt in kJ/(kg·s).

    H_e tracks reaction progress at full strength. physics.reaction_scale (s_r)
    scales only the heat the bean receives, so progress (and anything tied to
    H_e/H_et, like roast loss) doesn't vanish at s_r = 0.
    """
    remaining = np.maximum(REACTION_H_ET - H_e, 0.0) / REACTION_H_ET
    q_kw = REACTION_A * np.exp(-REACTION_HA_R / (T + 273.2)) * remaining
    return q_kw * 1e3, q_kw


R_GAS = 8.314  # J/(mol·K)


# --- Organic roast loss (dry matter burned off) -----------------------------------
# ORL = a (I / 100 s)^m,  I = ∫ exp[-E_a/R (1/T - 1/T_ref)] dt,  ORL a fraction of green dry
# matter (Schenker 2000, eq. 2). Fitted to Schenker Figs. 9 and 12 (validation/roast_loss_fit.py):
# 0.5 % RMSE over 260 °C and 220 °C lab roasts at four starting moistures. A high E_a with
# m < 1 says the hottest moments dominate and burn-off slows at a constant temperature (at
# 220 °C it creeps from 5 to 6.6 % between 8 and 14 min). E_a and m trade off; their effect
# together is what the data pins. Plateau and depletion forms fitted worse (LOG.md).
ORL_A = 0.02924
ORL_EA = 367.9  # kJ/mol
ORL_M = 0.232
ORL_T_REF = 200.0  # °C


def organic_loss(t, T, a=None, E_a=None, m=None):
    """ORL history (fraction of green dry matter) along a bean-temperature history (s, °C)."""
    a = ORL_A if a is None else a
    E_a = ORL_EA if E_a is None else E_a
    m = ORL_M if m is None else m
    t, T = np.asarray(t, float), np.asarray(T, float)
    w = np.exp(-E_a * 1e3 / R_GAS * (1.0 / (T + 273.15) - 1.0 / (ORL_T_REF + 273.15)))
    I = np.concatenate([[0.0], np.cumsum(0.5 * (w[1:] + w[:-1]) * np.diff(t))])
    return a * (I / 100.0) ** m


def roast_loss(orl, X0, X):
    """Mass fraction lost, from organic loss and moisture (dry basis) before and after."""
    return 1.0 - (1.0 - orl) * (1.0 + X) / (1.0 + X0)


# --- Block 5: color ------------------------------------------------------------
# Color doesn't feed back into temperature, so the simulator integrates the
# Arrhenius clock  I(t) = ∫ exp[-E_a/R (1/T - 1/T_ref)] dt  instead of L* itself.
# L* then follows in closed form for any k_ref, which makes calibration exact
# and lets a finished roast be recolored without rerunning it.

COLOR_T_REF = 200.0  # °C
FIRST_CRACK_L = 29.7  # Anokye-Bempah et al. 2025
FIRST_CRACK_L_SD = 1.9
# Global k_ref for the default color model, calibrated over reference roasts of different
# speeds so mean L* at first crack is 29.74 (validation/color_two_point.py). Use it to color a
# dataset; calibration.color_k_ref instead pins one roast exactly.
COLOR_K_REF = 7.532e-05
SECOND_CRACK_L = 19.96  # Anokye-Bempah et al. 2025
SECOND_CRACK_L_SD = 1.0
# Second crack starts this far above first crack, same temperature basis: Vosloo 2017
# (Tables 5.2, 5.7) 23-30 °C on the bean probe; commonly quoted 196 and 224 °C differ by 28.
SECOND_CRACK_DELTA = 26.0
# Per-coffee browning speed (Physics.color_scale, a multiplier on k_ref). Anokye-Bempah 2025
# found Ugandan, Indonesian and Salvadoran arabicas, roasted several ways, all near the same
# color at first crack (29.7 ± 1.9, origins and profiles together). The range moves a
# reference roast's L* at first crack to 29.7 ∓ 2 sd (validation/color_scale_range.py).
COLOR_SCALE_RANGE = (0.59, 1.91)  # with the two-point color model; was 0.78-1.28 with the old one


def arrhenius_factor(T, E_a_kj):
    return np.exp(-E_a_kj * 1e3 / R_GAS * (1.0 / (T + 273.15) - 1.0 / (COLOR_T_REF + 273.15)))


def color_activation_energies(model: ColorModel) -> tuple[float, ...]:
    """One clock per activation energy the model uses."""
    if model.switch_L is None:
        return (model.activation_energy,)
    if model.activation_energy_late is None:
        raise ValueError("two-stage color model needs activation_energy_late")
    return (model.activation_energy, model.activation_energy_late)


def _nth_order(L0, k_I, n, floor=0.0):
    """Solution of dL/dt = -k (L - floor)^n after clock-weighted time k·I."""
    D0 = L0 - floor
    if n == 1:
        return floor + D0 * np.exp(-k_I)
    return floor + (D0 ** (1 - n) + (n - 1) * k_I) ** (1 / (1 - n))


def _clock_at_L(L0, L, k_ref, n, floor=0.0):
    """Inverse of _nth_order: clock value at which L0 has darkened to L."""
    D0, D = L0 - floor, L - floor
    if n == 1:
        return np.log(D0 / D) / k_ref
    return (D ** (1 - n) - D0 ** (1 - n)) / ((n - 1) * k_ref)


def lightness(clocks, L0, k_ref, model: ColorModel):
    """L* per shell over time, shape (n_t, n_shells), from clocks (n_t, n_shells, n_clocks).

    The whole history is needed: in the two-stage model, stage 2 starts when
    stage 1 reaches switch_L, at a different time in each shell.
    """
    clocks = np.asarray(clocks, dtype=float)
    I1 = clocks[..., 0]
    L1 = _nth_order(L0, k_ref * I1, model.order, model.floor)
    if model.switch_L is None:
        return L1
    I2 = clocks[..., 1]
    I1_star = _clock_at_L(L0, model.switch_L, k_ref, model.order, model.floor)
    # Clocks never decrease, so stage 2's clock at the switch follows from stage 1's.
    I2_star = np.array([np.interp(I1_star, I1[:, s], I2[:, s]) for s in range(I1.shape[1])])
    L2 = _nth_order(model.switch_L, k_ref * np.maximum(I2 - I2_star, 0.0), model.order, model.floor)
    return np.where(I1 < I1_star, L1, L2)


# First crack as a heat sink. Each bean cracks when its own ground L* reaches a threshold;
# thresholds across the batch ~ N(L_c, CRACK_SPREAD_L), so the cracked fraction is
# F = Phi((L_c - L) / CRACK_SPREAD_L). The audible first crack (first pops, F = 5 %) is the
# coffee's first_crack_L, so L_c = first_crack_L - CRACK_ONSET_Z * CRACK_SPREAD_L. L* falls about
# 6 per minute at crack, so F 5-95 % spans ~1.6 min (Wilson 2014: the first-crack chorus of a
# batch lasts ~2 min). Al-Shemmeri 2024 (EngD, Fig. 6.19, Sec. 6.2.6) finds an endothermic event
# at first crack, before the exotherm: a model without it runs 5-18 °C hot within ~100 s, about
# 10-30 kJ/kg. Kelly & Scott 2014 (fluid bed, bean temperature on a ramp) see only a brief ~5 %
# change in heat load. So its size is sampled over CRACK_HEAT_RANGE, kJ per kg dry matter.
CRACK_SPREAD_L = 3.0
CRACK_ONSET_Z = 1.645
CRACK_HEAT_RANGE = (0.0, 25.0)


def crack_rate(T, clock, L0, k_ref, model: ColorModel, first_crack_L):
    """dF/dt, 1/s: rate at which the batch's beans crack, from one shell's first color clock."""
    if model.switch_L is not None:
        raise ValueError("crack heat needs a one-stage color model")
    L = _nth_order(L0, k_ref * clock, model.order, model.floor)
    dLdt = -k_ref * arrhenius_factor(T, model.activation_energy) * (L - model.floor) ** model.order
    z = (first_crack_L - CRACK_ONSET_Z * CRACK_SPREAD_L - L) / CRACK_SPREAD_L
    return np.exp(-0.5 * z * z) / (np.sqrt(2 * np.pi) * CRACK_SPREAD_L) * -dLdt


def ground_lightness_now(clocks, L0, k_ref, model: ColorModel, masses):
    """Ground L* from one state's clocks (n_shells, n_clocks); one-stage color models only."""
    if model.switch_L is not None:
        raise ValueError("crack by color needs a one-stage color model")
    L = _nth_order(L0, k_ref * np.asarray(clocks)[..., 0], model.order, model.floor)
    return ground_lightness(L, masses)


def ground_lightness(L_shells, masses):
    """Mix shells in relative luminance Y = ((L*+16)/116)^3, then back to L*."""
    Y = ((np.asarray(L_shells) + 16.0) / 116.0) ** 3
    Y_mix = np.average(Y, axis=-1, weights=masses)
    return 116.0 * np.cbrt(Y_mix) - 16.0


def calibrate_k_ref(clocks, masses, L0, model: ColorModel, target=FIRST_CRACK_L):
    """k_ref so a reference roast's ground L* at first crack equals target.

    clocks: (n_t, n_shells, n_clocks), from charge up to and including first crack.
    """
    def miss(log_k):
        return ground_lightness(lightness(clocks, L0, np.exp(log_k), model)[-1], masses) - target

    return float(np.exp(brentq(miss, -60.0, 20.0, xtol=1e-10)))


def color_ab(L):
    """a*, b* from ground L* (Anokye-Bempah et al. 2025, ground arabica)."""
    a = -14.498 + 1.341 * L - 0.015 * L**2
    b = -30.221 + 2.244 * L - 0.020 * L**2
    return a, b
