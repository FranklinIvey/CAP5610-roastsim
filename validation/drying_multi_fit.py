"""Task A: fit the drying equation to several coffees, roasters and starting moistures.

Form (Schwartzberg, as in blocks.drying_rate, with the exponent free):

    -dX/dt = s_c · A · X^n / d_p² · exp(-B / (T + 273.2))      X dry basis, d_p in mm

with A, B, n shared by all coffees and s_c a per-coffee multiplier (Costa Rica = 1).

Data (validation/data/schenker2000_*.csv, read by eye from Schenker 2000):
- Lab fluid bed, 100 g, isothermal air 260 °C (HTST) and 220 °C (LTLT): moisture of a
  Costa Rica arabica (Fig. 9) at its original 11.1 g/100 g and adjusted to 5.0, 7.3 and
  14.4 (Fig. 12), and of a commercial arabica blend (Fig. 10).
- Industrial Probat RZ3500Y, 320 kg, blend: moisture (Fig. 10) and bean core temperature
  (Fig. 7, thermocouple implanted in a bean).

Bean temperature: always measured, never modeled, so this tests drying alone.
- Probat: its measured core temperature (Fig. 7).
- Lab, ~11 % starting moisture: the measured lab core temperature for that process
  (Fig. 6, HTST or LTLT).
- Lab, other starting moistures (Fig. 12): the LTLT core curve plus the measured shift
  that starting moisture causes (Fig. 8: wetter beans heat more slowly), interpolated in
  moisture. Fig. 8 was measured at 260 °C (pile temperature), so its time axis is
  stretched by LTLT_STRETCH, the ratio of the two processes' heating times to 180 °C in
  Fig. 6. This correction is the least certain input (±5 °C).
A first version modeled lab heating instead (one heat-transfer coefficient); it missed
the measured core curves by 12 °C and exaggerated the moisture effect 1.5-2x (LOG.md).

Bean size is not reported; d_p = 6.5 mm (the default bean). It only rescales A.

Usage: python validation/drying_multi_fit.py   (writes drying_multi_fit.json and .png)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from roastsim import blocks
from roastsim.properties import specific_heat

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
D_P = 6.5  # mm
LATENT = 2530e3  # J/kg
MOISTURE_SD = 0.25  # g/100 g wb, reading accuracy (weights the residuals)
TEMP_SD = 5.0  # °C
LAB_T_AIR = {"htst": 260.0, "ltlt": 220.0}
HTST_LAST = 180.0  # s; Fig. 6 gives HTST core temperature only up to the drop (~185 s)
COFFEES = ("costarica", "blend")  # costarica is the reference (s = 1)


def read_csv(name):
    path = DATA / name
    rows = [ln for ln in path.read_text().splitlines() if ln and not ln.startswith("#")][1:]
    t, v = np.array([[float(x) for x in r.split(",")] for r in rows]).T
    return t, v


def wb_to_db(w):
    w = np.asarray(w) / 100
    return w / (1 - w)


def db_to_wb(X):
    return 100 * X / (1 + X)


# --- runs ----------------------------------------------------------------------

def fig8_shift(x0_wb):
    """Measured heating shift (°C vs t, HTST pile) for a starting moisture, interpolated
    between the Fig. 8 series. Returns (t, shift); zero at t = 0."""
    x0s = (5.5, 7.3, 11.1, 15.9, 18.2)
    t, ref = read_csv("schenker2000_fig8_htst_costarica_x11.1_pile_temp.csv")
    shifts = np.array([read_csv(f"schenker2000_fig8_htst_costarica_x{x:g}_pile_temp.csv")[1] - ref for x in x0s])
    shift = np.array([np.interp(x0_wb, x0s, shifts[:, k]) for k in range(len(t))])
    return np.r_[0.0, t], np.r_[0.0, shift]


def core_curve(proc):
    t, T = read_csv(f"schenker2000_fig6_{proc}_core_temp.csv")
    return t, T


def time_to(t, T, level=180.0):
    return float(np.interp(level, T, t))


LTLT_STRETCH = time_to(*core_curve("ltlt")) / time_to(*core_curve("htst"))


def lab_temperature(proc, x0_wb):
    t, T = core_curve(proc)
    if abs(x0_wb - 11.1) < 0.2:
        return t, T
    ts, shift = fig8_shift(x0_wb)
    if proc == "ltlt":
        ts = ts * LTLT_STRETCH
    tt = np.union1d(t, ts)
    return tt, np.interp(tt, t, T) + np.interp(tt, ts, shift, right=0.0)


def lab_runs():
    runs = []
    for proc in ("htst", "ltlt"):
        t, w = read_csv(f"schenker2000_fig9_{proc}_costarica_moisture.csv")
        runs.append(dict(name=f"Costa Rica {proc.upper()} 11.1%", proc=proc, coffee="costarica", t=t, w=w))
        t, w = read_csv(f"schenker2000_fig10_{proc}_blend_moisture.csv")
        runs.append(dict(name=f"Blend {proc.upper()} 11.2%", proc=proc, coffee="blend", t=t, w=w))
    for x0 in ("14.4", "7.3", "5"):
        t, w = read_csv(f"schenker2000_fig12_ltlt_costarica_x{x0}_moisture.csv")
        runs.append(dict(name=f"Costa Rica LTLT {x0}%", proc="ltlt", coffee="costarica", t=t, w=w))
    for r in runs:
        keep = r["t"] <= (HTST_LAST if r["proc"] == "htst" else np.inf)
        r["t"], r["w"] = r["t"][keep], r["w"][keep]
        r["X0"] = float(wb_to_db(r["w"][0]))
        r["tT"], r["T"] = lab_temperature(r["proc"], float(r["w"][0]))
    return runs


def probat_run():
    t, w = read_csv("schenker2000_fig10_probat_blend_moisture.csv")
    tT, T = read_csv("schenker2000_fig7_probat_core_temp.csv")
    return dict(name="Blend Probat 320 kg", coffee="blend", t=t, w=w, X0=float(wb_to_db(w[0])), tT=tT, T=T)


# --- model -----------------------------------------------------------------------

def rate(T, X, A, B, n, scale):
    return scale * A * np.maximum(X, 0.0) ** n / D_P**2 * np.exp(-B / (T + 273.2))


def simulate_driven(tT, T, X0, scale, A, B, n, t_end, dt=0.5):
    """Drying driven by a measured temperature curve (held at its last value)."""
    ts = np.arange(0, t_end + dt, dt)
    Ts = np.interp(ts, tT, T)
    X = np.empty_like(ts)
    X[0] = X0
    for k in range(len(ts) - 1):
        Tm = 0.5 * (Ts[k] + Ts[k + 1])
        k1 = rate(Ts[k], X[k], A, B, n, scale)
        k2 = rate(Tm, X[k] - dt / 2 * k1, A, B, n, scale)
        k3 = rate(Tm, X[k] - dt / 2 * k2, A, B, n, scale)
        k4 = rate(Ts[k + 1], X[k] - dt * k3, A, B, n, scale)
        X[k + 1] = X[k] - dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return ts, X


# --- fit ---------------------------------------------------------------------------

class Problem:
    """Parameters: log A, B/1000, n (unless fixed), log s_blend."""

    def __init__(self, n_fixed=None, fit_htst=False):
        self.n_fixed = n_fixed
        self.runs = lab_runs() + [probat_run()]
        self.fitted = [fit_htst or r.get("proc") != "htst" for r in self.runs]

    def unpack(self, x):
        A, B = np.exp(x[0]), 1000 * x[1]
        n = x[2] if self.n_fixed is None else self.n_fixed
        return dict(A=float(A), B=float(B), n=float(n), s_blend=float(np.exp(x[-1])))

    def evaluate(self, p):
        out = []
        for r in self.runs:
            scale = p["s_blend"] if r["coffee"] == "blend" else 1.0
            ts, X = simulate_driven(r["tT"], r["T"], r["X0"], scale, p["A"], p["B"], p["n"], r["t"][-1])
            out.append(dict(run=r, kind="moisture", t=r["t"], data=r["w"], model=db_to_wb(np.interp(r["t"], ts, X)),
                            tg=ts, curve=db_to_wb(X), Tcurve=np.interp(ts, r["tT"], r["T"])))
        return out

    def residuals(self, x):
        ev = self.evaluate(self.unpack(x))
        return np.concatenate([(e["model"] - e["data"])[1:] / MOISTURE_SD for e, f in zip(ev, self.fitted) if f])

    def fit(self, x0):
        lo = [np.log(1.0), 0.0] + ([0.5] if self.n_fixed is None else []) + [np.log(0.2)]
        hi = [np.log(1e16), 15.0] + ([5.0] if self.n_fixed is None else []) + [np.log(5.0)]
        return least_squares(self.residuals, np.clip(x0, np.add(lo, 1e-6), np.subtract(hi, 1e-6)),
                             bounds=(lo, hi), x_scale="jac")


def summarize(prob, p, label):
    ev = prob.evaluate(p)
    rows = []
    for e in ev:
        err = e["model"][1:] - e["data"][1:]
        rows.append(dict(run=e["run"]["name"], kind=e["kind"], rmse=float(np.sqrt(np.mean(err**2))),
                         bias=float(np.mean(err))))
    m_rmse = np.sqrt(np.mean(np.concatenate([(e["model"] - e["data"])[1:] ** 2 for e, f in zip(ev, prob.fitted) if f])))
    print(f"\n{label}: A = {p['A']:.4g} mm²/s, B = {p['B']:.0f} K, n = {p['n']:.2f}, s_blend = {p['s_blend']:.2f}"
          f"\n  moisture RMSE {m_rmse:.2f} g/100 g wb over the fitted runs (* = not fitted)")
    for r, f in zip(rows, prob.fitted):
        r["fitted"] = f
        print(f"   {' ' if f else '*'}{r['run']:24s} RMSE {r['rmse']:5.2f} g/100 g  bias {r['bias']:+5.2f}")
    return dict(params=p, moisture_rmse=float(m_rmse), runs=rows), ev


def half_water(p):
    """Time and core temperature at which half the water is gone (LTLT lab, 11.1 %)."""
    t, T = core_curve("ltlt")
    ts, X = simulate_driven(t, T, wb_to_db(11.1), 1.0, p["A"], p["B"], p["n"], 840)
    k = int(np.argmax(X <= X[0] / 2))
    return float(ts[k]), float(np.interp(ts[k], t, T))


def plot(ev, out, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6"]
    moist = ev
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    groups = (("Costa Rica, lab (fluid bed)", lambda e: e["run"]["coffee"] == "costarica"),
              ("Arabica blend: lab and Probat 320 kg", lambda e: e["run"]["coffee"] == "blend"))
    for a, (name, sel) in zip(axes[:2], groups):
        for c, e in zip(colors, [e for e in moist if sel(e)]):
            a.plot(e["t"], e["data"], "o", color=c, ms=4)
            a.plot(e["tg"], e["curve"], color=c, lw=1.5, label=e["run"]["name"])
        a.set(title=name, xlabel="Time (s)", ylabel="Water content (g/100 g, wet basis)", xlim=(0, 860), ylim=(0, 15.5))
    drivers = {"Costa Rica HTST 11.1%": "lab 260 °C (Fig. 6)", "Costa Rica LTLT 11.1%": "lab 220 °C (Fig. 6)",
               "Costa Rica LTLT 5%": "lab 220 °C, 5 % start (shifted, Fig. 8)",
               "Costa Rica LTLT 7.3%": "lab 220 °C, 7.3 % start (shifted)",
               "Costa Rica LTLT 14.4%": "lab 220 °C, 14.4 % start (shifted)",
               "Blend Probat 320 kg": "Probat 320 kg (Fig. 7)"}
    for c, e in zip(colors, [e for e in moist if e["run"]["name"] in drivers]):
        axes[2].plot(e["tg"], e["Tcurve"], color=c, lw=1.4, label=drivers[e["run"]["name"]])
    axes[2].set(title="Measured core temperature driving the runs", xlabel="Time (s)", ylabel="Temperature (°C)",
                xlim=(0, 860))
    for a in axes:
        a.grid(alpha=0.25)
        a.spines[["top", "right"]].set_visible(False)
        a.legend(frameon=False, fontsize=7)
    fig.suptitle(title + " (dots: Schenker 2000, read by eye; lines: model; 260 °C runs not fitted)", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    print(f"wrote {out}")


def main():
    """Fits on the 220 °C lab runs and the Probat roast (drum-like timescales, 5-14 min).
    The 260 °C HTST runs (3 min) are reported, not fitted: the core thermocouple lags the
    bean surface badly at that heating rate (LOG.md)."""
    results = {}
    old = dict(A=blocks.DRYING_A, B=blocks.DRYING_B)
    prob2 = Problem(n_fixed=2.0)
    s_old = least_squares(lambda y: prob2.residuals(np.r_[np.log(old["A"]), old["B"] / 1000, y]), [0.0]).x
    p_old = prob2.unpack(np.r_[np.log(old["A"]), old["B"] / 1000, s_old])
    results["current_constants"], ev_old = summarize(prob2, p_old, "Current constants (Vosloo refit), s_blend fitted")

    fit2 = prob2.fit(np.r_[np.log(old["A"]), old["B"] / 1000, s_old])
    p2 = prob2.unpack(fit2.x)
    results["n2"], ev2 = summarize(prob2, p2, "Refit A, B; n = 2 (Schwartzberg's exponent)")

    probn = Problem()
    fitn = probn.fit(np.r_[fit2.x[:2], 2.0, fit2.x[2:]])
    pn = probn.unpack(fitn.x)
    results["n_free"], evn = summarize(probn, pn, "Refit A, B, n")

    for key, p in (("current_constants", p_old), ("n2", p2), ("n_free", pn)):
        t_half, T_half = half_water(p)
        results[key]["half_water_lab_ltlt"] = dict(t=t_half, T=T_half)
        print(f"  {key}: half the water gone at {t_half:.0f} s, core {T_half:.0f} °C (LTLT lab, 11.1 %)")
    results["ltlt_stretch"] = LTLT_STRETCH

    # Keep the simplest form unless a refit clearly helps (> 15 % lower RMSE).
    best, ev = "current_constants", ev_old
    for key, e in (("n2", ev2), ("n_free", evn)):
        if results[key]["moisture_rmse"] < 0.85 * results[best]["moisture_rmse"]:
            best, ev = key, e
    results["chosen"] = best
    (HERE / "drying_multi_fit.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\nchosen: {best} (a refit replaces the current constants only if it cuts the RMSE by > 15 %)")
    plot(ev, HERE / "drying_multi_fit.png", f"Drying across coffees ({best.replace('_', ' ')})")


if __name__ == "__main__":
    sys.exit(main())
