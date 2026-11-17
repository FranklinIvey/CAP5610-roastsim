"""v0 end to end. These check mechanics and bookkeeping, not realism (see README)."""

import numpy as np
import pytest

from roastsim import Bean, Method, Physics, PiecewiseProfile, ReluProfile, Settings, Status, simulate
from roastsim.properties import specific_heat
from roastsim.v0 import V0


SINGLE = Physics(heat_model="single_bean", probe_K=0.1)  # single bean heats in ~1 min; slow probes never dip below 150 °C


def roast(et0=250.0, ramp=3.0, drop=205.0, physics=Physics(bed_efficiency=0.85), gas_flow=0.6, **method):
    return simulate(Bean(), Settings(gas_flow, ReluProfile(et0, ramp, drop)), physics, Method(**method))


def test_events_in_order_and_on_threshold():
    r = roast()
    e = r.events
    assert r.status is Status.VALID
    assert 0 < e.turning_point.time < e.dry_end.time < e.first_crack.time < e.drop.time
    assert e.dry_end.probe_bt == pytest.approx(150.0)
    assert e.drop.probe_bt == pytest.approx(205.0)
    assert e.triggers["ramp_start"].time == pytest.approx(e.dry_end.time)


def test_turning_point_is_curve_minimum():
    r = roast()
    i = np.argmin(r.curves.bt)
    assert r.curves.t[i] == pytest.approx(r.events.turning_point.time, abs=1.0)
    assert r.curves.bt[i] == pytest.approx(r.events.turning_point.probe_bt, abs=0.5)


def test_logged_et_follows_relu():
    r = roast()
    t_de = r.events.dry_end.time
    et, t = r.curves.et, r.curves.t
    assert np.all(et[t < t_de] == 250.0)
    # ET1 reads the commanded ramp through a 10 s probe: once settled, ramp × 10 s behind (above)
    tau = 1.0 / Physics().et_probe_K
    later = t > t_de + 10 * tau
    np.testing.assert_allclose(et[later], 250.0 - 3.0 / 60 * (t[later] - t_de - tau), atol=1e-3)


@pytest.mark.parametrize("physics", [Physics(), SINGLE])
def test_energy_closes(physics):
    r = roast(physics=physics, et0=240.0 if physics is SINGLE else 250.0)
    h = r.hidden
    g = V0(Bean(), physics, Method(), 0.1).geom
    # Stored heat by quadrature over the logged history, independent of the solver's bookkeeping.
    T, X = h.temp_mean, h.moisture[:, 0]
    stored = np.sum(0.5 * (specific_heat(T[1:], X[1:]) + specific_heat(T[:-1], X[:-1])) * np.diff(T)) * g.dry_mass
    e = h.energy
    net = e["surface_in"][-1] - e["evaporation"][-1] + e["reaction"][-1]
    assert net == pytest.approx(stored, rel=0.01)


def test_reaction_scale_zero_removes_reaction_heat():
    r = roast(physics=Physics(bed_efficiency=0.85, reaction_scale=0.0), et0=260.0, drop=205.0)
    assert r.hidden.energy["reaction"][-1] == 0.0
    assert roast().hidden.energy["reaction"][-1] > 0.0


def test_color_uncalibrated_is_nan_then_calibrated_hits_target():
    from roastsim.calibration import color_k_ref
    r = roast()
    assert np.isnan(r.outcomes.ground_L)
    r2 = roast(physics=Physics(bed_efficiency=0.85, color_k_ref=color_k_ref(r)))
    # calibrated on the interpolated 1 Hz history, checked at the exact event
    assert r2.outcomes.first_crack_L == pytest.approx(29.7, abs=0.05)
    assert r2.outcomes.ground_L < r2.outcomes.first_crack_L
    assert r2.outcomes.delta_L == pytest.approx(0.0, abs=1e-9)  # one shell: whole bean = ground


def test_single_bean_ramp_too_steep_fails_on_h_table():
    r = roast(et0=240.0, ramp=60.0, drop=230.0, physics=SINGLE)
    assert r.status is Status.FAILED and "et low" in r.reason


def test_single_bean_flat_200_is_not_out_of_range():
    r = roast(et0=200.0, ramp=0.0, drop=190.0, physics=SINGLE)
    assert r.status is Status.VALID


def test_batch_has_no_h_table_limit():
    r = roast(et0=290.0, ramp=12.0, drop=205.0)
    assert r.status is Status.VALID and r.curves.et.max() > 280.0  # above the single-bean table


