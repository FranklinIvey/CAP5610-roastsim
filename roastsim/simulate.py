"""Entry point shared by all model versions.

The roast is integrated in segments between events. Every event is an upward
zero crossing of some g(t, y), solved exactly by the ODE solver; when one fires
the solver restarts from that state, so profiles see trigger times through
``events`` and never need state of their own.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
from scipy.integrate import solve_ivp

from . import blocks, target
from .io import Bean, Curves, Event, Events, Hidden, Method, Outcomes, Physics, RoastResult, Settings, Status
from .logs import rate_of_rise
from .v0 import V0

MODELS = {"v0": V0}

# Events within this distance of zero at a restart count as having fired with the
# one that caused it (e.g. a ReLU ramp start and dry end both at 150 °C).
_COINCIDENT = 1e-6
# Fail-safe margin on the h table's range, well clear of _COINCIDENT so an ET held
# exactly at 200 °C never counts as having left it.
_ET_MARGIN = 1e-3


def simulate(bean: Bean, settings: Settings, physics: Physics, method: Method) -> RoastResult:
    """Run one roast under any ET profile, until its terminal "drop" trigger fires.

    Returns sim_calls = 1; relu.relu_roast adds the charge-temperature solve's calls.
    """
    if method.version not in MODELS:
        raise NotImplementedError(f"{method.version} not implemented yet")
    model = MODELS[method.version](bean, physics, method, settings.gas_flow)
    profile = settings.profile
    fired: dict[str, float] = {}

    def shown(y):  # what this machine's probe displays: the lagged reading plus its fixed offset
        return model.probe(y) + physics.probe_offset

    def air(t, y, fired=fired):
        return profile.setpoint(t, float(shown(y)), None, fired)

    def result(status, reason, events=Events(), outcomes=None, curves=None, hidden=None):
        return RoastResult(status, reason, bean, settings, physics, method, 1, events, outcomes, curves, hidden)

    charge_temp = profile.setpoint(0.0, math.nan, None, {})
    et_lo, et_hi = model.et_range
    if not et_lo <= charge_temp <= et_hi:
        return result(Status.FAILED, f"charge temperature {charge_temp:g} °C outside {et_lo:g}-{et_hi:g} °C")

    # name -> (g, terminal status or None). Upward crossings only.
    specs: dict[str, tuple[Callable, Status | None]] = {
        "turning_point": (lambda t, y: model.temp_surface(y) - model.probe(y), None),
        "dry_end": (lambda t, y: shown(y) - method.dry_end_temp, None),
        "first_crack": (_first_crack_g(model, bean, physics), None),
        "overheat": (lambda t, y: model.temp_max(y) - method.max_bean_temp, Status.FAILED),
    }
    if np.isfinite(et_lo):
        specs["et_low"] = (lambda t, y: et_lo - _ET_MARGIN - air(t, y), Status.FAILED)
        specs["et_high"] = (lambda t, y: air(t, y) - et_hi - _ET_MARGIN, Status.FAILED)
    signals = {"bt": lambda t, y: shown(y), "et": air, "time": lambda t, y: t}
    for name, tr in profile.triggers().items():
        sig = signals[tr.signal]
        specs["trigger:" + name] = (
            lambda t, y, sig=sig, th=tr.threshold: sig(t, y) - th,
            Status.VALID if tr.terminal else None,
        )
    if "trigger:drop" not in specs or specs["trigger:drop"][1] is not Status.VALID:
        raise ValueError("profile must declare a terminal 'drop' trigger")

    times: dict[str, float] = {}
    states: dict[str, np.ndarray] = {}
    segments = []
    probe0 = charge_temp if method.probe_start_temp is None else method.probe_start_temp
    t, y = 0.0, model.initial_state(probe0 - physics.probe_offset, method.bean_start_temp)
    end: tuple[Status, str] | None = None

    while end is None:
        pending = [n for n in specs if n not in times]
        evs = []
        for n in pending:
            g = specs[n][0]
            ev = lambda t, y, g=g: g(t, y)
            ev.terminal, ev.direction = True, 1.0
            evs.append(ev)
        sol = solve_ivp(
            lambda t, y: model.rhs(t, y, air(t, y)), (t, method.max_time), y,
            method="LSODA", max_step=1.0, rtol=1e-6, atol=1e-6, events=evs, dense_output=True,
        )
        if sol.status == -1:
            return result(Status.FAILED, f"solver: {sol.message}")
        segments.append(sol)
        if sol.status == 0:
            end = (Status.UNREACHABLE, f"no drop within {method.max_time:g} s")
            t, y = sol.t[-1], sol.y[:, -1]
            break

        t, y = float(sol.t[-1]), sol.y[:, -1]
        hit = [n for n, te in zip(pending, sol.t_events) if len(te)]
        hit += [n for n in pending if n not in hit and abs(specs[n][0](t, y)) < _COINCIDENT]
        for n in hit:
            times[n], states[n] = t, y.copy()
            if n.startswith("trigger:"):
                fired[n.removeprefix("trigger:")] = t
        for n in sorted(hit, key=lambda n: n != "trigger:drop"):
            status = specs[n][1]
            if status is not None:
                end = (status, "" if status is Status.VALID else n.replace("_", " "))
                break

    status, reason = end
    if status is not Status.VALID:
        return result(status, reason, _events(model, times, states, physics.probe_offset))
    return _finish(model, bean, settings, physics, method, segments, times, states, t, y, result)


def _first_crack_g(model, bean, physics):
    """g(t, y) whose upward zero crossing is first crack: by temperature, or by ground color."""
    if physics.first_crack_L is None:
        fc_temp = model.temp_center if physics.first_crack_basis == "center" else model.temp_mean
        return lambda t, y: fc_temp(y) - physics.first_crack_temp
    if physics.color_k_ref is None:
        raise ValueError("crack by color (first_crack_L) needs a calibrated color_k_ref")
    k_ref = physics.color_k_ref * physics.color_scale
    return lambda t, y: physics.first_crack_L - blocks.ground_lightness_now(
        model.clocks(y)[0], bean.initial_L, k_ref, physics.color, model.shell_masses)


def _events(model, times, states, offset=0.0) -> Events:
    def ev(name):
        return Event(float(times[name]), float(model.probe(states[name]) + offset)) if name in times else None

    return Events(
        turning_point=ev("turning_point"),
        dry_end=ev("dry_end"),
        first_crack=ev("first_crack"),
        drop=ev("trigger:drop"),
        triggers={n.removeprefix("trigger:"): ev(n) for n in times if n.startswith("trigger:")},
    )


def _finish(model, bean, settings, physics, method, segments, times, states, t_end, y_end, result):
    profile = settings.profile
    # 1 Hz grid, plus the exact final state so outcomes come from the drop itself.
    t_grid = np.arange(0.0, t_end, method.log_dt)
    Y = np.empty((model.n_states, len(t_grid)))
    starts = np.array([s.t[0] for s in segments])
    idx = np.clip(np.searchsorted(starts, t_grid, side="right") - 1, 0, len(segments) - 1)
    for k, seg in enumerate(segments):
        m = idx == k
        if m.any():
            Y[:, m] = seg.sol(t_grid[m])
    t_all = np.append(t_grid, t_end)
    Y_all = np.column_stack([Y, y_end])

    fired_at = {n.removeprefix("trigger:"): tt for n, tt in times.items() if n.startswith("trigger:")}
    bt = model.probe(Y) + physics.probe_offset
    et = np.array([
        profile.setpoint(tt, b, None, {k: v for k, v in fired_at.items() if v <= tt}) for tt, b in zip(t_grid, bt)
    ])
    # Environment probes, logged only. At charge both read the preheated inlet gas.
    E = blocks.bed_efficiency(settings.gas_flow, physics)
    exit_gas = blocks.exit_gas_temp(model.temp_mean(Y), et, E, physics.et2_bed_share)
    et2 = blocks.first_order_lag(t_grid, exit_gas, et[0], physics.et2_K) + physics.et2_offset
    et = blocks.first_order_lag(t_grid, et, et[0], physics.et_probe_K) + physics.et_probe_offset
    if method.noise_sd > 0:
        rng = np.random.default_rng(method.seed)
        bt = bt + rng.normal(0, method.noise_sd, bt.shape)
        et = et + rng.normal(0, method.noise_sd, et.shape)
        et2 = et2 + rng.normal(0, method.noise_sd, et2.shape)
    curves = Curves(t=t_grid, bt=bt, et=et, ror=rate_of_rise(t_grid, bt, method.ror_window), et2=et2)

    clocks = model.clocks(Y_all)
    L = np.full(clocks.shape[:2], math.nan)
    fc_L = math.nan
    if physics.color_k_ref is not None:
        k_ref = physics.color_k_ref * physics.color_scale
        L = blocks.lightness(clocks, bean.initial_L, k_ref, physics.color)
        if "first_crack" in times:
            upto = t_all < times["first_crack"]
            fc_clocks = np.concatenate([clocks[upto], model.clocks(states["first_crack"])])
            fc_L = float(blocks.ground_lightness(
                blocks.lightness(fc_clocks, bean.initial_L, k_ref, physics.color)[-1],
                model.shell_masses,
            ))
    ground_L = float(blocks.ground_lightness(L[-1], model.shell_masses))
    whole_L = float(L[-1, -1])
    a, b = blocks.color_ab(ground_L)

    t_fc = times.get("first_crack", math.nan)
    dev = t_end - t_fc
    fc_T = float(model.temp_mean(states["first_crack"])) if "first_crack" in times else math.nan
    progress = target.roast_progress(float(model.temp_mean(y_end)),
                                     physics.first_crack_temp if math.isnan(fc_T) else fc_T)
    final_X = float(np.average(model.moisture(y_end)[-1], weights=model.shell_masses))
    orl = float(blocks.organic_loss(t_all, model.temp_mean(Y_all))[-1])
    outcomes = Outcomes(
        ground_L=ground_L,
        development_time=dev,
        whole_L=whole_L,
        delta_L=ground_L - whole_L,
        a_star=float(a),
        b_star=float(b),
        final_moisture=final_X,
        roast_loss=float(blocks.roast_loss(orl, bean.moisture, final_X)),
        organic_loss=orl,
        first_crack_L=fc_L,
        first_crack_temp=fc_T,
        total_time=t_end,
        development_ratio=dev / t_end,
        roast_progress=progress,
        roast_degree=target.roast_degree(ground_L) if physics.color_k_ref is not None else math.nan,
    )
    hidden = Hidden(
        t=t_all,
        temp_mean=model.temp_mean(Y_all),
        temp_surface=model.temp_surface(Y_all),
        temp_center=model.temp_center(Y_all),
        moisture=model.moisture(Y_all),
        color_L=L,
        energy=model.energy(Y_all),
        color_clock=clocks,
    )
    reason = "" if "first_crack" in times else "dropped before first crack"
    return result(Status.VALID, reason, _events(model, times, states, physics.probe_offset), outcomes, curves, hidden)
