"""Log processing applied identically to simulated and real (Artisan) curves."""

from __future__ import annotations

import numpy as np


def rate_of_rise(t, bt, window=15.0):
    """BT rate of rise, °C/min, as the backward difference over `window` seconds.

    Backward-looking like a live roasting display. NaN until a full window exists.
    """
    t, bt = np.asarray(t, dtype=float), np.asarray(bt, dtype=float)
    j = np.searchsorted(t, t - window + 1e-9)
    dt = t - t[j]
    with np.errstate(invalid="ignore", divide="ignore"):
        ror = (bt - bt[j]) / dt * 60.0
    ror[t - t[0] < window - 1e-9] = np.nan
    return ror
