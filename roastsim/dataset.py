"""Generate training roasts: random coffees, roasters and plausible heat profiles.

Each roast samples
- a coffee (--coffee archetypes, the default: one of nine origin/process types in coffees.py, then
  its Gaussian; --coffee independent: each parameter uniform on its own, as v0): moisture, bean size and density, green color, drying and browning speed, and the
  color at which it cracks (first crack fires on color, not temperature; ASSUMPTIONS F2);
  and the heat its beans absorb as they crack (ASSUMPTIONS F3; uniform over
  blocks.CRACK_HEAT_RANGE with --coffee independent);
- a roaster (v0 shop drum): bed efficiency, flow exponent, reaction-heat scale, fan, and its BT
  probe's fixed offset and lag (units of one roaster model; ASSUMPTIONS P1), and its two ET probes'
  offsets and lags (P2);
- a profile shape (ET over time, relative to its starting level) from eleven families,
  smooth, ET slopes at most 20 °C/min (MAX_SLOPE):
    relu          flat, then a straight decline (the spec's profile);
    hump          a rise of 5-30 °C to a peak at 1-4 min, then a straight decline;
    two_stage     flat, a gentle decline, then a steeper one after 6-9 min;
  and curved shapes after Anokye-Bempah 2025's seven roast archetypes (their Table 1)
  and roasting practice (Rao: declining rate of rise, "crash" and "flick"):
    front_loaded  "fast start": high charge, heat decaying exponentially;
    back_loaded   "slow start": low start, heat rising and levelling off;
    crash         "negative RoR": steady, then a smooth 20-50 °C cut near first crack;
    flick         "exaggerated flick": decaying heat, then a smooth late rise of 10-25 °C;
    baked         "extended Maillard": high early, a low plateau mid-roast, partial recovery;
  and, for the variety of Anokye-Bempah's Fig. 1 (BT curves that run straight, bend
  upward, stall and cross):
    slow_start    low charge, ET climbing 40-90 °C through the roast (straight/upward BT);
    stall         a deep smooth cut mid-roast, then recovery (BT plateaus, then rises);
    random_spline a shape-preserving spline through a 4-8 knot random walk (± 18 °C per
                  step): any smooth mix of rises and falls;
- a starting ET level, uniform over the levels that keep the whole curve in 185-290 °C;
- a drop: displayed probe BT over DROP_RANGE, log-uniform above DROP_LOG_FLOOR (more light drops).
One simulation per draw; a draw is kept only if the roast drops within 7-16 min and its
ground color lands in the target range (target.L_LIGHT to L_DARK). About 3-4 draws per
kept roast; solving the level for a target time instead cost ~7x more (LOG.md).
--balance fills equal quotas in each tenth of roast_degree while generating (each worker
keeps drawing, and keeps a roast only if its tenth isn't full), so n_valid >= n, exactly flat.

Target: outcomes.roast_degree, ground L* after the drop scaled to [0, 1] (target.py).
Color uses one global calibration, blocks.COLOR_K_REF (validation/color_two_point.py).

Targets (TARGETS): roast_degree (ground color after the drop, 0-1, target.py), roast_loss
(mass fraction lost: water + dry matter burned off, blocks.organic_loss) and
development_time (s from first crack to drop; 0 if dropped before first crack).

Output in OUT/: curves.npz (CURVES: bt, et1 (inlet gas probe), et2 (exhaust probe), ror, on a 1 s
grid, padded with 0 after the drop, so `length`
is the mask; ror is 0 for its first 15 s window, where it is undefined; no NaN anywhere;
target_* arrays) and roasts.jsonl (one JSON object per roast: inputs, events, outcomes,
targets).

Usage: python -m roastsim.dataset --n 1000 --out runs/demo [--seed 0] [--workers N] [--noise 0.3] [--balance]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

from . import blocks, coffees
from .io import Bean, Method, Physics, Settings, Status
from .profiles import PiecewiseProfile, profile_to_dict
from .simulate import simulate
from .target import L_DARK, L_LIGHT

# --- sampling ranges -------------------------------------------------------------
MOISTURE_WB = (9.0, 13.0)  # %, green coffee is traded at 10-12 % wb (Anokye-Bempah 2025: 10.5 ± 0.5)
BEAN_VOLUME = (110.0, 190.0)  # mm³, around the measured 143.6 (Bustos-Vanegas 2025); small to large screens
BEAN_DENSITY = (1150.0, 1350.0)  # kg/m³ intrinsic, around 1279
INITIAL_L = (60.0, 64.0)  # green coffee ground L* (spec; Anokye-Bempah: 62.4 ± 2.6 at color change)
GAS_FLOW = blocks.GAS_FLOW_RANGE  # kg gas / (kg green · min), shop drum
# First crack by color (ASSUMPTIONS F2): each coffee's crack color ~ N(29.7, CRACK_L_SD), clipped
# to ±CRACK_L_CLIP. Anokye-Bempah's 1.9 sd also holds when the roaster judged crack; half to the coffee.
CRACK_L_SD = 1.0
CRACK_L_CLIP = 2.5
# One roaster model, many physical units (ASSUMPTIONS P1): each roast's machine has a fixed BT
# probe offset ~ N(0, PROBE_OFFSET_SD) clipped to ±PROBE_OFFSET_CLIP (type K class 2 tolerance is
# ±2.5 °C at 200 °C, IEC 60584-1) and probe lag K = 0.02 /s × exp(N(0, PROBE_K_LOG_SD)), clipped
# to PROBE_K_RANGE (insertion depth and bean contact; Vosloo's drum fitted 0.016).
PROBE_OFFSET_SD, PROBE_OFFSET_CLIP = 1.5, 3.0
PROBE_K_LOG_SD, PROBE_K_RANGE = 0.1, (0.016, 0.025)
# Environment probes (ASSUMPTIONS P2), per unit: ET1 (inlet gas) lag 10 s × exp(N(0, 0.1)), ET2
# (exhaust) lag 30 s × exp(N(0, 0.2)), clipped to the ranges; offsets as the BT probe's.
ET1_TAU, ET1_TAU_LOG_SD, ET1_TAU_RANGE = 10.0, 0.1, (8.0, 12.5)
ET2_TAU, ET2_TAU_LOG_SD, ET2_TAU_RANGE = 30.0, 0.2, (20.0, 45.0)
# Share of the exhaust that passed through the beans (probe placement), uniform: sets ET2's dip.
ET2_BED_SHARE_RANGE = (0.25, 0.55)
ET_LIMITS = (185.0, 290.0)  # °C, ET must stay inside (inlet gas, shop drum: Vosloo 197-222; spec 200-280)
# Drop: displayed probe BT drawn uniformly over DROP_RANGE (user, 2026-10-28: sample drops
# evenly; colour need not be exactly flat, subsample or --balance if it must be). The range spans
# kept roasts' colours: about roast_degree 0 at 165 °C and 1 at 232 °C (median, v0 trial; LOG.md);
# the colour filter (L_DARK-L_LIGHT) rejects what falls outside.
DROP_RANGE = (165.0, 235.0)  # °C
# Drawn log-uniform in (drop - DROP_LOG_FLOOR): more light drops, because color levels off at high
# drops. A floor of 155 °C gives a nearly even color spread (roast_degree tenths within 1.3x);
# None draws drops uniformly (LOG 2026-10-28).
DROP_LOG_FLOOR = 155.0


def sample_drop(rng) -> float:
    lo, hi = DROP_RANGE
    if DROP_LOG_FLOOR is None:
        return float(rng.uniform(lo, hi))
    return float(DROP_LOG_FLOOR + _log_uniform(rng, lo - DROP_LOG_FLOOR, hi - DROP_LOG_FLOOR))
ROAST_TIME = (420.0, 960.0)  # s, accepted drop times: 7-16 min (Anokye-Bempah 2025 roasted for 16 min)
# BT probe reading at charge: the preheated drum, not the charge ET (the spec's default).
# A preheated Kaleido M2's probe reads ~190 °C at charge, Vosloo's Genio 6 ~170 °C.
PROBE_START = (170.0, 220.0)  # °C
HORIZON = 1020.0  # s, profile defined to here (past the longest roast), flat after
FAMILIES = ("relu", "hump", "two_stage", "front_loaded", "back_loaded", "crash", "flick", "baked",
            "slow_start", "stall", "random_spline")
FAMILY_WEIGHTS = {f: 1.0 for f in FAMILIES}  # relative draw frequency
MAX_SLOPE = 20.0  # °C/min, steepest ET change allowed anywhere (a fast heat cut, not a jump)
GRID_DT = 15.0  # s, knot spacing for the curved families
MAX_TRIES = 100


def _sigmoid(t, center, width):
    return 1.0 / (1.0 + np.exp(-(t - center) / width))


def _log_uniform(rng, lo, hi):
    return float(np.exp(rng.uniform(np.log(lo), np.log(hi))))


def sample_bean(rng) -> Bean:
    w = rng.uniform(*MOISTURE_WB) / 100
    return Bean(moisture=float(w / (1 - w)), volume=_log_uniform(rng, *BEAN_VOLUME),
                density=float(rng.uniform(*BEAN_DENSITY)), initial_L=float(rng.uniform(*INITIAL_L)))


def sample_physics(rng, member: int) -> Physics:
    return Physics(
        member_id=f"m{member}",
        bed_efficiency=float(rng.uniform(*blocks.BED_EFFICIENCY_RANGE)),
        flow_exponent=float(rng.uniform(*blocks.FLOW_EXPONENT_RANGE)),
        reaction_scale=float(rng.uniform(0.0, 1.0)),
        drying_scale=_log_uniform(rng, *blocks.DRYING_SCALE_RANGE),
        color_scale=_log_uniform(rng, *blocks.COLOR_SCALE_RANGE),
        color_k_ref=blocks.COLOR_K_REF,
        first_crack_L=float(blocks.FIRST_CRACK_L + np.clip(rng.normal(0, CRACK_L_SD), -CRACK_L_CLIP, CRACK_L_CLIP)),
        crack_heat=float(rng.uniform(*blocks.CRACK_HEAT_RANGE)),
        probe_offset=_probe_offset(rng),
        probe_K=float(np.clip(Physics.probe_K * np.exp(rng.normal(0, PROBE_K_LOG_SD)), *PROBE_K_RANGE)),
        et_probe_K=1.0 / float(np.clip(ET1_TAU * np.exp(rng.normal(0, ET1_TAU_LOG_SD)), *ET1_TAU_RANGE)),
        et_probe_offset=_probe_offset(rng),
        et2_K=1.0 / float(np.clip(ET2_TAU * np.exp(rng.normal(0, ET2_TAU_LOG_SD)), *ET2_TAU_RANGE)),
        et2_offset=_probe_offset(rng),
        et2_bed_share=float(rng.uniform(*ET2_BED_SHARE_RANGE)),
    )


def _probe_offset(rng) -> float:
    return float(np.clip(rng.normal(0, PROBE_OFFSET_SD), -PROBE_OFFSET_CLIP, PROBE_OFFSET_CLIP))


COFFEE_MODES = ("archetypes", "independent")


def sample_coffee_physics(rng, member: int, coffee: str = "archetypes") -> tuple[Bean, Physics, str]:
    """A coffee and a roaster. "archetypes": an origin/process type and its Gaussian
    (coffees.py); "independent": every coffee parameter uniform on its own (v0's draw)."""
    if coffee == "independent":
        return sample_bean(rng), sample_physics(rng, member), "independent"
    if coffee != "archetypes":
        raise ValueError(f"coffee must be one of {COFFEE_MODES}")
    c = coffees.sample_coffee(rng)
    bean = Bean(moisture=c.moisture_db, volume=c.volume, density=c.density, initial_L=c.initial_L)
    physics = replace(sample_physics(rng, member), drying_scale=c.drying_scale, color_scale=c.color_scale,
                      first_crack_L=c.crack_L, crack_heat=c.crack_heat)
    return bean, physics, c.archetype


def sample_shape(rng, family: str):
    """Knots (times, ET relative to the start) and the parameters that made them."""
    if family == "relu":
        t_r, r = rng.uniform(150, 330), rng.uniform(0, 8)
        knots = [(0, 0), (t_r, 0), (HORIZON, -r * (HORIZON - t_r) / 60)]
        params = dict(ramp_start=t_r, ramp_rate=r)
    elif family == "hump":
        t_p, h, r = rng.uniform(60, 240), rng.uniform(5, 30), rng.uniform(1, 8)
        knots = [(0, 0), (t_p, h), (HORIZON, h - r * (HORIZON - t_p) / 60)]
        params = dict(peak_time=t_p, peak_rise=h, ramp_rate=r)
    elif family == "two_stage":
        t_r, t_2 = rng.uniform(150, 330), rng.uniform(360, 540)
        r1, r2 = rng.uniform(0, 4), rng.uniform(4, 12)
        e2 = -r1 * (t_2 - t_r) / 60
        knots = [(0, 0), (t_r, 0), (t_2, e2), (HORIZON, e2 - r2 * (HORIZON - t_2) / 60)]
        params = dict(ramp_start=t_r, ramp_rate=r1, second_ramp_start=t_2, second_ramp_rate=r2)
    else:
        t = np.arange(0.0, HORIZON + GRID_DT / 2, GRID_DT)
        rel, params = _curved(rng, family, t)
        return t, rel, {k: float(v) for k, v in params.items()}
    times, rel = (np.array(x, float) for x in zip(*knots))
    return times, rel, {k: float(v) for k, v in params.items()}


def _curved(rng, family, t):
    """Smooth shapes after Anokye-Bempah 2025's seven archetypes (Table 1) and roasting
    practice (Rao: declining rate of rise; crash and flick)."""
    if family == "front_loaded":  # "fast start": high charge, decaying heat
        D, tau = rng.uniform(10, 60), rng.uniform(120, 400)
        return -D * (1 - np.exp(-t / tau)), dict(decay=D, tau=tau)
    if family == "back_loaded":  # "slow start": low start, heat rising and levelling off
        R, tau = rng.uniform(10, 40), rng.uniform(150, 400)
        return R * (1 - np.exp(-t / tau)), dict(rise=R, tau=tau)
    if family == "crash":  # "negative RoR": steady, then a large smooth cut near first crack
        r, depth, tc, w = rng.uniform(0, 4), rng.uniform(20, 50), rng.uniform(300, 540), rng.uniform(15, 45)
        return -r * t / 60 - depth * _sigmoid(t, tc, w), dict(ramp_rate=r, cut=depth, cut_time=tc, cut_width=w)
    if family == "flick":  # "exaggerated flick": decaying heat, then a late rise
        D, tau = rng.uniform(10, 40), rng.uniform(150, 400)
        up, tf, w = rng.uniform(10, 25), rng.uniform(360, 600), rng.uniform(15, 45)
        return -D * (1 - np.exp(-t / tau)) + up * _sigmoid(t, tf, w), dict(decay=D, tau=tau, flick=up,
                                                                           flick_time=tf, flick_width=w)
    if family == "slow_start":  # "slow start" (Anokye-Bempah Fig. 1): low charge, heat climbing all roast
        R, tau, power = rng.uniform(40, 90), rng.uniform(300, 900), rng.uniform(0.7, 1.5)
        return R * (1 - np.exp(-(t / tau) ** power)), dict(rise=R, tau=tau, power=power)
    if family == "stall":  # "negative RoR" then recovery: BT plateaus mid-roast, then rises again
        depth, tc, w = rng.uniform(30, 60), rng.uniform(240, 420), rng.uniform(20, 50)
        back, tr = rng.uniform(0.6, 1.2) * depth, tc + rng.uniform(90, 240)
        return -depth * _sigmoid(t, tc, w) + back * _sigmoid(t, tr, w), dict(cut=depth, cut_time=tc, width=w,
                                                                             recovery=back, recovery_time=tr)
    if family == "random_spline":  # anything smooth: a random walk through 4-8 knots, shape-preserving spline
        n = int(rng.integers(4, 9))
        kt = np.r_[0.0, np.sort(rng.uniform(60, HORIZON, n - 2)), HORIZON]
        kv = np.cumsum(np.r_[0.0, rng.normal(0, 18, n - 1)])
        return PchipInterpolator(kt, kv)(t), {f"knot{i}": v for i, v in enumerate(np.r_[kt, kv])}
    if family == "baked":  # "extended Maillard": high early, then a low plateau mid-roast
        depth, tc, w = rng.uniform(20, 50), rng.uniform(150, 300), rng.uniform(20, 60)
        rec = rng.uniform(0, 0.5) * depth  # partial recovery later
        tr = tc + rng.uniform(150, 300)
        return -depth * _sigmoid(t, tc, w) + rec * _sigmoid(t, tr, w), dict(drop=depth, drop_time=tc, width=w,
                                                                            recovery=rec, recovery_time=tr)
    raise ValueError(family)


def _profile(times, rel, base, drop):
    return PiecewiseProfile(times=tuple(float(t) for t in times), temps=tuple(float(base + x) for x in rel),
                            drop_temp=drop)


def one_roast(seed: int, method: Method, coffee: str = "archetypes", family: str | None = None):
    """Draw until a roast fits every constraint; returns (record, curves, tries).

    family forces the profile family. Without it a seed always gives the same roast; with it the
    coffee and roaster can differ, since every rejected try redraws them and families reject
    differently.
    """
    rng = np.random.default_rng(seed)
    w = np.array([FAMILY_WEIGHTS[f] for f in FAMILIES])
    drawn = FAMILIES[int(rng.choice(len(FAMILIES), p=w / w.sum()))]
    if family is not None and family not in FAMILIES:
        raise ValueError(f"family must be one of {FAMILIES}")
    family = family or drawn
    for tries in range(1, MAX_TRIES + 1):
        bean, physics, coffee_type = sample_coffee_physics(rng, seed, coffee)
        gas_flow = float(rng.uniform(*GAS_FLOW))
        times, rel, params = sample_shape(rng, family)
        lo, hi = ET_LIMITS[0] - rel.min(), ET_LIMITS[1] - rel.max()
        if hi <= lo:  # the shape spans more than the allowed ET range
            continue
        if np.max(np.abs(np.diff(rel) / np.diff(times))) * 60 > MAX_SLOPE:
            continue
        drop = sample_drop(rng)
        base = float(rng.uniform(lo, hi))
        settings = Settings(gas_flow, _profile(times, rel, base, drop))
        run_method = replace(method, probe_start_temp=float(rng.uniform(*PROBE_START)))
        r = simulate(bean, settings, physics, run_method)
        if (r.status is Status.VALID and ROAST_TIME[0] <= r.events.drop.time <= ROAST_TIME[1]
                and L_DARK <= r.outcomes.ground_L <= L_LIGHT):
            break
    else:
        return None, None, tries
    ev = {k: (None if v is None else v["time"]) for k, v in asdict(r.events).items() if k != "triggers"}
    rec = dict(seed=seed, family=family, coffee=coffee_type, shape=params, base_et=base, probe_start=run_method.probe_start_temp,
               tries=tries,
               bean=asdict(bean), physics={k: v for k, v in asdict(physics).items() if k != "color"},
               gas_flow=gas_flow, profile=profile_to_dict(settings.profile), events=ev,
               outcomes=_finite(asdict(r.outcomes)), targets=targets(r))
    # RoR is undefined for its first window (logs.rate_of_rise gives NaN); stored as 0.
    return rec, (r.curves.bt, r.curves.et, r.curves.et2, np.nan_to_num(r.curves.ror, nan=0.0)), tries


TARGETS = ("roast_degree", "roast_loss", "development_time")
# Arrays in curves.npz, in one_roast's order: bean probe, inlet-gas probe (ET1), exhaust probe
# (ET2), BT rate of rise.
CURVES = ("bt", "et1", "et2", "ror")


def targets(r) -> dict:
    """Training targets. development_time is 0 for a roast dropped before first crack."""
    o = r.outcomes
    fc = r.events.first_crack is not None
    return dict(roast_degree=o.roast_degree, roast_loss=o.roast_loss,
                development_time=float(o.development_time) if fc else 0.0, reached_first_crack=fc)


def _finite(d):
    return {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in d.items()}


SEED_BLOCK = 1_000_000_000  # random seeds owned by one dataset seed
WORKER_BLOCK = 1_000_000  # seeds one balanced worker may draw from
BINS = 10  # roast_degree tenths, for --balance quotas and the summary histogram


def _bin(rec):
    return min(int(rec["outcomes"]["roast_degree"] * BINS), BINS - 1)


def _work(args):
    """Plain: one roast per seed. Balanced: draw from consecutive seeds until each
    roast_degree tenth holds `quota` roasts, keeping a roast only if its tenth isn't full."""
    seeds, method, quota, coffee = args
    if quota is None:
        return [one_roast(s, method, coffee) for s in seeds]
    counts, out, s = [0] * BINS, [], seeds[0]
    while min(counts) < quota:
        rec, cur, tries = one_roast(s, method, coffee)
        s += 1
        if rec is not None and counts[_bin(rec)] < quota:
            counts[_bin(rec)] += 1
            out.append((rec, cur, tries))
    return out


def worker_starts(seed: int, workers: int) -> list[int]:
    """First random seed of each balanced worker; blocks never overlap across dataset seeds."""
    if workers * WORKER_BLOCK > SEED_BLOCK:
        raise ValueError(f"at most {SEED_BLOCK // WORKER_BLOCK} workers")
    return [seed * SEED_BLOCK + w * WORKER_BLOCK for w in range(workers)]


def generate(n: int, out: Path, seed: int = 0, workers: int | None = None, noise: float = 0.0,
             balanced: bool = False, coffee: str = "archetypes"):
    out.mkdir(parents=True, exist_ok=True)
    method = Method(noise_sd=noise, seed=seed, max_time=ROAST_TIME[1] + 30)
    workers = workers or os.cpu_count() or 1
    # Seed blocks: dataset seed s owns [s * SEED_BLOCK, (s + 1) * SEED_BLOCK); balanced worker w
    # draws from its own WORKER_BLOCK inside it. (Before, seed s's worker 15 started on seed
    # s+1's worker 5, so balanced datasets from consecutive seeds shared roasts.)
    base = seed * SEED_BLOCK
    if balanced:  # each worker fills quotas from its own seed block
        quota = math.ceil(n / (workers * BINS))
        chunks = [([s], method, quota, coffee) for s in worker_starts(seed, workers)]
    else:
        seeds = list(range(base, base + n))
        chunks = [(seeds[i::workers], method, None, coffee) for i in range(workers)]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        results = [x for chunk in ex.map(_work, chunks) for x in chunk]
    results.sort(key=lambda x: (x[0] or {}).get("seed", math.inf))
    ok = [(rec, cur) for rec, cur, _ in results if rec is not None]
    T = max(len(c[0]) for _, c in ok)
    # Padded with 0 after each roast's drop; `length` is the mask (no NaN anywhere: v1, user's choice).
    arr = {k: np.zeros((len(ok), T), dtype=np.float32) for k in CURVES}
    lengths = np.zeros(len(ok), dtype=np.int32)
    with open(out / "roasts.jsonl", "w") as f:
        for i, (rec, cur) in enumerate(ok):
            rec["index"] = i
            f.write(json.dumps(rec) + "\n")
            lengths[i] = len(cur[0])
            for k, x in zip(CURVES, cur):
                arr[k][i, :len(x)] = x
    tgt = {f"target_{k}": np.array([rec["targets"][k] for rec, _ in ok], dtype=np.float32) for k in TARGETS}
    np.savez_compressed(out / "curves.npz", t=np.arange(T, dtype=np.float32) * method.log_dt, length=lengths,
                        **arr, **tgt)
    tries = np.array([t for _, _, t in results])
    summary = dict(n_requested=n, n_valid=len(ok), seconds=time.time() - t0, workers=workers,
                   mean_tries=float(tries.mean()), gave_up=int(sum(r is None for r, _, _ in results)), seed=seed,
                   noise_sd=noise, balanced=balanced, coffee=coffee,
                   roast_degree_hist=np.bincount([_bin(rec) for rec, _ in ok], minlength=BINS).tolist())
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--out", type=Path, default=Path("runs/demo"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--noise", type=float, default=0.0, help="Gaussian noise on logged BT/ET, °C")
    ap.add_argument("--balance", action="store_true", help="fill equal quotas per roast_degree tenth while generating")
    ap.add_argument("--coffee", choices=COFFEE_MODES, default="archetypes",
                    help="archetypes: origin/process types (coffees.py); independent: v0's uniform draws")
    a = ap.parse_args()
    print(json.dumps(generate(a.n, a.out, a.seed, a.workers, a.noise, a.balance, a.coffee), indent=2))


if __name__ == "__main__":
    main()
