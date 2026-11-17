"""The training target: how dark the coffee is after the drop, scaled 0-1.

roast_degree = (L_LIGHT - ground L*) / (L_LIGHT - L_DARK)
    0 at L* 35: lighter than first crack (29.7), a slightly underdeveloped roast;
    1 at L* 17: the measured end-of-roast color of very dark roasts (Anokye-Bempah 2025,
      17.19 ± 1.6), just above the color model's floor (15).
The dataset generator keeps only roasts inside this range, so the target is in [0, 1].
"""

from __future__ import annotations

from . import blocks

L_LIGHT = 35.0
L_DARK = 17.0


def roast_degree(ground_L: float) -> float:
    return (L_LIGHT - ground_L) / (L_LIGHT - L_DARK)


def roast_progress(bean_temp_at_drop: float, first_crack_temp: float) -> float:
    """0 at first crack, 1 at second crack (blocks.SECOND_CRACK_DELTA later); a diagnostic."""
    return (bean_temp_at_drop - first_crack_temp) / blocks.SECOND_CRACK_DELTA
