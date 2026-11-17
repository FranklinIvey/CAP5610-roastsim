"""Compare v0 with Schwartzberg's Fig. 2: a regular industrial roast, true bean temperature.

Source: Schwartzberg, "Batch coffee roasting; roasting energy use; reducing that use"
(undated), Fig. 2 and text: inlet gas T_GI = 455 °C, roast time 480-720 s. Bean
temperatures below were read off the figure by eye (about ±5 °C, ±10 s).

Schwartzberg's model drives heating with inlet gas temperature, so this runs v0 with
et_location="inlet" and a flat 455 °C setpoint, then fits the one unknown, the gas flow
per kg beans, to the **first 180 s** of the curve. Only the start is a fair test: later,
the real roast's gas flow falls as the blower draws hotter, thinner gas, and burners step
down (Schwartzberg's text), and the paper does not give that history. A flat 455 °C
inlet overheats the beans past 300 °C well before 720 s at any flow that fits the start.

Three readings of the drum efficiency E (at the 0.1 kg/(kg·min) reference flow, E_ref)
and its flow exponent a are compared:
  a = 0, E_ref = 0.72   Mahlman's roaster, U independent of flow: cannot fit
  a = 1, E_ref = 0.72   E = 0.72 at every flow (U ∝ G): fits at g ≈ 0.29
  a = 0, E_ref = 0.975  a drum with ~3x the U·A per kg: fits at g ≈ 0.29, E there = 0.72
The last two fit equally (one curve fixes u ≈ 5.1 W/(kg·K), not how it splits between
U·A and G). We keep a = 0 (Schwartzberg: drum U barely depends on flow) and treat E_ref
as a per-roaster property spanning 0.72-0.975.
Reported: fitted flow against the published regular range (0.09-0.33 kg/(kg·min)), the
heat coefficient u, fit error over the window, and over the whole curve for reference.

Run: .venv/bin/python validation/schwartzberg_fig2.py   (writes validation/schwartzberg_fig2.png)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import numpy as np
from scipy.optimize import minimize_scalar

from roastsim import Bean, Method, Physics, Settings, Status, simulate
from roastsim.blocks import INDUSTRIAL_GAS_FLOW_RANGE as GAS_FLOW_RANGE
from roastsim.profiles import Profile, Trigger

T_GI = 455.0  # °C
FIG2_T = np.array([0, 60, 120, 180, 240, 300, 360, 420, 480, 540, 600, 660, 720], float)
FIG2_TB = np.array([22, 88, 128, 152, 170, 183, 194, 203, 212, 224, 238, 248, 256], float)


@dataclass(frozen=True)
class FlatTimed(Profile):
    """Flat ET, roast ends at a fixed time (the figure's 720 s)."""

    kind: ClassVar[str] = "flat_timed"
    temp: float
    end: float

    def triggers(self):
        return {"drop": Trigger("time", self.end, terminal=True)}

    def setpoint(self, t, bt, et, events):
        return self.temp


FIT_WINDOW = 180.0  # s
METHOD = Method(max_time=721.0, max_bean_temp=300.0, charge_bounds=(235.0, 535.0))


VARIANTS = ((0.0, 0.72), (1.0, 0.72), (0.0, 0.975))  # (a, E_ref)


def run(gas_flow, flow_exponent, end=FIT_WINDOW, bed_efficiency=0.72):
    physics = Physics(et_location="inlet", flow_exponent=flow_exponent, bed_efficiency=bed_efficiency)
    r = simulate(Bean(), Settings(gas_flow, FlatTimed(T_GI, end)), physics, METHOD)
    if r.status is not Status.VALID:
        return None
    return r


def rmse(r, window=FIT_WINDOW):
    if r is None:
        return 1e3
    m = FIG2_T <= window
    return float(np.sqrt(np.mean((np.interp(FIG2_T[m], r.hidden.t, r.hidden.temp_mean) - FIG2_TB[m]) ** 2)))


def half_moisture_temp(r):
    X = r.hidden.moisture[:, 0]
    i = int(np.argmax(X <= 0.5 * X[0]))
    return float(r.hidden.temp_mean[i]), float(r.hidden.t[i])


def main():
    from roastsim.blocks import batch_heat_coeff

    rows = []
    for a, E in VARIANTS:
        fit = minimize_scalar(lambda g: rmse(run(g, a, bed_efficiency=E)), bounds=(0.02, 1.0),
                              method="bounded", options={"xatol": 1e-4})
        r = run(fit.x, a, bed_efficiency=E)
        u = batch_heat_coeff(fit.x, Bean().moisture,
                             Physics(et_location="inlet", flow_exponent=a, bed_efficiency=E))
        full = run(fit.x, a, end=720.0, bed_efficiency=E)
        full_note = f"{rmse(full, 720.0):.1f} °C" if full else "fails (beans pass 300 °C)"
        rows.append((a, E, fit.x, rmse(r)))
        print(f"a = {a:g}, E_ref = {E:g}: gas flow {fit.x:.3f} kg/(kg·min) (industrial drums {GAS_FLOW_RANGE[0]}-{GAS_FLOW_RANGE[1]}), "
              f"u = {u:.2f} W/(kg·K), RMSE first {FIT_WINDOW:g} s {rmse(r):.1f} °C; whole 720 s {full_note}")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot(FIG2_T, FIG2_TB, "o", color="#222", label="Schwartzberg Fig. 2, true $T_B$ (read by eye)")
    for (a, E, g, err), c, ls in zip(rows, ("#1f77b4", "#d62728", "#2ca02c"), ("-", "-", "--")):
        full = run(g, a, end=720.0, bed_efficiency=E)
        r = full if full else run(g, a, bed_efficiency=E)
        ax.plot(r.hidden.t, r.hidden.temp_mean, color=c, ls=ls,
                label=f"a={a:g}, $E_{{ref}}$={E:g}: g={g:.3f} (RMSE {err:.1f} °C)")
    ax.axvspan(0, FIT_WINDOW, color="#888", alpha=0.12, lw=0)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Bean temperature (°C)")
    ax.set_title(f"Flat inlet gas {T_GI:g} °C; fit to the shaded window only")
    ax.set_xlim(0, 720)
    ax.set_ylim(0, 320)
    ax.grid(alpha=0.3)
    ax.legend(frameon=False, fontsize=8)
    out = Path(__file__).with_suffix(".png")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
