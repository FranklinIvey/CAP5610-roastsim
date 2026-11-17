"""UMAP of Chronos-2 embeddings: one row per input, one column per label.

    .venv-fm/bin/python embed/plot_umap.py                 # every input in runs/embed/chronos2/
    .venv-fm/bin/python embed/plot_umap.py --inputs bt ror

Each row is one UMAP layout (same settings for every input), colored three ways: roast
degree, development time and roast loss, on viridis (purple low, yellow high; --cmap to change). Roasts
dropped before first crack have development time 0 by definition and are grey in that column.
Each color scale spans the 2nd-98th percentile of what it shows, so a few extreme roasts don't
squeeze the rest into one color; colorbar arrows mark the clipped ends.
Layouts are cached next to the embeddings (<input>.umap.npy).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parent.parent
EMB = ROOT / "runs" / "embed" / "chronos2"
ORDER = ["bt", "ror", "et1", "et2", "bt+ror", "bt+ror+et1+et2"]
COLUMNS = [("roast_degree", "Roast degree (0 light, 1 dark)", 1.0),
           ("development_time", "Development time (min)", 1 / 60),
           ("roast_loss", "Roast loss (% of green weight)", 100.0)]
# Optional one-hue ramp (steps 250-700 of the default palette): --cmap blue. The user found it too
# hard to read groupings in, so the default is viridis (multi-hue, perceptually even, CVD-safe).
BLUE = LinearSegmentedColormap.from_list("blue", ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#104281", "#0d366b"])
NO_CRACK = "#c9c7c1"
INK, MUTED = "#2b2b29", "#6b6a66"


def layout(name: str, x: np.ndarray, seed: int) -> np.ndarray:
    cache = EMB / f"{name}.umap.npy"
    if cache.exists():
        return np.load(cache)
    import umap
    xy = umap.UMAP(n_neighbors=15, min_dist=0.1, random_state=seed).fit_transform(x)
    np.save(cache, xy)
    return xy


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", nargs="+")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cmap", default="viridis", help="any matplotlib colormap, or 'blue'")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "chronos2_umap_inputs.png")
    a = ap.parse_args()
    cmap = BLUE if a.cmap == "blue" else a.cmap
    names = a.inputs or [n for n in ORDER if (EMB / f"{n}.npz").exists()]

    fig, axes = plt.subplots(len(names), 3, figsize=(12, 3.6 * len(names)), squeeze=False,
                             layout="constrained")
    for r, name in enumerate(names):
        d = np.load(EMB / f"{name}.npz")
        xy = layout(name, d["mean"], a.seed)
        for c, (key, title, unit) in enumerate(COLUMNS):
            ax = axes[r, c]
            v = d[key] * unit
            show = np.ones(len(v), bool)
            if key == "development_time":
                show = d[key] > 0
                ax.scatter(*xy[~show].T, s=3, c=NO_CRACK, linewidths=0, label="dropped before first crack")
            lo, hi = np.percentile(v[show], [2, 98])
            sc = ax.scatter(*xy[show].T, s=3, c=v[show], cmap=cmap, vmin=lo, vmax=hi, linewidths=0)
            ax.set_xticks([]), ax.set_yticks([])
            for s in ax.spines.values():
                s.set_color("#d8d6d0")
            if r == 0:
                ax.set_title(title, color=INK, fontsize=11)
            if c == 0:
                ax.set_ylabel(name.replace("+", " + "), color=INK, fontsize=12)
            if key == "development_time" and r == 0:
                ax.legend(loc="lower right", fontsize=8, frameon=False, markerscale=4, labelcolor=MUTED)
            cb = fig.colorbar(sc, ax=ax, shrink=0.8, pad=0.01, extend="both")
            cb.ax.tick_params(labelsize=8, colors=MUTED)
            cb.outline.set_visible(False)
    n = len(np.load(EMB / f"{names[0]}.npz")["index"])
    fig.suptitle(f"Chronos-2 embeddings by input: UMAP of {n:,} v1 validation roasts", color=INK, fontsize=13)
    fig.savefig(a.out, dpi=130)
    print(a.out)


if __name__ == "__main__":
    main()
