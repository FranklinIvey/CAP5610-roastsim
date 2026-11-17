"""Per-ensemble-member calibration against published targets."""

from __future__ import annotations

import numpy as np

from . import blocks
from .io import RoastResult


def color_k_ref(result: RoastResult, target: float = blocks.FIRST_CRACK_L) -> float:
    """k_ref that puts this roast's ground L* at first crack on target (29.7, Anokye-Bempah 2025).

    Works on an uncalibrated roast: color doesn't feed back into temperature, so
    the clock history is the same whatever k_ref turns out to be.
    """
    h, fc = result.hidden, result.events.first_crack
    if h is None or fc is None:
        raise ValueError("reference roast needs hidden truth and a first crack")
    upto = h.t < fc.time
    at_fc = np.stack([[np.interp(fc.time, h.t, h.color_clock[:, s, j]) for j in range(h.color_clock.shape[2])]
                      for s in range(h.color_clock.shape[1])])
    clocks = np.concatenate([h.color_clock[upto], at_fc[None]])
    masses = _shell_masses(result)
    return blocks.calibrate_k_ref(clocks, masses, result.bean.initial_L, result.physics.color, target)


def _shell_masses(result: RoastResult) -> np.ndarray:
    from .simulate import MODELS
    m = result.method
    return MODELS[m.version](result.bean, result.physics, m, result.settings.gas_flow).shell_masses
