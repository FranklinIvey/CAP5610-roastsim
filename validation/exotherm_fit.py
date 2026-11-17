"""Refit Block 4's reaction-heat constants to measured exotherms.

Data: Schwartzberg, "Roasting chemistry and profile roasting" (slides), slide 17: heat
release rate dQ_R/dt (kW per kg) of coffee heated at 1 K/min with evaporation suppressed:
Raemy (20-25 bar argon) and Raemy & Lambelet (sealed cells). Read off the plot by eye
(about ±0.01 kW/kg, ±3 °C). A third curve (Eggers & v. Blittersdorff, evaporation not
suppressed) is lower, flatter and keeps rising to 255 °C; it is not fitted, and the
reaction scale s_r (0-1) in the ensemble covers the spread between the curves.

Model (same form as before, Schwartzberg 2002 via Bustos-Vanegas 2025):
    Q_r = A exp(-(H_a/R) / (T + 273.2)) (H_et - H_e)/H_et,   dH_e/dt = Q_r
The published constants (A = 116,200 kW/kg, H_a/R = 5500 K, H_et = 232 kJ/kg, switched on
at 150 °C) release the heat at 150-160 °C under this heating; the measured peaks are at
200-207 °C. All three constants are refitted; no switch-on temperature is needed.

Run: .venv/bin/python validation/exotherm_fit.py
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

RAEMY = np.array([(140, 0), (150, .005), (160, .012), (170, .025), (180, .05), (190, .09),
                  (200, .148), (210, .10), (220, .05), (230, 0)], float)
RAEMY_LAMBELET = np.array([(150, 0), (160, .005), (170, .02), (180, .04), (190, .05), (200, .09),
                           (207, .157), (212, .14), (218, .143), (225, .10), (235, .04), (250, .015),
                           (260, .01)], float)
BETA = 1 / 60  # K/s


def rate_curve(T_out, logA, ha_r, het):
    """Q_r (kW/kg) along a 1 K/min ramp from 100 °C, sampled at T_out."""
    T = np.arange(100.0, 280.0, 0.05)
    dt = 0.05 / BETA
    H, Q = 0.0, np.empty_like(T)
    for i, Ti in enumerate(T):
        q = np.exp(logA - ha_r / (Ti + 273.2)) * max(het - H, 0.0) / het
        Q[i] = q
        H += q * dt
    return np.interp(T_out, T, Q), H


def fit():
    data = np.vstack([RAEMY, RAEMY_LAMBELET])

    def resid(p):
        q, _ = rate_curve(data[:, 0], *p)
        return q - data[:, 1]

    p = least_squares(resid, x0=[40.0, 20000.0, 300.0], bounds=([0, 3000, 50], [120, 60000, 1000])).x
    return p, float(np.sqrt(np.mean(resid(p) ** 2)))


if __name__ == "__main__":
    (logA, ha_r, het), rmse = fit()
    q, H = rate_curve(np.array([150, 170, 190, 200, 210, 230, 250]), logA, ha_r, het)
    print(f"A = {np.exp(logA):.4g} kW/kg, H_a/R = {ha_r:.0f} K, H_et = {het:.0f} kJ/kg, RMSE {rmse:.4f} kW/kg")
    print("at 1 K/min, Q_r at 150/170/190/200/210/230/250 °C:", np.round(q, 3))
    old, _ = rate_curve(np.array([150, 160, 200]), np.log(116200), 5500, 232)
    print("published constants at 1 K/min, 150/160/200 °C (no switch):", np.round(old, 3))
    # Where does the heat come out in a real roast? Bean heating ~10 K/min.
    T = np.arange(100.0, 260.0, 0.05); dt = 0.05 / (10 / 60); H = 0.0; out = []
    for Ti in T:
        qq = np.exp(logA - ha_r / (Ti + 273.2)) * max(het - H, 0) / het; H += qq * dt; out.append(qq)
    out = np.array(out)
    print(f"at 10 K/min: peak {out.max():.3f} kW/kg at {T[out.argmax()]:.0f} °C; "
          f"{100 * np.cumsum(out)[np.searchsorted(T, 190)] * dt / het:.0f}% released by 190 °C")
