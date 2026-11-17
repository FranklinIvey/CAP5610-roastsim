import numpy as np
import pytest

from roastsim import blocks
from roastsim.io import ColorModel, Physics


def test_drying_rate_sanity_point():
    # Spec, Block 3: Schwartzberg's constants at T = 200 °C, X = 0.13, d_p = 6.5 mm -> ~1.4e-3 /s
    assert blocks.drying_rate(200.0, 0.13, 6.5, blocks.SCHWARTZBERG_DRYING) == pytest.approx(1.4e-3, rel=0.05)
    # Refit to Vosloo's roast: similar at 200 °C, far faster at low temperature
    assert blocks.drying_rate(200.0, 0.13, 6.5) == pytest.approx(1.87e-3, rel=0.02)
    assert blocks.drying_rate(100.0, 0.10, 6.5) > 20 * blocks.drying_rate(100.0, 0.10, 6.5, blocks.SCHWARTZBERG_DRYING)


def test_reaction_rate_matches_measured_exotherm():
    # Refit to slide 17 (validation/exotherm_fit.py): at 1 K/min the release peaks near 207 °C.
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "validation"))
    from exotherm_fit import rate_curve
    T = np.arange(150, 250, 1.0)
    q, _ = rate_curve(T, np.log(blocks.REACTION_A), blocks.REACTION_HA_R, blocks.REACTION_H_ET)
    assert 200 <= T[q.argmax()] <= 215
    assert 0.12 <= q.max() <= 0.17
    assert blocks.reaction_rate(200.0, blocks.REACTION_H_ET)[0] == 0.0


def test_batch_heat_coeff_at_reference_flow_outlet_mapping():
    # Schwartzberg 2005: G/R0 = 0.1 kg/(kg·min), Cg = 1.31 kJ/(kg·K), E = 0.72 ->
    # (0.1/60)·1.115·1310·0.72/0.28 ≈ 6.26 W per kg dry matter per K, at X0 = 0.115
    p = Physics(et_location="outlet")
    assert blocks.bed_efficiency(blocks.REFERENCE_GAS_FLOW, p) == pytest.approx(0.72)
    assert blocks.batch_heat_coeff(0.10, 0.115, p) == pytest.approx(6.26, abs=0.01)


def test_more_gas_lowers_efficiency():
    p = Physics(flow_exponent=0.0)
    assert blocks.bed_efficiency(0.2, p) < 0.72 < blocks.bed_efficiency(0.05, p)


def test_fan_direction_depends_on_et_mapping():
    # Drum (a = 0): at a fixed outlet ET more gas means a cooler inlet, so less heat;
    # at a fixed inlet ET more gas means more heat, saturating at U·A.
    out, inl = Physics(et_location="outlet", flow_exponent=0.0), Physics(et_location="inlet", flow_exponent=0.0)
    assert blocks.batch_heat_coeff(0.2, 0.115, out) < blocks.batch_heat_coeff(0.1, 0.115, out)
    assert blocks.batch_heat_coeff(0.2, 0.115, inl) > blocks.batch_heat_coeff(0.1, 0.115, inl)


def test_inlet_coefficient_is_outlet_times_one_minus_E():
    E = blocks.bed_efficiency(0.15, Physics())
    assert blocks.batch_heat_coeff(0.15, 0.115, Physics(et_location="inlet")) == pytest.approx(
        blocks.batch_heat_coeff(0.15, 0.115, Physics(et_location="outlet")) * (1 - E))


def test_flow_exponent_one_means_constant_efficiency():
    p = Physics(flow_exponent=1.0)
    assert blocks.bed_efficiency(0.3, p) == pytest.approx(0.72)


def test_h_at_baseline_air_speed_is_the_table():
    d = 6.5e-3
    for T, h in zip(blocks.H_TABLE_T, blocks.H_TABLE_H):
        assert blocks.heat_transfer_coeff(T, blocks.BASELINE_AIR_SPEED, d, Physics()) == pytest.approx(h)
    assert blocks.heat_transfer_coeff(240.0, 0.5, d, Physics()) > 68.0


def test_ranz_marshall_near_table_convective_part():
    # Table 2's convective column is 15.9-17.4 W/(m²K); our air properties should land close.
    assert blocks.convective_h(200.0, 0.02, 6.5e-3) == pytest.approx(15.91, rel=0.2)


@pytest.mark.parametrize("model", [ColorModel(order=2.0), ColorModel(order=1.0, activation_energy=128.7),
                                   ColorModel(order=1.0, activation_energy=59.7, switch_L=45.0,
                                              activation_energy_late=170.2)])
def test_color_calibration_hits_target(model):
    # A made-up heating history: clocks rising faster as the bean heats.
    t = np.linspace(0, 600, 601)
    T = 20 + 180 * t / 600
    clocks = np.stack([np.cumsum(blocks.arrhenius_factor(T, Ea)) for Ea in blocks.color_activation_energies(model)], -1)
    clocks = clocks[:, None, :]
    k = blocks.calibrate_k_ref(clocks, [1.0], 62.0, model)
    L = blocks.lightness(clocks, 62.0, k, model)
    assert L[-1, 0] == pytest.approx(blocks.FIRST_CRACK_L, abs=1e-6)
    assert np.all(np.diff(L[:, 0]) <= 1e-12)  # only darkens


def test_ground_mix_of_equal_shells_is_identity():
    assert blocks.ground_lightness([30.0, 30.0, 30.0], [1, 2, 3]) == pytest.approx(30.0)
    # luminance mixing sits above the plain L* average
    assert blocks.ground_lightness([20.0, 60.0], [1, 1]) > 40.0


def test_color_ab_matches_published_curve():
    # a* = -14.498 + 1.341 L - 0.015 L², b* = -30.221 + 2.244 L - 0.020 L² at L* = 29.7
    a, b = blocks.color_ab(29.7)
    assert a == pytest.approx(12.0984, abs=1e-3)
    assert b == pytest.approx(18.7840, abs=1e-3)
