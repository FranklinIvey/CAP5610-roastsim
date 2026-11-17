# roastsim

Physics-based coffee roast simulator that generates synthetic roasts for
training a generative model of roast settings. The physics follows the group's
spec, "Roast Simulator — Physics Model Spec" (claude.ai artifact), except where
[docs/LOG.md](docs/LOG.md) records a change.

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

```python
from roastsim import Bean, Method, Physics, relu_roast

r = relu_roast(Bean(), Physics(bed_efficiency=0.85), Method(), gas_flow=0.6, ramp_rate=3.0, drop_temp=205.0)
r.status, r.events.first_crack, r.outcomes
```

Generate a training dataset (coffees from nine origin/process types, roasters and plausible heat profiles; 7-16 min
roasts; 100,000 balanced roasts take about 80 min on 16 cores):

```bash
.venv/bin/python -m roastsim.dataset --n 100000 --out runs/v1 --seed 0 --balance
```

`runs/v1/curves.npz` holds BT, ET and rate of rise on a 1 s grid (zero-padded, `length` per
roast); `runs/v1/roasts.jsonl` holds each roast's inputs, events and outcomes, including the
target `roast_degree` (ground L* after the drop, 0 = L* 35, 1 = L* 17). See docs/GUIDE.md,
"Making a dataset".

- [docs/V1.md](docs/V1.md): **v1 summary**: what changed from v0 (crack by color, crack heat, coffee types, machine units, no NaN in the arrays)
- [docs/V0.md](docs/V0.md): **v0 summary**: what the simulator does, what varies, what each data point holds, where to add noise
- [docs/GUIDE.md](docs/GUIDE.md): **start here**, a plain-language overview of the model and its decisions
- [docs/LOG.md](docs/LOG.md): what was done and what it showed
- [docs/SOURCES.md](docs/SOURCES.md): papers used, and papers and roast logs we still need
- [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md): every modeling choice that is not a published value

Validation scripts in `validation/` reproduce every fitted number from the source data.
