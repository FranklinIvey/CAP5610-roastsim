import pytest

from roastsim import PiecewiseProfile, ReluProfile, Trigger


def test_relu_flat_then_linear():
    p = ReluProfile(charge_temp=250.0, ramp_rate=6.0, drop_temp=210.0)
    assert p.setpoint(100.0, 120.0, None, {}) == 250.0
    # 60 s after the ramp starts at 6 °C/min -> 6 °C lower
    assert p.setpoint(345.0, 160.0, None, {"ramp_start": 285.0}) == pytest.approx(244.0)


def test_relu_triggers():
    t = ReluProfile(250.0, 6.0, 210.0, ramp_start_temp=150.0).triggers()
    assert t["ramp_start"] == Trigger("bt", 150.0)
    assert t["drop"] == Trigger("bt", 210.0, terminal=True)


def test_piecewise_interpolates_and_holds():
    p = PiecewiseProfile((0.0, 100.0), (260.0, 240.0), drop_temp=205.0)
    assert p.charge_temp == 260.0
    assert p.setpoint(50.0, 0.0, None, {}) == pytest.approx(250.0)
    assert p.setpoint(500.0, 0.0, None, {}) == pytest.approx(240.0)


@pytest.mark.parametrize("times,temps", [((10.0, 20.0), (1.0, 2.0)), ((0.0, 0.0), (1.0, 2.0)), ((0.0,), (1.0, 2.0))])
def test_piecewise_rejects_bad_knots(times, temps):
    with pytest.raises(ValueError):
        PiecewiseProfile(times, temps, 200.0)
