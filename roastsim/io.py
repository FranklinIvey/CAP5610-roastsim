"""Simulator input/output contract, shared by every model version (v0, v1, v2).

One call is ``simulate(bean, settings, physics, method) -> RoastResult``.
Inputs are four frozen dataclasses, split by who owns them:

- ``Bean``      what goes into the drum (model input)
- ``Settings``  what the roaster chooses: fan speed and an ET profile
- ``Physics``   one ensemble member's sampled parameters (fixed per "roaster")
- ``Method``    run configuration: version, event thresholds, solver, logging

The generative model's outputs (fan, ramp rate, drop temperature) become
``Settings`` through ``relu.relu_settings``, which also solves the charge
temperature. The simulator itself accepts any ``Profile``.

Units are fixed and written next to every field. Temperatures are °C, times
are seconds, moisture is kg water per kg dry matter (dry basis), and ET ramp
rates are °C/min because that is how roasters talk about them.

Per-shell arrays always have shape (n_t, n_shells); v0 is n_shells = 1, so
downstream code never branches on version.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal

import numpy as np

from .profiles import Profile, profile_from_dict, profile_to_dict

Version = Literal["v0", "v1", "v2"]


# --- Inputs -----------------------------------------------------------------


@dataclass(frozen=True)
class Bean:
    moisture: float = 0.115  # X0, kg/kg dry basis; published 0.10-0.13
    density: float = 1279.0  # green intrinsic density, kg/m³
    volume: float = 143.6  # green single-bean volume, mm³
    batch_mass: float = 0.1  # green batch mass, kg (only used by v2)
    initial_L: float = 62.0  # ground L* of green coffee; published 60-64


@dataclass(frozen=True)
class Settings:
    gas_flow: float  # fan: roaster gas through the drum, kg gas per kg green beans per minute
    profile: Profile  # ET setpoint, including the drop condition


@dataclass(frozen=True)
class ColorModel:
    # Fitted to two milestones, L* 29.74 at first crack and 19.96 at second crack, over roasts
    # of different speeds (validation/color_two_point.py; Anokye-Bempah 2025). The spec's
    # 2nd order, E_a 145.9, no floor, reached L* ~6 at second crack.
    order: float = 3.0  # n in dL/dt = -k (L - floor)^n
    activation_energy: float = 158.4  # E_a, kJ/mol
    floor: float = 15.0  # L* approached but never passed; end of roast measured 17.2 ± 1.6
    # Two-stage first-order variant (Wang & Lim 2014): switch E_a at this L*.
    switch_L: float | None = None
    activation_energy_late: float | None = None


@dataclass(frozen=True)
class Physics:
    member_id: str = "default"
    # Block 1. "batch": Schwartzberg's gas-flow-limited bean bed, heat = G·Cg·E/(1-E)·(ET - T_s).
    # "single_bean": the Bustos-Vanegas single-bean h table, for the spec's single-bean validation only.
    heat_model: Literal["batch", "single_bean"] = "batch"
    bed_efficiency: float = 0.72  # E at the reference gas flow, per roaster; drums 0.72-0.975 (blocks.BED_EFFICIENCY_RANGE)
    # U ∝ G^a; sample blocks.FLOW_EXPONENT_RANGE (evidence and reasoning there).
    flow_exponent: float = 0.7
    # Which gas temperature the logged ET is: "inlet" (gas entering the drum, as every published
    # batch model uses; a shop drum's inlet runs ~200-220 °C, Vosloo 2017) or "outlet" (gas
    # leaving the bean pile). Depends on probe placement, so it is a per-roaster setting.
    et_location: Literal["outlet", "inlet"] = "inlet"
    h_scale: float = 1.0  # single_bean only: c, multiplies the h table; 1.16-1.56 for v1 shells
    eta_A: float = 0.0  # single_bean only: lumped-gradient correction; 0.01-1 when used
    conductivity: float = 0.11  # k, W/(m·K); 0.08-0.14
    latent_heat: float = 2530.0  # λ, kJ/kg; 2300-2760
    reaction_scale: float = 1.0  # s_r, 0-1
    drying_scale: float = 1.0  # per-coffee drying-rate multiplier; sampled over blocks.DRYING_SCALE_RANGE
    color: ColorModel = field(default_factory=ColorModel)
    color_k_ref: float | None = None  # set by calibration (L* = 29.7 at first crack)
    color_scale: float = 1.0  # per-coffee browning-speed multiplier on color_k_ref; blocks.COLOR_SCALE_RANGE
    first_crack_temp: float = 190.0  # T_FC, true bean temperature, °C; 175-200
    first_crack_basis: Literal["mean", "center"] = "mean"
    # Crack by color: if set, first crack fires when ground L* falls to this value instead of at
    # first_crack_temp, so the crack temperature follows from the coffee's browning speed.
    # Anokye-Bempah 2025: 29.74 ± 1.9 at first crack across origins and profiles. Needs color_k_ref.
    first_crack_L: float | None = None
    # Heat the crack absorbs, kJ per kg dry matter, spread over the batch's crack (blocks.crack_rate).
    # Needs first_crack_L. Literature disagrees ~10x: blocks.CRACK_HEAT_RANGE.
    crack_heat: float = 0.0
    probe_K: float = 0.02  # probe lag, 1/s; fitted 0.016 shop drum (Vosloo), 0.021-0.063 thin TCs (Al-Shemmeri)
    # Fixed error of this machine's BT probe, °C: everything the roaster sees (logged BT, events,
    # BT triggers such as the drop) is the lagged reading plus this. Method.probe_start_temp is
    # the displayed reading. Units of one roaster model differ by ~±2 °C (ASSUMPTIONS P1).
    probe_offset: float = 0.0
    # Environment probes (logged only; they never feed the physics, ASSUMPTIONS P2). ET1 reads the
    # inlet gas through a fast probe; ET2 reads the gas leaving the beans, buffered by the drum, air
    # and probe (lag 1/et2_K s). Each has this unit's fixed offset, °C.
    et_probe_K: float = 0.1  # 1/s
    et_probe_offset: float = 0.0
    et2_K: float = 1.0 / 30.0  # 1/s
    et2_offset: float = 0.0
    # Share of the exhaust that passed through the beans; the rest bypassed them. Sets the depth of
    # ET2's dip at charge (rough calibration to a 30-60 °C dip, ASSUMPTIONS P2).
    et2_bed_share: float = 0.4


@dataclass(frozen=True)
class Method:
    version: Version = "v0"
    n_shells: int = 1  # forced to 1 for v0; spec default 10 for v1
    # t_DE*, s. The spec suggested 240-330 s; with measured drying and probe lag a shop drum
    # reaches probe 150 °C later (Vosloo 2017: ~395 s), and 360 s is mid-way in the feasible window.
    dry_end_target: float = 360.0
    dry_end_temp: float = 150.0  # T_DE, probe BT threshold, °C
    charge_bounds: tuple[float, float] = (200.0, 280.0)  # ReLU ET_0 search range, °C
    bean_start_temp: float = 20.0  # beans at charge, °C
    probe_start_temp: float | None = None  # BT probe at charge, °C; None = charge ET (spec)
    max_time: float = 1200.0  # fail-safe: no drop by now -> unreachable
    max_bean_temp: float = 260.0  # fail-safe: invalid above this
    log_dt: float = 1.0  # logged-curve sample period, s
    # Rate-of-rise window, s: Artisan's 'delta span' (default 1 s, up to 30 s; users commonly set
    # 15-30 s). 15 s since v1 (was 30): more responsive, and noisier on noisy BT.
    ror_window: float = 15.0
    noise_sd: float = 0.0  # Gaussian noise on logged BT/ET, °C
    seed: int | None = None


# --- Outputs ----------------------------------------------------------------


class Status(str, Enum):
    VALID = "valid"
    UNREACHABLE = "unreachable"  # no ET_0 in bounds hits t_DE*, or no drop by max_time
    FAILED = "failed"  # bean overheated, solver error, ...


@dataclass
class Event:
    time: float  # s since charge
    probe_bt: float  # what the roaster sees, °C


@dataclass
class Events:
    """Standard milestones, logged for every profile, plus the profile's own triggers."""

    turning_point: Event | None = None
    dry_end: Event | None = None  # probe BT crosses method.dry_end_temp
    first_crack: Event | None = None
    drop: Event | None = None  # the profile's terminal "drop" trigger
    triggers: dict[str, Event] = field(default_factory=dict)


