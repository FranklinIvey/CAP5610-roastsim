"""ET_0 solve, against a fake simulator whose dry-end time is known in closed form."""

import math

import pytest

from roastsim import Bean, Event, Events, Method, Physics, RoastResult, Status, relu_roast, solve_charge_temp
from roastsim import relu


def fake_simulate(dry_end_time):
    def sim(bean, settings, physics, method):
        p = settings.profile
        t = dry_end_time(p.charge_temp)
        ok = math.isfinite(t)
        return RoastResult(
            status=Status.VALID if ok else Status.UNREACHABLE, reason="", bean=bean, settings=settings,
            physics=physics, method=method, sim_calls=1,
            events=Events(drop=Event(t, p.drop_temp) if ok else None), outcomes=None, curves=None, hidden=None,
        )
    return sim


@pytest.fixture(autouse=True)
def clear_cache():
    solve_charge_temp.cache_clear()


def test_solves_for_target(monkeypatch):
    # dry end at 400 s for ET_0 = 200, 285 s at ET_0 = 246
    monkeypatch.setattr(relu._sim, "simulate", fake_simulate(lambda et0: 400.0 - 2.5 * (et0 - 200.0)))
    s = solve_charge_temp(Bean(), Physics(), Method(dry_end_target=285.0), 0.5)
    assert s.reason == ""
    assert s.charge_temp == pytest.approx(246.0, abs=0.05)
    assert 2 < s.sim_calls < 15


def test_overheating_counts_as_too_hot_not_too_slow(monkeypatch):
    def sim(bean, settings, physics, method):
        et0 = settings.profile.charge_temp
        if et0 > 260:  # far too hot: beans overheat before dry end
            return RoastResult(Status.FAILED, "overheat", bean, settings, physics, method, 1, Events(), None, None, None)
        return fake_simulate(lambda e: 400.0 - 2.5 * (e - 200.0))(bean, settings, physics, method)
    monkeypatch.setattr(relu._sim, "simulate", sim)
    s = solve_charge_temp(Bean(), Physics(), Method(dry_end_target=285.0), 0.5)
    assert s.charge_temp == pytest.approx(246.0, abs=0.05)
    monkeypatch.setattr(relu._sim, "simulate", lambda b, st, p, m: RoastResult(
        Status.FAILED, "overheat", b, st, p, m, 1, Events(), None, None, None))
    solve_charge_temp.cache_clear()
    assert "before" in solve_charge_temp(Bean(), Physics(), Method(dry_end_target=285.0), 0.5).reason


def test_never_reaching_dry_end_at_low_et0_still_solves(monkeypatch):
    monkeypatch.setattr(relu._sim, "simulate", fake_simulate(lambda et0: math.inf if et0 < 220 else 400.0 - 2.5 * (et0 - 200.0)))
    s = solve_charge_temp(Bean(), Physics(), Method(dry_end_target=285.0), 0.5)
    assert s.charge_temp == pytest.approx(246.0, abs=0.05)


@pytest.mark.parametrize("target,word", [(100.0, "after"), (900.0, "before")])
def test_unreachable(monkeypatch, target, word):
    monkeypatch.setattr(relu._sim, "simulate", fake_simulate(lambda et0: 400.0 - 2.5 * (et0 - 200.0)))
    r = relu_roast(Bean(), Physics(), Method(dry_end_target=target), 0.5, 6.0, 210.0)
    assert r.status is Status.UNREACHABLE
    assert word in r.reason and math.isnan(r.settings.profile.charge_temp)


def test_relu_roast_adds_solve_calls_and_reuses_cache(monkeypatch):
    monkeypatch.setattr(relu._sim, "simulate", fake_simulate(lambda et0: 400.0 - 2.5 * (et0 - 200.0)))
    m = Method(dry_end_target=285.0)
    a = relu_roast(Bean(), Physics(), m, 0.5, 6.0, 210.0)
    b = relu_roast(Bean(), Physics(), m, 0.5, 9.0, 220.0)
    assert a.sim_calls == b.sim_calls > 1
    assert solve_charge_temp.cache_info().hits == 1
    assert b.settings.profile.ramp_rate == 9.0 and b.settings.profile.ramp_start_temp == 150.0
