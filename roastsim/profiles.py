"""ET setpoint profiles: what the roaster asks the air temperature to be.

A profile is evaluated inside every right-hand-side call, so ``setpoint`` must
be a pure function of its arguments. ODE solvers evaluate trial points out of
time order and reject steps; a profile that latched state would be corrupted.
Anything a profile needs to remember (when BT crossed 150 °C, say) it declares
as a ``Trigger``. The simulator turns triggers into exact solver events and
passes the crossing times back in ``events``.

Triggers fire once, on an upward crossing. A terminal trigger ends the roast;
every profile needs one, named "drop".
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar, Literal

import numpy as np


@dataclass(frozen=True)
class Trigger:
    signal: Literal["bt", "et", "time"]  # probe BT °C, ET °C, or time since charge s
    threshold: float
    terminal: bool = False


class Profile:
    kind: ClassVar[str]

    def triggers(self) -> dict[str, Trigger]:
        raise NotImplementedError

    def setpoint(self, t: float, bt: float, et: float | None, events: Mapping[str, float]) -> float:
        """ET setpoint, °C.

        t       time since charge, s
        bt      probe bean temperature, °C (what a roaster sees, not true bean temperature)
        et      measured ET, °C; None in v0/v1, where ET is the setpoint itself
        events  trigger name -> time it fired, s, for triggers fired so far
        """
        raise NotImplementedError


@dataclass(frozen=True)
class ReluProfile(Profile):
    """Flat at charge_temp until BT crosses ramp_start_temp, then a straight decline."""

    kind: ClassVar[str] = "relu"

    charge_temp: float  # ET_0, °C
    ramp_rate: float  # r, °C/min, positive = falling
    drop_temp: float  # T_drop, probe BT that ends the roast, °C
    ramp_start_temp: float = 150.0  # T_DE, probe BT, °C

    def triggers(self) -> dict[str, Trigger]:
        return {
            "ramp_start": Trigger("bt", self.ramp_start_temp),
            "drop": Trigger("bt", self.drop_temp, terminal=True),
        }

    def setpoint(self, t, bt, et, events):
        if "ramp_start" not in events:
            return self.charge_temp
        return self.charge_temp - self.ramp_rate / 60.0 * (t - events["ramp_start"])


@dataclass(frozen=True)
class PiecewiseProfile(Profile):
    """Linear interpolation through (time, ET) knots; held flat past the last knot.

    A few knots is the comparison set's 3-4 segment profile; one knot per second
    replays a logged Artisan ET curve.
    """

    kind: ClassVar[str] = "piecewise"

    times: tuple[float, ...]  # s since charge, increasing, first = 0
    temps: tuple[float, ...]  # °C
    drop_temp: float  # probe BT that ends the roast, °C

    def __post_init__(self):
        if len(self.times) != len(self.temps) or len(self.times) < 1:
            raise ValueError("times and temps must be non-empty and the same length")
        if self.times[0] != 0.0 or np.any(np.diff(self.times) <= 0):
            raise ValueError("times must start at 0 and strictly increase")

    @property
    def charge_temp(self) -> float:
        return self.temps[0]

    def triggers(self) -> dict[str, Trigger]:
        return {"drop": Trigger("bt", self.drop_temp, terminal=True)}

    def setpoint(self, t, bt, et, events):
        return float(np.interp(t, self.times, self.temps))


PROFILES: dict[str, type[Profile]] = {p.kind: p for p in (ReluProfile, PiecewiseProfile)}


def profile_to_dict(p: Profile) -> dict:
    d = {"kind": p.kind}
    d.update({k: list(v) if isinstance(v, tuple) else v for k, v in p.__dict__.items()})
    return d


def profile_from_dict(d: dict) -> Profile:
    d = dict(d)
    cls = PROFILES[d.pop("kind")]
    return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in d.items()})
