"""Chronos-2 embeddings of v1 roasts, one file per input (a curve or a stack of curves).

    .venv-fm/bin/python embed/chronos2_embed.py                       # default inputs
    .venv-fm/bin/python embed/chronos2_embed.py --inputs bt bt+ror    # chosen inputs

An input is one curve (`bt`) or several joined by `+` (`bt+ror`). Several curves go into the
model together as one multivariate series, so it can relate them; the roast's embedding is
the per-curve embeddings laid end to end.

The model z-scores each curve on its own before encoding it (InstanceNorm in
chronos/chronos2/model.py), so absolute level and spread are gone; the embedding sees shape
and length only. Each curve is cut at the drop (no padding) and left-padded by the model.

Embedding per curve: the encoder's patch outputs averaged over the patches that hold data
(`mean`), and the [REG] summary token (`reg`); both are saved, the plots use `mean`.
Roasts: an even draw over roast_degree tenths from one split (default 300 per tenth of val).
Output: runs/embed/chronos2/<input>.npz with index, mean, reg and the three targets.
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np
import torch
from chronos import Chronos2Pipeline

ROOT = Path(__file__).resolve().parent.parent
MODEL = "amazon/chronos-2"
DEFAULT_INPUTS = ["bt", "ror", "et1", "et2", "bt+ror", "bt+ror+et1+et2"]
TARGETS = ("roast_degree", "roast_loss", "development_time")


def pick_roasts(degree: np.ndarray, per_bin: int, seed: int) -> np.ndarray:
    """`per_bin` roasts from each tenth of roast_degree, sorted by index."""
    rng = np.random.default_rng(seed)
    bins = np.minimum((degree * 10).astype(int), 9)
    return np.sort(np.concatenate([rng.choice(np.flatnonzero(bins == b), per_bin, replace=False)
                                   for b in range(10)]))


def embed(pipe, series: list[np.ndarray], patch: int, batch_size: int):
    """series: (n_curves, length) per roast. Returns (mean, reg), each (n_roasts, n_curves * d)."""
    means, regs = [], []
    for start in range(0, len(series), batch_size):
        chunk = series[start:start + batch_size]
        out, _ = pipe.embed(chunk, batch_size=batch_size * chunk[0].shape[0])
        for s, e in zip(chunk, out):  # e: (n_curves, n_patches + 2, d); last two are [REG], output patch
            k = math.ceil(s.shape[1] / patch)  # patches holding data (left padding comes first)
            means.append(e[:, :-2][:, -k:].mean(dim=1).flatten())
            regs.append(e[:, -2].flatten())
    return torch.stack(means).numpy(), torch.stack(regs).numpy()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", nargs="+", default=DEFAULT_INPUTS)
    ap.add_argument("--split", default="val")
    ap.add_argument("--per-bin", type=int, default=300)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--batch-size", type=int, default=64, help="roasts per model call")
    a = ap.parse_args()

    z = np.load(ROOT / "runs" / "v1" / a.split / "curves.npz")
    length = z["length"]
    targets = {k: z["target_" + k] for k in TARGETS}
    idx = pick_roasts(targets["roast_degree"], a.per_bin, a.seed)
    curves = {}

    torch.set_num_threads(16)
    pipe = Chronos2Pipeline.from_pretrained(MODEL, device_map="cpu", dtype=torch.float32)
    patch = pipe.model.chronos_config.input_patch_size
    out_dir = ROOT / "runs" / "embed" / "chronos2"
    out_dir.mkdir(parents=True, exist_ok=True)

    for name in a.inputs:
        parts = name.split("+")
        for p in parts:
            if p not in curves:
                curves[p] = z[p]
        series = [np.stack([curves[p][i, :length[i]] for p in parts]) for i in idx]
        t0 = time.time()
        mean, reg = embed(pipe, series, patch, a.batch_size)
        np.savez(out_dir / f"{name}.npz", index=idx, length=length[idx], mean=mean, reg=reg,
                 split=a.split, model=MODEL, **{k: v[idx] for k, v in targets.items()})
        print(f"{name}: {len(idx)} roasts, embedding {mean.shape[1]}, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