def test_batch_roast_is_realistic_at_reference_flow():
    # Spec plausibility targets: drop in 480-720 s, visible turning point, final moisture near 2%.
    r = roast(et0=260.0, ramp=3.0, drop=205.0)
    assert 480 <= r.events.drop.time <= 720
    assert 20 < r.events.turning_point.time < 150  # Vosloo's shop drum: ~90 s
    assert 0.015 < r.outcomes.final_moisture < 0.04


def test_fan_direction_depends_on_et_mapping_end_to_end():
    # inlet ET (default): more gas roasts faster
    assert roast(gas_flow=0.7).events.drop.time < roast(gas_flow=0.5).events.drop.time
    # outlet ET with flow-independent U: more gas at the same ET roasts slower
    out = Physics(et_location="outlet", flow_exponent=0.0)
    assert roast(gas_flow=0.09, physics=out, et0=270).events.drop.time < roast(gas_flow=0.10, physics=out, et0=270).events.drop.time


def test_no_drop_is_unreachable():
    r = roast(et0=230.0, ramp=0.0, drop=230.0, max_time=300.0)
    assert r.status is Status.UNREACHABLE


def test_piecewise_profile_runs():
    p = PiecewiseProfile((0.0, 200.0, 500.0), (260.0, 250.0, 235.0), drop_temp=205.0)
    r = simulate(Bean(), Settings(0.6, p), Physics(bed_efficiency=0.85), Method())
    assert r.status is Status.VALID
    assert r.curves.et[0] == 260.0 and r.curves.et[-1] == pytest.approx(235.0)
    assert r.events.dry_end is not None and "ramp_start" not in r.events.triggers


def test_json_round_trip_of_real_roast():
    from roastsim import RoastResult
    r = roast()
    back = RoastResult.from_json(r.to_json())
    np.testing.assert_array_equal(back.hidden.color_clock, r.hidden.color_clock)
    assert back.events == r.events


def test_drying_scale_slows_drying():
    from roastsim import Bean, Method, Physics, Settings, simulate
    from roastsim.profiles import ReluProfile
    s = Settings(0.6, ReluProfile(charge_temp=240.0, ramp_rate=3.0, drop_temp=205.0))
    fast = simulate(Bean(), s, Physics(bed_efficiency=0.85, drying_scale=1.3), Method())
    slow = simulate(Bean(), s, Physics(bed_efficiency=0.85, drying_scale=0.75), Method())
    k = min(len(fast.hidden.t), len(slow.hidden.t)) // 2
    assert slow.hidden.moisture[k, 0] > fast.hidden.moisture[k, 0]


def test_color_scale_darkens():
    from dataclasses import replace
    from roastsim import Bean, Method, Physics, relu_roast
    from roastsim.calibration import color_k_ref
    args = dict(gas_flow=0.6, ramp_rate=3.0, drop_temp=205.0)
    ref = relu_roast(Bean(), Physics(bed_efficiency=0.85), Method(), **args)
    p = replace(ref.physics, color_k_ref=color_k_ref(ref))
    base = relu_roast(Bean(), p, Method(), **args).outcomes
    fast = relu_roast(Bean(), replace(p, color_scale=1.2), Method(), **args).outcomes
    assert abs(base.first_crack_L - 29.7) < 0.05
    assert fast.first_crack_L < base.first_crack_L and fast.ground_L < base.ground_L


def test_roast_outcome_has_degree():
    from dataclasses import replace
    from roastsim import Bean, Method, Physics, relu_roast, target
    from roastsim.calibration import color_k_ref
    args = dict(gas_flow=0.6, ramp_rate=3.0, drop_temp=205.0)
    ref = relu_roast(Bean(), Physics(bed_efficiency=0.85), Method(), **args)
    o = relu_roast(Bean(), replace(ref.physics, color_k_ref=color_k_ref(ref)), Method(), **args).outcomes
    assert o.roast_degree == target.roast_degree(o.ground_L) and 0 < o.roast_degree < 1
    assert o.roast_progress > 0


def test_roast_loss_grows_with_darker_drop():
    from roastsim import Bean, Method, Physics, blocks, relu_roast
    p = Physics(bed_efficiency=0.85, color_k_ref=blocks.COLOR_K_REF)
    a, b = (relu_roast(Bean(), p, Method(), gas_flow=0.6, ramp_rate=3.0, drop_temp=d).outcomes for d in (190, 210))
    assert 0 < a.organic_loss < b.organic_loss
    assert 0.08 < a.roast_loss < b.roast_loss < 0.25


