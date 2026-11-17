"""How different are the paths to the same end? Overlay generated BT curves that share an
end condition: the same total roast time, the same drop temperature, or the same final color.

Usage: python validation/path_variety.py runs/NAME [out.png]   (default: docs/path_variety.png)
"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PER_PANEL = 12
COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#888888"]


def pick(records, key, value, tol, rng):
    """Up to PER_PANEL roasts near value, at most two per profile family (spread the families)."""
    near = [r for r in records if abs(key(r) - value) <= tol]
    rng.shuffle(near)
    chosen, per_family = [], {}
    for r in near:
        if per_family.get(r["family"], 0) < 2:
            chosen.append(r)
            per_family[r["family"]] = per_family.get(r["family"], 0) + 1
        if len(chosen) == PER_PANEL:
            break
    return chosen, len(near)


def main():
    run = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "path_variety.png"
    records = [json.loads(line) for line in (run / "roasts.jsonl").read_text().splitlines()]
    d = np.load(run / "curves.npz")
    rng = np.random.default_rng(0)
    rows = [
        ("same total roast time", lambda r: r["outcomes"]["total_time"] / 60, (8.0, 11.0, 14.0), 0.15, "min"),
        ("same drop temperature (probe)", lambda r: r["profile"]["drop_temp"], (190.0, 205.0, 220.0), 1.0, "°C"),
        ("same final color", lambda r: r["targets"]["roast_degree"], (0.3, 0.6, 0.9), 0.02, ""),
    ]

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    families = sorted({r["family"] for r in records})
    fam_color = {f: COLORS[i % len(COLORS)] for i, f in enumerate(families)}
    fam_style = {f: ("-" if i < len(COLORS) else "--") for i, f in enumerate(families)}
    fig, axes = plt.subplots(3, 3, figsize=(15, 12), sharex=True, sharey=True)
    for row, (title, key, values, tol, unit) in zip(axes, rows):
        for a, v in zip(row, values):
            chosen, n_near = pick(records, key, v, tol, rng)
            spread = []
            for r in chosen:
                i, n = r["index"], d["length"][r["index"]]
                t = d["t"][:n] / 60
                a.plot(t, d["bt"][i, :n], color=fam_color[r["family"]], ls=fam_style[r["family"]], lw=1.3)
                spread.append(np.interp(0.5 * t[-1], t, d["bt"][i, :n]))
            label = f"{v:g} {unit}".strip() if unit else f"roast degree {v:g}"
            a.set_title(f"{title}: {label} (± {tol:g})\n{len(chosen)} of {n_near} roasts; BT at half-time spans "
                        f"{min(spread):.0f}-{max(spread):.0f} °C" if spread else f"{title}: {label}", fontsize=8.5)
            a.grid(alpha=0.25)
            a.spines[["top", "right"]].set_visible(False)
    for a in axes[-1]:
        a.set_xlabel("Time from charge (min)")
    for a in axes[:, 0]:
        a.set_ylabel("BT, bean probe (°C)")
    handles = [plt.Line2D([], [], color=fam_color[f], ls=fam_style[f], label=f) for f in families]
    fig.legend(handles=handles, loc="lower center", ncol=len(families), frameon=False, fontsize=8)
    fig.suptitle(f"Generated BT paths that share an end condition ({run.name}; up to two roasts per profile family)",
                 fontsize=11)
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    fig.savefig(out, dpi=90)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
