"""Compare v0 with a measured shop drum roast: Vosloo (2017), NWU MEng thesis, Appendix G.1.

Roaster: Genio 6 gas drum, 4 kg green batch (3.64 kg dry), 10 min roast, "170 °C" start.
Measured (Table 5.3, Fig. G.1): gas mass flow 0.047 kg/s at the exhaust (pitot, at gas
temperature), i.e. 0.705 kg gas per kg green beans per minute; inlet air temperature,
bean-probe temperature and moisture over the roast. Curves below were read off Fig. G.1
(the run average) by eye: about ±3 °C, ±10 s, ±0.2 wt%.

The model gets the measured inlet curve as ET (et_location="inlet") and the measured gas
flow, and two things are fitted to the probe curve: the bed's heat-transfer efficiency E
at this flow and the probe lag K. Moisture is not fitted; it tests Blocks 3 and 4.

Run: .venv/bin/python validation/vosloo_genio6.py   (writes validation/vosloo_genio6.png)
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).parent))
from common import LoggedTimed  # noqa: E402

from roastsim import Bean, Method, Physics, Settings, Status, simulate  # noqa: E402
from roastsim.blocks import batch_heat_coeff  # noqa: E402

GAS_FLOW = 0.047 * 60 / 4.0  # kg gas / (kg green · min)
INLET_T = (0, 30, 60, 100, 150, 200, 300, 400, 500, 600)
INLET = (222, 210, 203, 199, 197, 197, 199, 202, 206, 210)
PROBE_T = np.array([0, 20, 40, 60, 90, 120, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600], float)
PROBE = np.array([170, 140, 115, 100, 95, 97, 103, 113, 123, 133, 142, 151, 160, 168, 176, 185], float)
MOIST_T = np.array([0, 60, 120, 180, 240, 300, 360, 420, 480, 540, 600], float)
MOIST_WB = np.array([9.1, 8.4, 7.8, 6.9, 6.1, 5.2, 4.4, 3.8, 3.2, 2.8, 2.3])  # wt%, wet basis
X0 = 0.091 / (1 - 0.091)  # 9.1 wt% wet -> dry basis

# 6.97 mm equivalent diameter (Table 5.3) -> sphere volume
BEAN = Bean(moisture=X0, volume=np.pi / 6 * 6.97**3, batch_mass=4.0)
METHOD = Method(max_time=601.0, probe_start_temp=170.0, max_bean_temp=300.0)
PROFILE = LoggedTimed(INLET_T, INLET, 600.0)


def run(E, K, reaction_scale=1.0):
    p = Physics(et_location="inlet", flow_exponent=1.0, bed_efficiency=E, probe_K=K,
                reaction_scale=reaction_scale)
    r = simulate(BEAN, Settings(GAS_FLOW, PROFILE), p, METHOD)
    return r if r.status is Status.VALID else None


def probe_rmse(r):
    return 1e3 if r is None else float(np.sqrt(np.mean((np.interp(PROBE_T, r.curves.t, r.curves.bt) - PROBE) ** 2)))


def moisture_wb(r):
    X = np.interp(MOIST_T, r.hidden.t, r.hidden.moisture[:, 0])
    return 100 * X / (1 + X)


def main():
    fits = {}
    for s_r in (0.0, 1.0):
        res = minimize(lambda v: probe_rmse(run(*np.clip(v, [0.01, 0.005], [0.99, 1.0]), s_r)),
                       x0=[0.4, 0.04], method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-3})
        E, K = np.clip(res.x, [0.01, 0.005], [0.99, 1.0])
        r = run(E, K, s_r)
        u = batch_heat_coeff(GAS_FLOW, X0, Physics(et_location="inlet", flow_exponent=1.0, bed_efficiency=E))
        m_err = float(np.sqrt(np.mean((moisture_wb(r) - MOIST_WB) ** 2)))
        X = r.hidden.moisture[:, 0]
        half = int(np.argmax(X <= 0.5 * X[0])) if np.any(X <= 0.5 * X[0]) else -1
        fits[s_r] = (E, K, r)
        print(f"s_r={s_r:g}: E={E:.3f}, K={K:.4f} 1/s, u={u:.2f} W/(kg·K), probe RMSE {probe_rmse(r):.1f} °C; "
              f"moisture RMSE {m_err:.2f} wt% (final {moisture_wb(r)[-1]:.1f} vs 2.3 measured); "
              f"half the water gone at t={r.hidden.t[half]:.0f} s, true T_B={r.hidden.temp_mean[half]:.0f} °C "
              f"(measured ≈ 330 s); first crack at {r.events.first_crack.time if r.events.first_crack else float('nan'):.0f} s "
              f"(measured 535-574 s at probe 176-183 °C)")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
    a1.plot(INLET_T, INLET, "s", ms=4, color="#888", label="inlet air (measured)")
    a1.plot(PROBE_T, PROBE, "o", color="#222", label="bean probe (measured)")
    a2.plot(MOIST_T, MOIST_WB, "o", color="#222", label="measured")
    for (s_r, (E, K, r)), c in zip(fits.items(), ("#1f77b4", "#d62728")):
        a1.plot(r.curves.t, r.curves.bt, color=c, label=f"probe, $s_r$={s_r:g} (E={E:.2f}, K={K:.3f})")
        a1.plot(r.hidden.t, r.hidden.temp_mean, color=c, ls=":", lw=1, label=f"true bean, $s_r$={s_r:g}")
        a2.plot(r.hidden.t, 100 * r.hidden.moisture[:, 0] / (1 + r.hidden.moisture[:, 0]), color=c,
                label=f"model, $s_r$={s_r:g}")
    a1.set(xlabel="Time (s)", ylabel="Temperature (°C)", title="Vosloo 2017, Genio 6 drum, 4 kg")
    a2.set(xlabel="Time (s)", ylabel="Moisture (wt%, wet basis)", title="Moisture (not fitted)")
    for a in (a1, a2):
        a.grid(alpha=0.3)
        a.legend(frameon=False, fontsize=7)
    fig.tight_layout()
    out = Path(__file__).with_suffix(".png")
    fig.savefig(out, dpi=130)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