@dataclass
class Curves:
    """What an Artisan log contains. The only curves a model may see."""

    t: np.ndarray  # s, spaced log_dt
    bt: np.ndarray  # probe bean temperature, °C
    et: np.ndarray  # ET1: inlet gas probe, °C (commanded inlet gas, lagged, plus the unit's offset)
    ror: np.ndarray  # rate of rise of bt, °C/min
    et2: np.ndarray | None = None  # ET2: exhaust probe, gas that has passed over the beans, °C


@dataclass
class Hidden:
    """True state for analysis. Never a model input."""

    t: np.ndarray
    temp_mean: np.ndarray  # mass-weighted, °C
    temp_surface: np.ndarray
    temp_center: np.ndarray
    moisture: np.ndarray  # (n_t, n_shells), kg/kg
    color_L: np.ndarray  # (n_t, n_shells)
    energy: dict[str, np.ndarray] = field(default_factory=dict)  # cumulative J per bean, per term
    # Arrhenius color clock, (n_t, n_shells, n_clocks). L* follows from it in closed
    # form for any k_ref (blocks.lightness), so a roast can be recolored without rerunning.
    color_clock: np.ndarray | None = None


@dataclass
class Outcomes:
    """Final quality. The generative model's targets are ground_L and development_time."""

    ground_L: float
    development_time: float  # drop - first crack, s
    whole_L: float
    delta_L: float  # ground - whole
    a_star: float
    b_star: float
    final_moisture: float  # kg/kg dry basis
    roast_loss: float | None = None  # mass fraction lost: water + organic (blocks.roast_loss)
    organic_loss: float = float("nan")  # dry matter burned off, fraction of green dry matter (blocks.organic_loss)
    first_crack_L: float = float("nan")  # ground L* at first crack; validation target 29.7
    first_crack_temp: float = float("nan")  # true mean bean temperature at first crack, °C
    total_time: float = float("nan")  # s
    development_ratio: float = float("nan")  # analysis only
    roast_progress: float = float("nan")  # 0 at first crack, 1 at second crack (target.roast_progress)
    roast_degree: float = float("nan")  # 0 at L* 35, 1 at L* 17 (target.roast_degree); nan if color uncalibrated


