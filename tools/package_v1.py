"""Pack the v1 dataset for sharing: runs/release/roastsim_v1.zip and its .sha256.

    .venv/bin/python tools/package_v1.py

The zip holds roastsim_v1/: the README and CSV converter from tools/dataset_package/, every
split in runs/v1/ (curves.npz, roasts.jsonl, summary.json) and SHA256SUMS for those files.
The .npz files are already compressed, so they are stored; the JSON is deflated.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "runs" / "v1"
EXTRAS = ROOT / "tools" / "dataset_package"
OUT = ROOT / "runs" / "release"
NAME = "roastsim_v1"
SPLITS = [f"train_0{i}" for i in range(5)] + ["val", "test"]
SPLIT_FILES = ("curves.npz", "roasts.jsonl", "summary.json")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    files = {"README.md": EXTRAS / "README.md", "npz_to_csv.py": EXTRAS / "npz_to_csv.py"}
    files |= {f"{s}/{f}": DATA / s / f for s in SPLITS for f in SPLIT_FILES}
    missing = [str(p) for p in files.values() if not p.exists()]
    if missing:
        raise SystemExit(f"missing: {missing}")

    sums = "".join(f"{sha256(p)}  {arc}\n" for arc, p in files.items())
    OUT.mkdir(parents=True, exist_ok=True)
    zpath = OUT / f"{NAME}.zip"
    with zipfile.ZipFile(zpath, "w", allowZip64=True) as z:
        for arc, p in files.items():
            method = zipfile.ZIP_STORED if p.suffix == ".npz" else zipfile.ZIP_DEFLATED
            z.write(p, f"{NAME}/{arc}", compress_type=method)
            print(f"  {arc}")
        z.writestr(f"{NAME}/SHA256SUMS", sums, compress_type=zipfile.ZIP_DEFLATED)

    (OUT / f"{NAME}.zip.sha256").write_text(f"{sha256(zpath)}  {zpath.name}\n")
    print(f"{zpath} ({zpath.stat().st_size / 1e9:.2f} GB)")


if __name__ == "__main__":
    main()
