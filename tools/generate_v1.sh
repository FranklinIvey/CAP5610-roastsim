#!/usr/bin/env bash
# The v1 dataset: clean (no noise), not balanced (drop BT log-uniform above 155 C gives a nearly
# even color spread), coffee archetypes,
# Train = 5 shards x 20,000 (seeds 1-5), validation and test 10,000 each
# (seeds 11, 12). Each dataset seed owns its own random-seed block, so no roast appears
# in two splits. About an hour on 16 cores; ~1.2 GB in runs/v1/.
# The worker count does not change the data (each roast has its own seed); only summary.json's
# `workers` and `seconds` fields differ. Override with WORKERS=8 or PY=python.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
WORKERS=${WORKERS:-16}
OUT=runs/v1
gen() { echo "== $1 ($2 roasts, seed $3) $(date +%T)"; $PY -m roastsim.dataset --n "$2" --out "$OUT/$1" --seed "$3" --workers "$WORKERS"; }
for i in 0 1 2 3 4; do gen "train_0$i" 20000 $((i + 1)); done
gen val 10000 11
gen test 10000 12
echo "== done $(date +%T)"
