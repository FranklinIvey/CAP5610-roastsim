"""Helpers shared by validation scripts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

import numpy as np

from roastsim.profiles import Profile, Trigger


@dataclass(frozen=True)
class LoggedTimed(Profile):
    """Replay a logged ET curve (linear between points) and end the roast at a fixed time."""

    kind: ClassVar[str] = "logged_timed"
    times: tuple[float, ...]
    temps: tuple[float, ...]
    end: float

    def triggers(self):
        return {"drop": Trigger("time", self.end, terminal=True)}

    def setpoint(self, t, bt, et, events):
        return float(np.interp(t, self.times, self.temps))
