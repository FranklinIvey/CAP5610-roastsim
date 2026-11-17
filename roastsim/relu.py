"""ReLU strategy: the generative model's three outputs -> Settings.

The charge temperature ET_0 is solved, not chosen: it is the ET_0 in
method.charge_bounds at which probe BT reaches method.dry_end_temp at
method.dry_end_target. ET is flat before dry end, so the solve depends only on
the bean, the fan and the physics, and is cached across every ramp rate and
drop temperature. Unreachable beans are cached too: they are data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from scipy.optimize import brentq

from . import simulate as _sim
from .io import Bean, Events, Method, Physics, RoastResult, Settings, Status
from .profiles import ReluProfile


@dataclass(frozen=True)
class ChargeSolve:
    charge_temp: float  # °C; nan when unreachable
    sim_calls: int  # simulator calls the solve took (reported on every record, cached or not)
    reason: str = ""  # why unreachable; empty when solved


def relu_roast(
    bean: Bean, physics: Physics, method: Method, gas_flow: float, ramp_rate: float, drop_temp: float
) -> RoastResult:
    """Solve ET_0, then run the roast. Unreachable beans come back as a result, not an error."""
    solve = solve_charge_temp(bean, physics, method, gas_flow)
    profile = ReluProfile(solve.charge_temp, ramp_rate, drop_temp, ramp_start_temp=method.dry_end_temp)
    settings = Settings(gas_flow, profile)
    if solve.reason:
        return RoastResult(
            status=Status.UNREACHABLE, reason=solve.reason, bean=bean, settings=settings,
            physics=physics, method=method, sim_calls=solve.sim_calls,
            events=Events(), outcomes=None, curves=None, hidden=None,
        )
    result = _sim.simulate(bean, settings, physics, method)
    result.sim_calls += solve.sim_calls
    return result


@lru_cache(maxsize=4096)
def solve_charge_temp(bean: Bean, physics: Physics, method: Method, gas_flow: float) -> ChargeSolve:
    seen: dict[float, float] = {}  # brentq re-evaluates the bracket ends; each call is a real roast

    def miss(et0: float) -> float:
        # Seconds late (positive) or early (negative); decreasing in ET_0.
        # +inf: dry end never reached. -inf: beans overheated first (far too hot, not too slow).
        if et0 not in seen:
            probe = ReluProfile(et0, 0.0, drop_temp=method.dry_end_temp, ramp_start_temp=method.dry_end_temp)
            r = _sim.simulate(bean, Settings(gas_flow, probe), physics, method)
            if r.status is Status.VALID and r.events.drop:
                seen[et0] = r.events.drop.time - method.dry_end_target
            else:
                seen[et0] = -math.inf if r.reason == "overheat" else math.inf
        return seen[et0]

    lo, hi = method.charge_bounds
    f_hi = miss(hi)
    if f_hi > 0:
        return ChargeSolve(math.nan, len(seen), f"dry end after {method.dry_end_target:g} s even at ET_0 = {hi:g} °C")
    f_lo = miss(lo)
    if f_lo < 0:
        return ChargeSolve(math.nan, len(seen), f"dry end before {method.dry_end_target:g} s even at ET_0 = {lo:g} °C")
    # brentq needs finite values: never reaching dry end counts as an hour late, overheating
    # as an hour early.
    f = lambda x: max(min(miss(x), 3600.0), -3600.0)
    root = brentq(f, lo, hi, xtol=0.05)
    return ChargeSolve(root, len(seen))