def test_crack_by_color_fires_on_color_and_moves_with_browning_speed():
    from roastsim import blocks
    p = Physics(bed_efficiency=0.85, color_k_ref=blocks.COLOR_K_REF, first_crack_L=29.7)
    base = roast(physics=p, drop=215.0)
    fast = roast(physics=Physics(**{**p.__dict__, "color_scale": 1.5}), drop=215.0)
    assert base.outcomes.first_crack_L == pytest.approx(29.7, abs=1e-3)
    assert fast.outcomes.first_crack_L == pytest.approx(29.7, abs=1e-3)
    # a faster-browning coffee reaches the crack color sooner, at a lower bean temperature
    assert fast.events.first_crack.time < base.events.first_crack.time
    assert fast.outcomes.first_crack_temp < base.outcomes.first_crack_temp
    T = np.interp(base.events.first_crack.time, base.hidden.t, base.hidden.temp_mean)
    assert base.outcomes.first_crack_temp == pytest.approx(T, abs=0.5)


def test_crack_by_color_needs_calibrated_color():
    with pytest.raises(ValueError):
        roast(physics=Physics(bed_efficiency=0.85, first_crack_L=29.7))


def test_crack_heat_cools_only_after_crack_and_is_accounted():
    from roastsim import blocks
    from roastsim.properties import geometry
    p = Physics(bed_efficiency=0.85, color_k_ref=blocks.COLOR_K_REF, first_crack_L=29.7)
    m = Method(max_time=900.0)
    plain = simulate(Bean(), Settings(0.6, ReluProfile(250.0, 3.0, 225.0)), p, m)
    sink = simulate(Bean(), Settings(0.6, ReluProfile(250.0, 3.0, 225.0)), Physics(**{**p.__dict__, "crack_heat": 20.0}), m)
    t_fc = plain.events.first_crack.time
    early = plain.hidden.t < t_fc - 60
    k = early.sum()
    np.testing.assert_allclose(sink.hidden.temp_mean[:k], plain.hidden.temp_mean[:k], atol=0.05)
    assert sink.events.first_crack.time == pytest.approx(t_fc, abs=2.0)
    assert sink.events.drop.time > plain.events.drop.time + 10  # slower after crack
    # by the drop (well past crack) nearly every bean has cracked: ~20 kJ/kg dm absorbed
    absorbed = sink.hidden.energy["crack"][-1] / geometry(Bean()).dry_mass / 1e3
    assert 15.0 < absorbed <= 20.0
    assert plain.hidden.energy["crack"][-1] == 0.0


def test_crack_heat_needs_crack_by_color():
    from roastsim import blocks
    with pytest.raises(ValueError):
        roast(physics=Physics(bed_efficiency=0.85, color_k_ref=blocks.COLOR_K_REF, crack_heat=10.0))


def test_probe_offset_shifts_what_the_roaster_sees_not_the_beans():
    base = roast(drop=205.0)
    off = roast(physics=Physics(bed_efficiency=0.85, probe_offset=2.0), drop=205.0)
    # dropped at the same displayed 205 °C, which is 2 °C cooler in truth: earlier drop, cooler beans
    assert off.events.drop.probe_bt == pytest.approx(205.0)
    assert off.events.drop.time < base.events.drop.time
    assert off.hidden.temp_mean[-1] < base.hidden.temp_mean[-1]
    # same physics until then: the logged curve is the true probe reading shifted by 2 °C
    k = 200
    assert off.curves.bt[k] - base.curves.bt[k] == pytest.approx(2.0, abs=0.05)


def test_et_probes_are_logged_only():
    base = roast()
    p = Physics(bed_efficiency=0.85, et_probe_offset=2.0, et2_offset=-1.0, et_probe_K=0.05)
    r = roast(physics=p)
    np.testing.assert_allclose(r.hidden.temp_mean, base.hidden.temp_mean)  # physics unchanged
    assert r.curves.et[0] == pytest.approx(250.0 + 2.0)  # ET1 at charge: preheated inlet + offset
    # ET2 dips well below the inlet at charge (cold beans), then climbs with the beans
    k = int(np.argmin(r.curves.et2[:300]))
    assert r.curves.et2[k] < r.curves.et[k] - 25
    assert r.curves.et2[-1] > r.curves.et2[k] + 15
