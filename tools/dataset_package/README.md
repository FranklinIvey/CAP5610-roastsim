# roastsim v1 dataset

120,000 simulated coffee roasts, each a set of temperature curves with labels saying how
dark the roast came out. Made for training a model that reads a roast's bean-temperature
curve and predicts its roast level.

The roasts come from a physics simulator of a gas-heated shop drum roaster (repo `cfr-sim`,
git tag `v1`, made 2026-10-28). Each roast draws its own coffee, roaster and heat profile, so
no two are alike. There is no measurement noise: the curves are smooth.

## What's in the zip

```
roastsim_v1/
  README.md          this file
  npz_to_csv.py      converts one curves.npz to CSV (needs only numpy)
  SHA256SUMS         checksum of every file below
  train_00/ ... train_04/   training data, 20,000 roasts each
  val/               validation, 10,000 roasts
  test/              test, 10,000 roasts
```

Each split folder holds the same three files:

| File | What |
|---|---|
| `curves.npz` | the curves and the three labels, as numpy arrays (below) |
| `roasts.jsonl` | one line of JSON per roast: everything drawn for it and everything that came out |
| `summary.json` | how the split was made: roast count, random seed, color histogram |

The splits share no roasts (each uses its own block of random seeds). Use `train_*` to
train, `val` to tune, `test` once at the end.

## Check the download

The zip comes with `roastsim_v1.zip.sha256`. Check the zip, then (after unzipping) every file:

```bash
sha256sum -c roastsim_v1.zip.sha256          # Linux; macOS: shasum -a 256 -c
cd roastsim_v1 && sha256sum -c SHA256SUMS
```

On Windows (PowerShell): `Get-FileHash roastsim_v1.zip` and compare with the number in the
`.sha256` file.

## What one roast is

A roast is logged once a second from charge (beans in, t = 0) to drop (beans out), 7 to 16
minutes. Four curves, all in °C:

| Curve | What it is |
|---|---|
| `bt` | **bean temperature**, as the roaster's bean probe shows it. The probe starts hot (170–220 °C, the preheated drum), falls as it meets the cold beans, bottoms out at the "turning point" after a minute or two, then climbs. This is the curve a classifier should read. |
| `et1` | environment temperature: the hot gas going into the drum (the heat setting the roaster follows) |
| `et2` | environment temperature: the gas leaving the drum after passing over the beans. Dips 30–60 °C at charge, then climbs. |
| `ror` | rate of rise of `bt`, °C per minute, over the last 15 s. **0 for the first 15 s** (not defined yet), then strongly negative while the probe falls. |

