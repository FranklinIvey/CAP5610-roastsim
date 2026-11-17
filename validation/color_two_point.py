"""Calibrate color to two milestones: first crack and second crack (Anokye-Bempah 2025).

Anokye-Bempah et al. (2025) roasted three arabicas with seven very different profiles in
a 5 kg Probat and found nearly the same ground color at each milestone, whatever the
profile: L* 29.74 ± 1.9 at first crack, 19.96 ± 1 at second crack, 17.19 ± 1.6 at the end
of a 16-min roast to 237 °C. The old color model (second order, no floor, calibrated at
first crack only) darkened to L* ≈ 7 by a 205 °C drop, far past anything they measured.

Model: first-order approach to a floor, dL/dt = -k(T) (L - L_floor), k Arrhenius in T.
Schenker 2000 (p. 66): lightness decrease "seems to follow a first order type of
reaction". L_floor = 15: below every end-of-roast value Anokye-Bempah report (17.2 ± 1.6).

Second crack: 26 °C above first crack, on the same temperature basis. Vosloo 2017
(Tables 5.2, 5.7) saw it 23-30 °C after first crack on the bean probe in 11 roasts
(mean ~25); the commonly quoted 196 and 224 °C differ by 28.

Fit: over a set of ReLU roasts with different speeds and roasters, choose k_ref so the
mean L* at first crack is 29.74, and the activation energy E_a so the mean L* at second
crack is 19.96. The spreads across roasts are then a check: Anokye-Bempah's ± (1.9 and
1.0) include profile, origin and measurement differences, so ours should be no larger.

Usage: python validation/color_two_point.py   (writes color_two_point.json and .png)
"""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from roastsim import Bean, Method, Physics, Status, relu_roast, simulate
from roastsim import blocks
from roastsim.io import ColorModel

HERE = Path(__file__).resolve().parent
FC_L, SC_L = 29.74, 19.96
SECOND_CRACK_DELTA = 26.0  # °C above first crack
FLOOR = 15.0
METHOD = Method(max_bean_temp=270.0)
# Roasts that run past second crack: drop at probe 232 °C. Speed varied through the fan,
# the bed efficiency and the ramp after dry end.
GRID = [dict(gas_flow=g, ramp_rate=r, drop_temp=235.0, E=E)
        for g in (0.35, 0.55, 0.75) for r in (0.0, 0.75, 1.5) for E in (0.75, 0.9)]
# Third check, "color change" (Anokye-Bempah: L* 62.4 ± 2.6, as light as green coffee): the
# beans must still be light at the start of browning. Taken as L* >= CC_MIN at bean CC_TEMP.
CC_TEMP, CC_MIN = 160.0, 55.0
# The floor must leave room for the darker end-of-roast samples (17.19 ± 1.6): at most 1 sd
# below the mean, so a floor at the mean (17) can't silently clip half the measurements.
END_L, END_SD = 17.19, 1.6


def reference_roasts():
    out = []
    for c in GRID:
        r = relu_roast(Bean(), Physics(bed_efficiency=c["E"]), METHOD, gas_flow=c["gas_flow"],
                       ramp_rate=c["ramp_rate"], drop_temp=c["drop_temp"])
        if r.status is Status.VALID and r.events.first_crack is not None:
            out.append(r)
    return out


def milestone_clocks(roasts, color):
    """Re-run each roast with this color model; clocks up to first and second crack."""
    rows = []
    for r in roasts:
        rr = simulate(r.bean, r.settings, replace(r.physics, color=color), METHOD)
        h = rr.hidden
        t_fc = rr.events.first_crack.time
        T_sc = rr.physics.first_crack_temp + SECOND_CRACK_DELTA
        if h.temp_mean.max() < T_sc:
            continue
        t_sc = float(np.interp(T_sc, h.temp_mean, h.t))  # bean temperature rises monotonically here
        clocks = h.color_clock[:, 0, :]
        at = lambda t: np.array([np.interp(t, h.t, clocks[:, j]) for j in range(clocks.shape[1])])
        t_cc = float(np.interp(CC_TEMP, h.temp_mean, h.t))
        rows.append(dict(fc=at(t_fc), sc=at(t_sc), cc=at(t_cc), end=clocks[-1], t_fc=t_fc, t_sc=t_sc, t_end=h.t[-1],
                         T_end=float(h.temp_mean[-1]), L0=r.bean.initial_L))
    return rows


def L_at(rows, key, k_ref, color):
    return np.array([blocks.lightness(r[key][None, None, :], r["L0"], k_ref, color)[0, 0] for r in rows])


def calibrate(roasts, E_a, floor=FLOOR, order=1.0):
    color = ColorModel(order=order, activation_energy=E_a, floor=floor)
    rows = milestone_clocks(roasts, color)
    k_ref = brentq(lambda lk: L_at(rows, "fc", np.exp(lk), color).mean() - FC_L, -40, 20)
    k_ref = float(np.exp(k_ref))
    return (color, rows, k_ref, L_at(rows, "fc", k_ref, color), L_at(rows, "sc", k_ref, color),
            L_at(rows, "end", k_ref, color), L_at(rows, "cc", k_ref, color))


def solve_E(roasts, order, floor, E_lo=10.0, E_hi=400.0):
    """E_a that puts mean L* at second crack on target, or None."""
    f = lambda E: calibrate(roasts, E, floor, order)[4].mean() - SC_L
    Es = np.geomspace(E_lo, E_hi, 9)
    vals = np.array([f(E) for E in Es])
    sign = np.where(np.diff(np.sign(vals)) != 0)[0]
    if len(sign) == 0:
        return None
    i = sign[0]
    return brentq(f, Es[i], Es[i + 1], xtol=0.5)


