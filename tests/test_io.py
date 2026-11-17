import numpy as np

from roastsim import (
    Bean, Curves, Event, Events, Hidden, Method, Outcomes, Physics, PiecewiseProfile, ReluProfile,
    RoastResult, Settings, Status,
)


def make_result(profile, n_shells=3):
    t = np.arange(5.0)
    return RoastResult(
        status=Status.VALID,
        reason="",
        bean=Bean(),
        settings=Settings(gas_flow=0.1, profile=profile),
        physics=Physics(member_id="m01", color_k_ref=1e-3),
        method=Method(version="v1", n_shells=n_shells),
        sim_calls=7,
        events=Events(turning_point=Event(60.0, 95.0), drop=Event(600.0, 210.0),
                      triggers={"ramp_start": Event(285.0, 150.0), "drop": Event(600.0, 210.0)}),
        outcomes=Outcomes(ground_L=40.0, development_time=90.0, whole_L=36.0, delta_L=4.0,
                          a_star=10.0, b_star=25.0, final_moisture=0.02),
        curves=Curves(t=t, bt=t * 2, et=t * 3, ror=t * 4),
        hidden=Hidden(t=t, temp_mean=t, temp_surface=t, temp_center=t,
                      moisture=np.ones((5, n_shells)), color_L=np.ones((5, n_shells)),
                      energy={"convection": t}),
    )


def test_json_round_trip_relu():
    r = make_result(ReluProfile(245.0, 8.0, 210.0))
    back = RoastResult.from_json(r.to_json())
    assert back.status is Status.VALID
    assert back.settings == r.settings
    assert back.physics == r.physics
    assert back.method == r.method
    assert back.events == r.events
    assert back.hidden.moisture.shape == (5, 3)
    np.testing.assert_array_equal(back.curves.bt, r.curves.bt)
    np.testing.assert_array_equal(back.hidden.energy["convection"], r.hidden.energy["convection"])


def test_json_round_trip_piecewise():
    r = make_result(PiecewiseProfile((0.0, 200.0, 400.0), (260.0, 240.0, 210.0), 205.0))
    assert RoastResult.from_json(r.to_json()).settings == r.settings


def test_unreachable_round_trip():
    r = make_result(ReluProfile(float("nan"), 8.0, 210.0))
    r.status, r.reason, r.outcomes, r.curves, r.hidden = Status.UNREACHABLE, "no ET_0 in bounds", None, None, None
    back = RoastResult.from_json(r.to_json())
    assert back.status is Status.UNREACHABLE and back.outcomes is None
