"""Fit organic roast loss (dry matter burned off) to Schenker 2000; check total roast loss.

Model (blocks.organic_loss): ORL = a (I / 100 s)^m with I = ∫ exp[-E_a/R (1/T - 1/T_ref)] dt.
Tried first (LOG.md): a depletion form, dORL/dt = k(T)(c - ORL)^n, collapsed to a hard 8 %
ceiling; a temperature-dependent plateau, dORL/dt = k(T)(a(T - T0) - ORL), went flat at 220 °C
where the data keeps creeping up (ORL RMSE ~0.8 % vs 0.52 % for the power law).
Data (validation/data/schenker2000_*_orl.csv, *_rl.csv): Costa Rica arabica, lab fluid
bed, 260 °C (to 180 s, the end of the measured bean temperature) and 220 °C, and 220 °C at
three adjusted starting moistures (Fig. 12; ORL hardly depends on moisture there).

Bean temperature: the same measured drivers as validation/drying_multi_fit.py (core
temperature, Fig. 6; Fig. 12 runs shifted by Fig. 8's moisture effect), so ORL is fitted
on its own. Roast loss RL = 1 - (1 - ORL)(1 + X)/(1 + X0) then combines the fitted ORL with
the unchanged drying model: measured RL is a check, not fitted.

Usage: python validation/roast_loss_fit.py   (writes roast_loss_fit.json and .png)
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

sys.path.insert(0, str(Path(__file__).parent))
from drying_multi_fit import HTST_LAST, lab_temperature, read_csv, simulate_driven, wb_to_db  # noqa: E402

from roastsim import blocks  # noqa: E402

HERE = Path(__file__).resolve().parent
ORL_SD = 0.4  # %, reading accuracy
RUNS = [("htst", "fig9_htst_costarica", 11.1, "Costa Rica 260 °C"),
        ("ltlt", "fig9_ltlt_costarica", 11.1, "Costa Rica 220 °C"),
        ("ltlt", "fig12_ltlt_costarica_x14.4", 14.4, "220 °C, 14.4 % start"),
        ("ltlt", "fig12_ltlt_costarica_x7.3", 7.3, "220 °C, 7.3 % start"),
        ("ltlt", "fig12_ltlt_costarica_x5", 5.0, "220 °C, 5 % start")]


def load():
    runs = []
    for proc, stem, x0, name in RUNS:
        t, orl = read_csv(f"schenker2000_{stem}_orl.csv")
        tr, rl = read_csv(f"schenker2000_{stem}_rl.csv")
        last = HTST_LAST if proc == "htst" else np.inf
        tT, T = lab_temperature(proc, x0)
        runs.append(dict(name=name, proc=proc, x0=x0, t=t[t <= last], orl=orl[t <= last], tr=tr[tr <= last],
                         rl=rl[tr <= last], tT=tT, T=T))
    return runs


def model_orl(run, p):
    tg = np.arange(0.0, run["t"][-1] + 1.0, 1.0)
    return tg, blocks.organic_loss(tg, np.interp(tg, run["tT"], run["T"]), **p)


def unpack(x):
    return dict(a=float(np.exp(x[0])), E_a=float(x[1]), m=float(x[2]))


def residuals(x, runs):
    p = unpack(x)
    out = []
    for r in runs:
        tg, y = model_orl(r, p)
        out.append((100 * np.interp(r["t"], tg, y) - r["orl"])[1:] / ORL_SD)
    return np.concatenate(out)


def rl_check(run, p):
    X0 = float(wb_to_db(run["x0"]))
    ts, X = simulate_driven(run["tT"], run["T"], X0, 1.0, blocks.DRYING_A, blocks.DRYING_B, 2.0, run["tr"][-1])
    orl = blocks.organic_loss(ts, np.interp(ts, run["tT"], run["T"]), **p)
    rl = 100 * blocks.roast_loss(orl, X0, X)
    return ts, rl


def main():
    runs = load()
    x0 = np.array([np.log(0.02), 150.0, 0.7])
    res = least_squares(residuals, x0, bounds=([np.log(1e-5), 10.0, 0.1], [np.log(10.0), 500.0, 3.0]),
                        args=(runs,), x_scale="jac")
    p = unpack(res.x)
    print(f"ORL fit: a {p['a']:.4g}, E_a {p['E_a']:.1f} kJ/mol, m {p['m']:.3f}; overall ORL RMSE "
          f"{ORL_SD * np.sqrt(np.mean(res.fun ** 2)):.2f} %")
    rows = []
    for r in runs:
        tg, y = model_orl(r, p)
        e_orl = 100 * np.interp(r["t"], tg, y)[1:] - r["orl"][1:]
        ts, rl = rl_check(r, p)
        e_rl = np.interp(r["tr"], ts, rl)[1:] - r["rl"][1:]
        rows.append(dict(run=r["name"], orl_rmse=float(np.sqrt(np.mean(e_orl ** 2))),
                         rl_rmse=float(np.sqrt(np.mean(e_rl ** 2))), rl_bias=float(np.mean(e_rl))))
        print(f"  {r['name']:22s} ORL RMSE {rows[-1]['orl_rmse']:4.2f} %   roast loss (not fitted) RMSE "
              f"{rows[-1]['rl_rmse']:4.2f} %, bias {rows[-1]['rl_bias']:+5.2f}")
    (HERE / "roast_loss_fit.json").write_text(json.dumps(dict(params=p, runs=rows), indent=2) + "\n")
    plot(runs, p)


def plot(runs, p):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
    for c, r in zip(colors, runs):
        tg, y = model_orl(r, p)
        a1.plot(r["t"], r["orl"], "o", color=c, ms=4)
        a1.plot(tg, 100 * y, color=c, lw=1.5, label=r["name"])
        ts, rl = rl_check(r, p)
        a2.plot(r["tr"], r["rl"], "o", color=c, ms=4)
        a2.plot(ts, rl, color=c, lw=1.5, label=r["name"])
    a1.set(title="Organic roast loss (fitted)", xlabel="Time (s)", ylabel="% of green dry matter")
    a2.set(title="Total roast loss (drying + ORL, not fitted)", xlabel="Time (s)", ylabel="% of green mass")
    for a in (a1, a2):
        a.grid(alpha=0.25)
        a.spines[["top", "right"]].set_visible(False)
        a.legend(frameon=False, fontsize=7)
    fig.suptitle("Schenker 2000 lab roasts (dots, read by eye) vs model, driven by measured bean temperature", fontsize=10)
    fig.tight_layout()
    fig.savefig(HERE / "roast_loss_fit.png", dpi=120)
    print(f"wrote {HERE / 'roast_loss_fit.png'}")


if __name__ == "__main__":
    main()