def main():
    roasts = reference_roasts()
    print(f"{len(roasts)} reference roasts (of {len(GRID)}) reach first crack")
    scan = []
    for order in (1.0, 2.0, 3.0):
        for floor in (12.0, 15.0, 17.0):
            E = solve_E(roasts, order, floor)
            if E is None:
                print(f"  order {order:.0f}, floor {floor:4.1f}: no E_a hits L* {SC_L} at second crack")
                scan.append(dict(order=order, floor=floor, E_a=None))
                continue
            _, rows, k, fc, sc, end, cc = calibrate(roasts, E, floor, order)
            row = dict(order=order, floor=floor, E_a=float(E), k_ref=k, n=len(rows), fc_sd=float(fc.std()),
                       sc_sd=float(sc.std()), end=float(end.mean()), cc=float(cc.mean()), cc_min=float(cc.min()))
            scan.append(row)
            print(f"  order {order:.0f}, floor {floor:4.1f}: E_a {E:6.1f}; L* FC ± {fc.std():.2f}, SC ± {sc.std():.2f}, "
                  f"at {CC_TEMP:.0f} °C {cc.mean():5.1f} (min {cc.min():4.1f}), at drop {end.mean():5.2f}")
    ok = [r for r in scan if r["E_a"] is not None and r["cc"] >= CC_MIN and r["floor"] <= END_L - END_SD]
    if not ok:
        raise SystemExit("no (order, floor) keeps beans light at color change")
    best = min(ok, key=lambda r: r["fc_sd"] ** 2 / 1.9**2 + r["sc_sd"] ** 2 / 1.0**2)
    color, rows, k, fc, sc, end, cc = calibrate(roasts, best["E_a"], best["floor"], best["order"])
    print(f"\nchosen (light at color change, floor <= {END_L - END_SD:.1f}, smallest milestone spread): order {best['order']:.0f}, floor "
          f"{best['floor']:g}, E_a {best['E_a']:.1f} kJ/mol")
    print(f"  L* at FC {fc.mean():.2f} ± {fc.std():.2f} (Anokye-Bempah ± 1.9), at SC {sc.mean():.2f} ± {sc.std():.2f} "
          f"(± 1.0), at {CC_TEMP:.0f} °C {cc.mean():.1f}, at drop (bean {np.mean([r['T_end'] for r in rows]):.0f} °C) "
          f"{end.mean():.2f} ± {end.std():.2f} (their end of roast 17.19 ± 1.6)")
    old = ColorModel()
    _, _, k_o, fc_o, sc_o, end_o, cc_o = calibrate(roasts, old.activation_energy, 0.0, old.order)
    print(f"  old model (2nd order, E_a {old.activation_energy}, no floor): SC {sc_o.mean():.2f} ± {sc_o.std():.2f}, "
          f"drop {end_o.mean():.2f}")
    (HERE / "color_two_point.json").write_text(json.dumps(dict(
        chosen=dict(order=best["order"], floor=best["floor"], activation_energy=best["E_a"]),
        second_crack_delta=SECOND_CRACK_DELTA, k_ref_reference=k,
        fc=dict(mean=float(fc.mean()), sd=float(fc.std())), sc=dict(mean=float(sc.mean()), sd=float(sc.std())),
        end=dict(mean=float(end.mean()), sd=float(end.std())), scan=scan, n_roasts=len(rows),
        old=dict(sc=float(sc_o.mean()), end=float(end_o.mean()))), indent=2) + "\n")
    plot(roasts, color, k, old, k_o)


def plot(roasts, color, k, old, k_old):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for a, (cm, kk, title) in zip((a1, a2), ((old, k_old, "Before: 2nd order, no floor"),
                                              (color, k, f"After: order {color.order:g} to floor {color.floor:g}, E_a {color.activation_energy:.0f}"))):
        for r in roasts:
            rr = simulate(r.bean, r.settings, replace(r.physics, color=cm), METHOD)
            h = rr.hidden
            L = blocks.lightness(h.color_clock, r.bean.initial_L, kk, cm)[:, 0]
            a.plot(h.temp_mean, L, color="#2a78d6", lw=0.8, alpha=0.5)
        for T, L, sd, name in ((190, FC_L, 1.9, "first crack"), (216, SC_L, 1.0, "second crack")):
            a.errorbar(T, L, yerr=sd, fmt="o", color="#eb6834", ms=6, capsize=4, zorder=5)
            a.annotate(name, (T, L), textcoords="offset points", xytext=(6, 6), fontsize=8)
        a.axhline(17.19, color="#888", ls=":", lw=1)
        a.set(title=title, xlabel="True bean temperature (°C)", xlim=(120, 245), ylim=(0, 65))
        a.grid(alpha=0.25)
        a.spines[["top", "right"]].set_visible(False)
    a1.set_ylabel("Ground L*")
    a1.text(122, 18, "end of roast, 17.2", fontsize=7, color="#666")
    fig.suptitle(f"Color along {len(roasts)} different roasts vs Anokye-Bempah 2025 milestones (orange, ± 1 sd)", fontsize=10)
    fig.tight_layout()
    out = HERE / "color_two_point.png"
    fig.savefig(out, dpi=120)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
