#!/usr/bin/env python3
"""Convert one roastsim curves.npz to two CSV files.

    python npz_to_csv.py val/curves.npz                  # every roast in the file
    python npz_to_csv.py val/curves.npz --first 100      # roasts 0-99 only
    python npz_to_csv.py val/curves.npz --index 0 5 42   # chosen roasts only

Writes, next to the .npz unless --out-dir is given:

  <split>_curves.csv  long format, one row per roast per second, padding removed:
                      index, t, bt, et1, et2, ror
  <split>_labels.csv  one row per roast: index, length, the three targets and, if
                      roasts.jsonl sits next to the .npz, the coffee type, profile family,
                      first-crack and drop times and the final ground color (L*)

`index` is the roast's row in the .npz and its `index` in roasts.jsonl, so the two files
join on it. Needs only numpy.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

CURVES = ("bt", "et1", "et2", "ror")
TARGETS = ("roast_degree", "roast_loss", "development_time")


def _cell(v):
    """Blank for a missing value (first_crack of a roast dropped before it), floats to 3 decimals."""
    return "" if v is None else f"{v:.3f}" if isinstance(v, float) else v


def jsonl_extras(path: Path, keep: set[int]) -> dict[int, dict]:
    """Coffee, family, event times and color for the chosen roasts, from roasts.jsonl."""
    out = {}
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            if r["index"] in keep:
                out[r["index"]] = dict(coffee=r["coffee"], family=r["family"],
                                       first_crack=r["events"]["first_crack"], drop=r["events"]["drop"],
                                       ground_L=r["outcomes"]["ground_L"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("npz", type=Path, help="a curves.npz file")
    ap.add_argument("--out-dir", type=Path, help="where to write the CSVs (default: next to the .npz)")
    pick = ap.add_mutually_exclusive_group()
    pick.add_argument("--first", type=int, metavar="N", help="convert only the first N roasts")
    pick.add_argument("--index", type=int, nargs="+", metavar="I", help="convert only these roasts")
    a = ap.parse_args()

    z = np.load(a.npz, allow_pickle=False)
    n = len(z["length"])
    rows = list(range(n))
    if a.first is not None:
        rows = rows[:a.first]
    elif a.index is not None:
        bad = [i for i in a.index if not 0 <= i < n]
        if bad:
            ap.error(f"index out of range 0-{n - 1}: {bad}")
        rows = sorted(set(a.index))

    out_dir = a.out_dir or a.npz.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    name = a.npz.parent.name or "curves"
    t, length = z["t"], z["length"]
    curves = {k: z[k] for k in CURVES}
    targets = {k: z["target_" + k] for k in TARGETS}  # read once: each z[...] decompresses again

    jsonl = a.npz.parent / "roasts.jsonl"
    extras = jsonl_extras(jsonl, set(rows)) if jsonl.exists() else {}
    extra_cols = ["coffee", "family", "first_crack", "drop", "ground_L"] if extras else []

    labels_path = out_dir / f"{name}_labels.csv"
    with open(labels_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["index", "length", *TARGETS, *extra_cols])
        for i in rows:
            e = extras.get(i, {})
            w.writerow([i, int(length[i]), *(f"{targets[k][i]:.6g}" for k in TARGETS),
                        *(_cell(e.get(c)) for c in extra_cols)])

    curves_path = out_dir / f"{name}_curves.csv"
    with open(curves_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["index", "t", *CURVES])
        for i in rows:
            L = int(length[i])
            cols = [t[:L]] + [curves[k][i, :L] for k in CURVES]
            w.writerows([i, f"{s:g}", *(f"{v:.3f}" for v in vals)] for s, *vals in zip(*cols))

    print(f"{len(rows)} roasts -> {curves_path}, {labels_path}")


if __name__ == "__main__":
    main()