@dataclass
class RoastResult:
    status: Status
    reason: str  # empty when valid
    bean: Bean
    settings: Settings
    physics: Physics
    method: Method
    sim_calls: int  # simulator calls spent, including any ET_0 solve
    events: Events
    outcomes: Outcomes | None
    curves: Curves | None
    hidden: Hidden | None

    def to_dict(self) -> dict[str, Any]:
        return _encode(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RoastResult:
        def opt(kls, v):
            return None if v is None else kls(**{k: _decode_arrays(x) for k, x in v.items()})

        ev = dict(d["events"])
        trig = {k: Event(**v) for k, v in ev.pop("triggers").items()}
        phys = dict(d["physics"])
        phys["color"] = ColorModel(**phys["color"])
        meth = dict(d["method"])
        meth["charge_bounds"] = tuple(meth["charge_bounds"])
        return cls(
            status=Status(d["status"]),
            reason=d["reason"],
            bean=Bean(**d["bean"]),
            settings=Settings(d["settings"]["gas_flow"], profile_from_dict(d["settings"]["profile"])),
            physics=Physics(**phys),
            method=Method(**meth),
            sim_calls=d["sim_calls"],
            events=Events(**{k: None if v is None else Event(**v) for k, v in ev.items()}, triggers=trig),
            outcomes=opt(Outcomes, d["outcomes"]),
            curves=opt(Curves, d["curves"]),
            hidden=opt(Hidden, d["hidden"]),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_json(cls, s: str) -> RoastResult:
        return cls.from_dict(json.loads(s))


def _encode(obj: Any) -> Any:
    if isinstance(obj, Profile):
        return profile_to_dict(obj)
    if dataclasses.is_dataclass(obj):
        return {f.name: _encode(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, np.ndarray):
        return {"__ndarray__": obj.tolist(), "shape": list(obj.shape)}
    if isinstance(obj, dict):
        return {k: _encode(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_encode(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


def _decode_arrays(v: Any) -> Any:
    if isinstance(v, dict):
        if "__ndarray__" in v:
            return np.asarray(v["__ndarray__"], dtype=float).reshape(v["shape"])
        return {k: _decode_arrays(x) for k, x in v.items()}
    return v
