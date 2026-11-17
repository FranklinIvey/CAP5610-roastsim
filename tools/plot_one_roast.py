"""Plot one dataset roast exactly as the generator makes it: the four logged curves, the events,
what was drawn for it, and a swatch of its final ground color.

Usage: python tools/plot_one_roast.py [--seed N] [--family NAME] [--out FILE.png]
Without --seed: the first seed from 1 with at least 90 s of development and roast_degree
0.5-0.75. --family forces the profile family (dataset.FAMILIES); the coffee and roaster may then
differ from that seed's unforced roast. Default output: docs/example_roast.png.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from roastsim import Method, coffees
from roastsim.dataset import FAMILIES, ROAST_TIME, one_roast

INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
BT_C, ET1_C, ET2_C = "#2a78d6", "#eb6834", "#1baf7a"


def lab_to_rgb(L, a, b):
    """CIELAB (D65) to sRGB in 0-1, clipped."""
    fy = (L + 16) / 116
    f = np.array([fy + a / 500, fy, fy - b / 200])
    xyz = np.where(f > 6 / 29, f ** 3, 3 * (6 / 29) ** 2 * (f - 4 / 29)) * np.array([0.95047, 1.0, 1.08883])
    M = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
    lin = M @ xyz
    rgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.clip(lin, 0, None) ** (1 / 2.4) - 0.055)
    return np.clip(rgb, 0, 1)


def roast(seed, family):
    return one_roast(seed, Method(max_time=ROAST_TIME[1] + 30), family=family)


def pick_seed(family=None, start=1):
    s = start
    while True:
        rec, cur, _ = roast(s, family)
        tg = rec["targets"] if rec else {}
        if rec and tg["development_time"] >= 90 and 0.5 <= tg["roast_degree"] <= 0.75:
            return s, rec, cur
        s += 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--family", choices=FAMILIES, default=None)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "docs/example_roast.png")
    args = ap.parse_args()
    if args.seed is None:
        seed, rec, cur = pick_seed(args.family)
    else:
        seed = args.seed
        rec, cur, _ = roast(seed, args.family)
        if rec is None:
            raise SystemExit(f"seed {seed} gave no valid roast{' for ' + args.family if args.family else ''}")
    out = args.out
    bt, et1, et2, ror = cur
    t = np.arange(len(bt)) / 60
    ev, ph, bean, tg = rec["events"], rec["physics"], rec["bean"], rec["targets"]

    fig = plt.figure(figsize=(14, 8.5))
    gs = fig.add_gridspec(2, 2, width_ratios=(2.6, 1.2), height_ratios=(2, 1), hspace=0.08, wspace=0.08)
    ax, ax2, txt = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[:, 1])
    ax2.sharex(ax)
    ax.plot(t, et1, color=ET1_C, lw=2, label="ET1: inlet gas probe")
    ax.plot(t, et2, color=ET2_C, lw=2, label="ET2: exhaust probe")
    ax.plot(t, bt, color=BT_C, lw=2.4, label="BT: bean probe")
    ax2.plot(t, np.where(ror > 0, ror, np.nan), color=BT_C, lw=1.6)  # falling probe and stored-0 window hidden
    for a in (ax, ax2):
        a.grid(True, color=GRID, lw=0.8)
        a.set_axisbelow(True)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
        a.tick_params(colors=MUTED)
    for name, label in (("turning_point", "turning point"), ("dry_end", "dry end"), ("first_crack", "first crack"),
                        ("drop", "drop")):
        if ev.get(name) is None:
            continue
        x = ev[name] / 60
        for a in (ax, ax2):
            a.axvline(x, color=MUTED, ls=":", lw=1)
        ax.annotate(label, (x, 1.0), xycoords=("data", "axes fraction"), xytext=(3, -12),
                    textcoords="offset points", color=MUTED, fontsize=9, rotation=90, va="top")
    ax.set_ylabel("°C (as logged)", color=INK)
    ax.legend(frameon=False, loc="lower right")
    plt.setp(ax.get_xticklabels(), visible=False)
    ax2.set_ylabel("BT rate of rise\n(°C/min, 15 s)", color=INK)
    ax2.set_xlabel("time since charge (min)", color=INK)
    ax2.set_ylim(0, np.max(ror[30:]) * 1.15)

    a = coffees.BY_NAME.get(rec["coffee"])
    lines = [
        ("Coffee", f"{rec['coffee'].replace('_', ' ')}" + (f"\n{a.elevation_m[0]}–{a.elevation_m[1]} m" if a else "")),
        ("  moisture", f"{100 * bean['moisture'] / (1 + bean['moisture']):.1f} % wet basis"),
        ("  bean size, density", f"{bean['volume']:.0f} mm³, {bean['density']:.0f} kg/m³"),
        ("  browning / drying speed", f"×{ph['color_scale']:.2f} / ×{ph['drying_scale']:.2f}"),
        ("  crack color, crack heat", f"L* {ph['first_crack_L']:.1f}, {ph['crack_heat']:.1f} kJ/kg"),
        ("Roaster unit", ""),
        ("  fan, bed efficiency", f"{rec['gas_flow']:.2f}, {ph['bed_efficiency']:.2f}"),
        ("  BT probe offset, lag", f"{ph['probe_offset']:+.1f} °C, {1 / ph['probe_K']:.0f} s"),
        ("  ET1 / ET2 offset", f"{ph['et_probe_offset']:+.1f} / {ph['et2_offset']:+.1f} °C"),
        ("Profile", f"{rec['family'].replace('_', ' ')}, drop at {rec['profile']['drop_temp']:.0f} °C shown"),
        ("Labels", ""),
        ("  roast degree", f"{tg['roast_degree']:.2f}  (ground L* {rec['outcomes']['ground_L']:.1f})"),
        ("  roast loss", f"{100 * tg['roast_loss']:.1f} %"),
        ("  development time", f"{tg['development_time']:.0f} s"),
        ("Hidden", f"crack at {rec['outcomes']['first_crack_temp']:.0f} °C true bean temp."),
    ]
    txt.axis("off")
    y = 1.0
    for k, v in lines:
        head = not k.startswith("  ")
        if head:
            y -= 0.015
            txt.text(0.0, y, k, color=INK, fontsize=10, weight="bold", transform=txt.transAxes, va="top")
            y -= 0.036
            if v:
                for part in v.split("\n"):
                    txt.text(0.04, y, part, color=INK, fontsize=9, transform=txt.transAxes, va="top")
                    y -= 0.032
        else:
            txt.text(0.04, y, k.strip(), color=MUTED, fontsize=9, transform=txt.transAxes, va="top")
            txt.text(1.0, y, v, color=INK, fontsize=9, ha="right", transform=txt.transAxes, va="top")
            y -= 0.032
    o = rec["outcomes"]
    y -= 0.015
    txt.text(0.0, y, "Final ground color", color=INK, fontsize=10, weight="bold", transform=txt.transAxes, va="top")
    y -= 0.036
    txt.text(0.04, y, f"L* {o['ground_L']:.1f}, a* {o['a_star']:.1f}, b* {o['b_star']:.1f}", color=INK, fontsize=9,
             transform=txt.transAxes, va="top")
    y -= 0.045
    h = min(0.12, y)
    sw = txt.inset_axes((0.04, y - h, 0.96, h))
    sw.set_facecolor(lab_to_rgb(o["ground_L"], o["a_star"], o["b_star"]))
    sw.set_xticks([])
    sw.set_yticks([])
    for sp in sw.spines.values():
        sp.set_color(MUTED)
    name = a.origin if a else rec["coffee"].replace("_", " ")
    fig.suptitle(f"Simulated roast: {name}, {rec['family'].replace('_', ' ')} profile (seed {seed})",
                 color=INK, fontsize=13)
    fig.savefig(out, dpi=110, bbox_inches="tight")
    print(f"seed {seed} -> {out}")


if __name__ == "__main__":
    main()
