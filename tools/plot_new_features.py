"""Figures for the 2026-10-28 features: crack heat, coffee types, green color, machine units.

Usage: python tools/plot_new_features.py   (writes docs/crack_heat.png, docs/coffee_types.png,
docs/green_color.png, docs/machine_units.png, docs/et_probes.png; ~1 min on 16 cores)

Every roast here uses one reference profile (ReLU: ET 250 °C, then 3 °C/min down after dry
end) and the default shop drum, so differences come only from what each figure varies.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from roastsim import Bean, Method, Physics, ReluProfile, Settings, blocks, coffees, simulate

OUT = Path(__file__).resolve().parent.parent / "docs"
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
BLUES = ("#a9c9f2", "#6aa3e8", "#2a78d6", "#174f94")  # one hue, light to dark: magnitude
ACCENT = "#2a78d6"
PHYS = Physics(bed_efficiency=0.85, color_k_ref=blocks.COLOR_K_REF, first_crack_L=29.7)


def ref_roast(bean=Bean(), physics=PHYS, drop=218.0):
    return simulate(bean, Settings(0.6, ReluProfile(250.0, 3.0, drop)), physics, Method())


def style(ax):
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED)


def ror(r, window=31):
    return np.convolve(np.gradient(r.curves.bt) * 60, np.ones(window) / window, "same")


def crack_heat_figure():
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for E, c in zip((0.0, 8.0, 16.0, 25.0), BLUES):
        r = ref_roast(physics=replace(PHYS, crack_heat=E))
        t = r.curves.t / 60
        axes[0].plot(t, r.curves.bt, color=c, lw=2, label=f"{E:g} kJ/kg")
        axes[1].plot(t[15:-15], ror(r)[15:-15], color=c, lw=2, label=f"{E:g} kJ/kg")
    fc = r.events.first_crack.time / 60
    for ax in axes:
        style(ax)
        ax.axvline(fc, color=MUTED, ls=":", lw=1)
        ax.set_xlim(6, 14)
        ax.set_xlabel("time (min)", color=INK)
    axes[0].text(fc + 0.1, 172, "first crack\n(first pops)", color=MUTED, fontsize=9)
    axes[0].set_ylim(170, 222)
    axes[0].set_ylabel("logged bean temperature (°C)", color=INK)
    axes[1].set_ylim(0, 16)
    axes[1].set_ylabel("rate of rise (°C/min)", color=INK)
    axes[1].legend(title="heat the crack absorbs", frameon=False, loc="lower left")
    fig.suptitle("First crack absorbs heat: the rate of rise sags for ~2 min after the first pops, "
                 "and the drop (218 °C) comes later", color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "crack_heat.png", dpi=110)


def _type_roast(args):
    name, seed = args
    c = coffees.sample_coffee(np.random.default_rng(seed), name)
    bean = Bean(moisture=c.moisture_db, volume=c.volume, density=c.density, initial_L=c.initial_L)
    p = replace(PHYS, drying_scale=c.drying_scale, color_scale=c.color_scale, first_crack_L=c.crack_L)
    r = ref_roast(bean, p)
    return name, c, r.outcomes.first_crack_temp, r.events.dry_end.time


def coffee_types_figure(per_type=60):
    names = [a.name for a in coffees.ARCHETYPES]
    jobs = [(n, 1000 * i + k) for i, n in enumerate(names) for k in range(per_type)]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(_type_roast, jobs, chunksize=8))
    cols = [("moisture (% wet basis)", lambda c, T, d: c.moisture_wb),
            ("bean volume (mm³)", lambda c, T, d: c.volume),
            ("density (kg/m³)", lambda c, T, d: c.density),
            ("green color (ground L*)", lambda c, T, d: c.initial_L),
            ("browning speed (×)", lambda c, T, d: c.color_scale),
            ("crack temperature (°C)", lambda c, T, d: T),
            ("dry end (min)", lambda c, T, d: d / 60)]
    labels = {a.name: f"{a.origin.split(' (')[0]} {a.process}\n{a.elevation_m[0]}–{a.elevation_m[1]} m"
              for a in coffees.ARCHETYPES}
    labels["kenya_aa"] = f"Kenya AA washed\n1600–1900 m"
    labels["robusta"] = "Robusta\n300–900 m"
    labels["decaf_swiss_water"] = "Decaf (Swiss Water)\n1400–1900 m"
    labels["central_america_shb"] = "Central America SHB washed\n1200–1700 m"
    fig, axes = plt.subplots(1, len(cols), figsize=(17, 5.6), sharey=True)
    y = np.arange(len(names))[::-1]
    for ax, (title, f) in zip(axes, cols):
        style(ax)
        for yi, n in zip(y, names):
            v = np.array([f(c, T, d) for nm, c, T, d in res if nm == n])
            lo, q1, med, q3, hi = np.percentile(v, [5, 25, 50, 75, 95])
            ax.plot([lo, hi], [yi, yi], color=BLUES[1], lw=2, solid_capstyle="round")
            ax.plot([q1, q3], [yi, yi], color=BLUES[3], lw=6, solid_capstyle="round")
            ax.plot(med, yi, "o", ms=6, color="white", mec=BLUES[3], mew=2)
        ax.set_title(title, color=INK, fontsize=10)
        ax.grid(False, axis="y")
    axes[0].set_yticks(y, [labels[n] for n in names], fontsize=9)
    fig.suptitle(f"Coffee types: {per_type} coffees drawn per type, each roasted on the same profile "
                 "(line 5–95 %, bar 25–75 %, dot median)", color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "coffee_types.png", dpi=110)


def green_color_figure():
    fig, ax = plt.subplots(figsize=(8, 4.4))
    out = []
    for L0, c in zip((64.0, 62.5, 60.0, 55.0), BLUES):
        r = ref_roast(Bean(initial_L=L0))
        ax.plot(r.hidden.t / 60, r.hidden.color_L[:, 0], color=c, lw=2, label=f"green L* {L0:g}")
        out.append((L0, r.events.first_crack.time, r.outcomes.first_crack_temp, r.outcomes.ground_L))
    style(ax)
    ax.axhline(29.7, color=MUTED, ls=":", lw=1)
    ax.text(0.2, 27.5, "crack color 29.7", color=MUTED, fontsize=9)
    ax.set_ylabel("ground color L* (true, never logged)", color=INK)
    ax.set_xlabel("time (min)", color=INK)
    ax.legend(frameon=False, loc="upper right")
    ax.set_title("Green color is forgotten by first crack: crack at " +
                 ", ".join(f"{t:.0f} s" for _, t, _, _ in out) + ";\nfinal ground L* " +
                 ", ".join(f"{g:.2f}" for *_, g in out) + " (bean-temperature curves identical)",
                 color=INK, fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "green_color.png", dpi=110)
    return out


def machine_units_figure(n=12):
    rng = np.random.default_rng(7)
    from roastsim.dataset import PROBE_K_LOG_SD, PROBE_K_RANGE, PROBE_OFFSET_CLIP, PROBE_OFFSET_SD
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    finals = []
    for k in range(n):
        off = float(np.clip(rng.normal(0, PROBE_OFFSET_SD), -PROBE_OFFSET_CLIP, PROBE_OFFSET_CLIP))
        K = float(np.clip(0.02 * np.exp(rng.normal(0, PROBE_K_LOG_SD)), *PROBE_K_RANGE))
        r = ref_roast(physics=replace(PHYS, probe_offset=off, probe_K=K), drop=205.0)
        axes[0].plot(r.curves.t / 60, r.curves.bt, color=ACCENT, lw=1.2, alpha=0.6)
        finals.append((off, r.events.drop.time / 60, r.outcomes.ground_L))
    style(axes[0])
    axes[0].set_xlim(9.5, 11.75)
    axes[0].set_ylim(195, 207)
    axes[0].axhline(205, color=MUTED, ls=":", lw=1)
    axes[0].text(9.55, 205.3, "drop when the probe shows 205 °C", color=MUTED, fontsize=9)
    axes[0].set_xlabel("time (min)", color=INK)
    axes[0].set_ylabel("logged bean temperature (°C)", color=INK)
    axes[0].set_title(f"{n} units of one roaster model, same beans, same profile", color=INK, fontsize=10)
    style(axes[1])
    f = np.array(finals)
    axes[1].plot(f[:, 0], f[:, 2], "o", ms=8, color=ACCENT, mec="white", mew=1.5)
    axes[1].set_xlabel("unit's probe offset (°C)", color=INK)
    axes[1].set_ylabel("final ground L* (lower = darker)", color=INK)
    axes[1].set_title("A unit that reads high drops early: lighter coffee", color=INK, fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "machine_units.png", dpi=110)


def et_probes_figure():
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4), sharey=True)
    for ax, (gas, eff) in zip(axes, ((0.4, 0.95), (0.6, 0.85), (0.75, 0.72))):
        p = replace(PHYS, bed_efficiency=eff, crack_heat=12.5)
        r = simulate(Bean(), Settings(gas, ReluProfile(250.0, 3.0, 215.0)), p, Method())
        t = r.curves.t / 60
        ax.plot(t, r.curves.et, color=BLUES[3], lw=2, label="ET1: inlet gas probe")
        ax.plot(t, r.curves.et2, color=BLUES[1], lw=2, label="ET2: exhaust probe")
        ax.plot(t, r.curves.bt, color=MUTED, lw=2, label="BT: bean probe")
        style(ax)
        ax.set_xlabel("time (min)", color=INK)
        ax.set_title(f"fan {gas} kg/(kg·min), bed efficiency {eff}", color=INK, fontsize=10)
    axes[0].set_ylabel("°C", color=INK)
    axes[0].legend(frameon=False, loc="lower right")
    fig.suptitle("Two ET probes: the inlet gas barely notices the beans; gas that has passed over them dips "
                 "at charge and then climbs with them", color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "et_probes.png", dpi=110)


if __name__ == "__main__":
    et_probes_figure()
    crack_heat_figure()
    for L0, tfc, T, gL in green_color_figure():
        print(f"green L* {L0:g}: crack at {tfc:.0f} s, {T:.1f} °C; final ground L* {gL:.2f}")
    machine_units_figure()
    coffee_types_figure()
    print("wrote", ", ".join(str(OUT / f) for f in ("crack_heat.png", "green_color.png", "machine_units.png",
                                                    "coffee_types.png")))