First crack (the beans' audible pop) shows in the curves only as a sag in the rate of rise; it
is not marked in `curves.npz`. Its time is in `roasts.jsonl` (`events.first_crack`).

## Labels

Three numbers per roast:

| Label | Range | Meaning |
|---|---|---|
| `roast_degree` | 0–1 | how dark: from the ground coffee's color (L*) after the drop. 0 = L* 35 (light, just short of first crack), 1 = L* 17 (very dark). Linear in L*: `L* = 35 − 18 × roast_degree`. |
| `roast_loss` | ~0.06–0.28 | fraction of the green weight lost (water plus dry matter burned off) |
| `development_time` | 0–~560 s | seconds from first crack to drop; **0 if the roast was dropped before first crack** (about 30 % of roasts) |

The dataset has no roast-level names (City, Full City, ...): pick cut points in
`roast_degree` (or L*) to make classes. Color is spread nearly evenly: each tenth of
`roast_degree` holds 9–12 % of the roasts (see `summary.json`).

## curves.npz

A `.npz` is a zip of numpy arrays. With `n` roasts in the file:

| Array | Shape | Type | What |
|---|---|---|---|
| `t` | (960,) | float32 | time of each column, s: 0, 1, ..., 959 |
| `length` | (n,) | int32 | seconds logged for each roast (421–960) |
| `bt`, `et1`, `et2`, `ror` | (n, 960) | float32 | the curves; row i is roast i |
| `target_roast_degree` | (n,) | float32 | label |
| `target_roast_loss` | (n,) | float32 | label |
| `target_development_time` | (n,) | float32 | label, s |

Every roast has 960 columns but is only `length[i]` seconds long; **after its drop the row is
padded with 0**. Use `length` to cut the padding off or to mask it. There is no NaN anywhere.

Row `i` of the arrays is the roast with `"index": i` in `roasts.jsonl`.

### Reading it in Python

```python
import numpy as np

z = np.load("roastsim_v1/train_00/curves.npz")
print(z.files)                       # names of the arrays

bt = z["bt"]                         # (20000, 960); load each array once and keep it:
length = z["length"]                 # every z["..."] decompresses the array again
y = z["target_roast_degree"]

i = 0
bt_i = bt[i, :length[i]]             # roast 0, padding removed
mask = np.arange(bt.shape[1]) < length[:, None]   # True where data is real, for all roasts
```

All five training shards together:

```python
shards = [np.load(f"roastsim_v1/train_0{k}/curves.npz") for k in range(5)]
bt = np.concatenate([s["bt"] for s in shards])                    # (100000, 960)
length = np.concatenate([s["length"] for s in shards])
y = np.concatenate([s["target_roast_degree"] for s in shards])
```

Memory: one curve array of a training shard is 77 MB (20,000 × 960 × 4 bytes); all four
curves of all five shards is about 1.5 GB.

A quick plot:

```python
import matplotlib.pyplot as plt
plt.plot(z["t"][:length[i]], bt_i, label="BT")
plt.xlabel("s"); plt.ylabel("°C"); plt.legend(); plt.show()
```

Other languages: MATLAB has no built-in `.npz` reader; R has the `RcppCNPy`/`reticulate`
packages. Easiest is to convert to CSV (next section).

### Reading roasts.jsonl

```python
import json
roasts = [json.loads(line) for line in open("roastsim_v1/train_00/roasts.jsonl")]
r = roasts[0]
r["coffee"], r["family"], r["events"]["first_crack"], r["outcomes"]["ground_L"]
```

or `pandas.read_json("roasts.jsonl", lines=True)` (nested fields come out as dicts;
`pandas.json_normalize(roasts)` flattens them to columns like `events.first_crack`).

## Converting to CSV

```bash
python npz_to_csv.py val/curves.npz                  # all 10,000 roasts in val
python npz_to_csv.py val/curves.npz --first 100      # roasts 0-99
python npz_to_csv.py val/curves.npz --index 0 5 42   # just these
python npz_to_csv.py val/curves.npz --out-dir csv/   # write somewhere else
```

It writes two files (next to the `.npz` unless `--out-dir` is given):

- **`val_curves.csv`**, long format, one row per roast per second, padding removed:

  ```
  index,t,bt,et1,et2,ror
  0,0,173.046,261.723,258.801,0.000
  0,1,170.167,261.728,255.779,0.000
  ```

- **`val_labels.csv`**, one row per roast. `first_crack` is blank for roasts dropped before it.

  ```
  index,length,roast_degree,roast_loss,development_time,coffee,family,first_crack,drop,ground_L
  0,813,0.988562,0.196201,319.351,sumatra_wet_hulled,hump,493.045,812.397,17.206
  ```

Join them on `index`. A whole split is big as CSV: `val` makes 6.8 million rows (270 MB) in
about 20 s; a training shard twice that. Excel stops at about 1 million rows, so use
`--first 1000` or less for a spreadsheet.

In pandas, back to one row per roast:

```python
import pandas as pd
c = pd.read_csv("val_curves.csv")
bt = c.pivot(index="index", columns="t", values="bt")   # roasts x seconds, NaN after the drop
```

## roasts.jsonl fields

Units: temperatures °C, times s, moisture kg water per kg dry matter.

| Field | What |
|---|---|
| `index` | row in `curves.npz` |
| `seed` | random seed that reproduces the roast in the simulator |
| `coffee` | one of nine types: `ethiopia_washed`, `ethiopia_natural`, `kenya_aa`, `colombia_washed`, `central_america_shb`, `brazil_natural`, `sumatra_wet_hulled`, `robusta`, `decaf_swiss_water` |
| `family` | heat-profile shape, one of eleven: `relu`, `hump`, `two_stage`, `front_loaded`, `back_loaded`, `crash`, `flick`, `baked`, `slow_start`, `stall`, `random_spline` |
| `bean` | the green coffee: `moisture`, `density` (kg/m³), `volume` (one bean, mm³), `initial_L` (green color) |
| `physics` | the roaster and probes: heat-transfer settings, `probe_offset` (the bean probe's fixed reading error, °C), `probe_K` (its speed, 1/s), first-crack color `first_crack_L` and heat `crack_heat` (kJ/kg) |
| `profile` | the heat setting over time (`times`, `temps`), and `drop_temp`, the probe BT at which the beans were dropped |
| `probe_start` | bean probe reading at charge |
| `events` | `turning_point`, `dry_end` (probe BT reaches 150 °C), `first_crack` (null if never reached), `drop` |
| `outcomes` | `ground_L` and `whole_L` (color), `a_star`, `b_star`, `final_moisture`, `roast_loss`, `organic_loss` (dry matter lost), `first_crack_temp` (true bean temperature at crack), `total_time`, `development_ratio`, `roast_degree`, ... |
| `targets` | the three labels (same numbers as in `curves.npz`) and `reached_first_crack` |

Fields in `bean` and `physics` are what the simulator drew; a real roaster wouldn't know most
of them. Don't feed them to a classifier meant for real logs.

## Known limits

- **Simulated, shop-drum physics.** Heat comes from hot gas, as in a gas drum roaster. Small
  electric drums (Kaleido, Aillio Bullet) heat mostly through the drum wall; that isn't modelled
  yet, so these curves won't match a home roaster's log exactly.
- **No noise.** Real probes jitter; add your own noise if the model should cope with it.
- Coffee-type values are rough estimates. Roast loss may run 1–3 points low compared with real
  roasts of the same color. The exhaust curve `et2` is only roughly calibrated.
- Second crack is not modelled.
