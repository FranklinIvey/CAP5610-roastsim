# Work log

Newest first. Each entry says what was done, why, and what it showed. Code
details are in git history; sources in [SOURCES.md](SOURCES.md); modeling
choices in [ASSUMPTIONS.md](ASSUMPTIONS.md).

## 2026-11-02: Chronos-2 embeddings, compared by input

Question (user, after the professor's feedback): can a time-series foundation model's
embeddings of a roast carry the labels? One model at a time; this round varies the input,
not the model. Scripts in `embed/` (separate env `.venv-fm`, `embed/requirements.txt`).

- Model `amazon/chronos-2` (chronos-forecasting 2.3.2, CPU). It takes several curves at once
  as one multivariate series (they inform each other), so `bt+ror` gives one embedding per
  roast: per-curve encoder patch outputs averaged over the patches holding data, laid end to end.
- **It z-scores every curve on its own before encoding** (InstanceNorm), so absolute
  temperature and spread are gone and pre-normalizing to fixed limits changes nothing; the
  embedding sees shape and length. Checked: a roast embeds identically alone or left-padded
  in a batch (max diff 5e-7).
- 3,000 val roasts, 300 per tenth of roast_degree; six inputs; 3-11 min each on 16 cores.
  `docs/chronos2_umap_inputs.png` (UMAP, n_neighbors 15, min_dist 0.1, colored by the three labels;
  viridis, each scale clipped to its 2nd-98th percentile: the user found the one-hue blue ramp
  too hard to read groupings in).
- What each embedding keeps, measured in the embedding itself (not the UMAP): correlation of
  a roast's value with the mean of its 10 nearest neighbours, and the share of neighbours with
  the same profile family (chance 0.09) or coffee type (chance 0.11):

  | Input | degree | dev. time | loss | length | family | coffee |
  |---|---|---|---|---|---|---|
  | bt | 0.66 | 0.77 | 0.74 | 0.98 | 0.26 | 0.12 |
  | ror | **0.81** | **0.88** | 0.79 | 0.94 | 0.30 | 0.12 |
  | et1 | 0.09 | 0.25 | 0.08 | 0.90 | **0.89** | 0.11 |
  | et2 | 0.41 | 0.50 | 0.47 | 0.88 | 0.66 | 0.11 |
  | bt+ror | **0.81** | **0.89** | **0.81** | 0.97 | 0.30 | 0.12 |
  | all four | 0.67 | 0.75 | 0.68 | 0.92 | 0.79 | 0.11 |

- Reading: RoR is the useful input; BT alone is weaker (its level, the main color cue, is
  normalized away) and adds little to RoR. ET1 is the commanded heat profile, so its
  embedding sorts by profile family and says almost nothing about the labels; adding the ETs
  to BT + RoR pulls the layout toward family and hurts. Every embedding keeps roast length.
  Coffee type is not visible in any (expected: its effects are small next to the profile).
- Not done (out of scope for now, user's choice): baselines, a classifier on the embeddings.

## 2026-11-02: v1 dataset packaged for the group

- `tools/package_v1.py` writes `runs/release/roastsim_v1.zip` (1.21 GB; gitignored) and
  `roastsim_v1.zip.sha256`. Inside: all seven splits as generated, a README for people without
  the repo (`tools/dataset_package/README.md`: contents, labels, the .npz layout, reading it in
  Python, CSV conversion, known limits), `npz_to_csv.py` (numpy only; long-format curves CSV
  plus a per-roast labels CSV) and SHA256SUMS for every file. The .npz files are stored, not
  recompressed (already deflated); the JSON is deflated.
- Checked from a fresh copy: zip hash, all 23 file hashes, the README's numpy and JSON
  snippets, and the converter (val: 10,000 roasts to 6,800,154 rows = sum of `length` + header,
  17 s). The pandas snippets in the README were not run (pandas is not in the venv).
- zip SHA-256 112578615c75ac64043d9ada0640f273829bb09e218b5d95714cd94473e5386d.

## 2026-10-28: v1 frozen (final)

- Tag `v1` moved to the commit after the dataset log and the plot fix. `runs/v1` was made at
  6e1bcf8; nothing under `roastsim/` changed since, so the tag reproduces it exactly.

## 2026-10-28: v1 dataset generated

- `tools/generate_v1.sh` at tag `v1` (6e1bcf8), 11:46–12:49 (63 min, 16 workers):
  train_00–04 5 × 20,000, val 10,000, test 10,000; all 120,000 valid, none gave up,
  mean 3.5 tries per roast (~10 min per 20,000). `runs/v1` is 1.5 GB (gitignored).
- Checked: every count is as requested; no NaN in any array; every BT curve is unique
  within and across splits (MD5 of the logged part), so no split shares a roast.
- Every split covers L* 17.0–35.0 (median 25.7–25.9), roast degree 0–1, roast loss
  6–28 %, development 0–556 s. Roast-degree tenths: 1,773–2,371 per 20,000 (lightest
  and darkest tenths fullest). Coffee types 955 (robusta) to 1,282 (decaf) per 10,000.

## 2026-10-28: ET2 dip roughly calibrated; one data point plotted (v1 re-tagged)

User asked for a rough calibration of ET2 from published exhaust data. Found:
Bottazzi 2012 Fig. 8(e), measured industrial drum outlet as T/T_ref (T_ref not given;
read as kelvin, the bean panel then gives a ~100 °C turning point and ~220 °C drop):
~214 °C at charge, ~172 °C early (dip ~40 °C), ending about at BT. Vosloo 2017
App. G (Genio 6) plots only the inlet-air probe, which itself dips 25–50 °C at charge
and recovers over minutes; his exhaust thermocouple was not plotted. A roasting blog
quotes 30–60 °C for Probat UG-15 / Giesen W6A, low point 60–90 s (unsourced).
Hernández 2007 has no outlet data in its figures. Change: ET2 mixes bed exit gas (share
`et2_bed_share`, uniform 0.25–0.55 per unit) with gas at the inlet temperature
(bypass). Trial (1,000 roasts, seed 3): dip 26–79 °C (5–95 %, median 49), minimum at a
median 80 s; ET2 − BT at drop 13–67 °C (median 38), larger than Bottazzi's ~0.

`tools/plot_one_roast.py` → `docs/example_roast.png`: one data point (seed 7: Swiss
Water decaf, flick profile, roast degree 0.72, development 99 s). It lost 10.4 %,
low for that color (real ~13–16 %); see the roast-loss open item.

## 2026-10-28: two ET probes (v1 re-tagged)

User: log both an inlet-gas ET with probe lag and offset (ET1) and the gas leaving
the beans (ET2), and choose later. ET1 = commanded inlet through a 10 s probe
(±10 % per unit) plus a unit offset; ET2 = exit gas T_b + (1 − E)(T_gi − T_b)
through a 30 s drum-and-probe lag (±20 %) plus its own offset (ASSUMPTIONS P2).
`curves.npz` now holds `bt`, `et1`, `et2`, `ror` (v0's `et` was the exact
commanded inlet). The lag filter is exact for signals linear between samples (a
held-sample version trailed a ramp by half a step). Trial (1,000 roasts, seed 3):
ET2 dips 82–168 °C below charge ET (5–95 %, median 121), minimum at 59–106 s;
ET2 − BT at drop 3–40 °C. Probably too deep for real drums (no drum thermal mass
or bypass gas).

## 2026-10-28: crack heat moved into the coffee; RoR window 15 s (v1 re-tagged)

User: crack heat is a property of the coffee, so it is now drawn in the coffee-type
Gaussian, N(12.5, 6.25) kJ/kg clipped to 0–25, the same for every type (was uniform
0–25 per roast; `--coffee independent` keeps that). RoR window 30 → 15 s
(`Method.ror_window`, `logs.rate_of_rise`): more responsive, more noise on noisy BT.
Trial (1,000 roasts, seed 3): crack heat 12.6 ± 5.9, 1.6 % at 0 and 2.0 % at 25;
roast_degree tenths 79–115; 3.47 draws per kept roast; no NaN.

## 2026-10-28: why draws are rejected, and whether to screen them

User asked whether profile parameters that give out-of-range roasts could be skipped
instead of simulated. Every draw of `one_roast`'s loop logged (scratch script; 3,000
roast seeds × 6 draws = 18,000 draws, v1 settings). Fates of all draws: ok 32 %,
never reached the drop in 16.5 min 21 %, too light (L* > 35) 17 %, ET slope over
20 °C/min (rejected before simulating, free) 16 %, under 7 min 9 %, shape outside the
ET limits (free) 4 %, over 16 min 1 %, too dark 1 %. Of simulated draws 40 % are
kept (2.44 simulations per kept roast). Free pre-rejections dominate for crash
(46 %), stall (44 %) and random_spline (61 %).

A logistic screen on the draw's parameters (base ET, drop, gas flow, bed efficiency,
flow exponent, ET level at the end and on average, family; quadratic terms), held-out
third: keeping 99.5 % of good draws, it skips 23 % of simulations (2.44 → 1.89 per
kept roast); keeping 99.9 %, 1.98. Not adopted: about a 20 % saving on an hour's run,
and a learned screen quietly removes the rarest valid roasts (the 0.1–1 % it
misjudges), changing the dataset. Most rejections depend on the coffee and roaster
draws together with the profile, which the screen can't see well.

## 2026-10-28: drop log-uniform above 155 °C (v1 re-tagged)

User asked to test a log distribution of drop BT to skew away from dark roasts.
Reweighting the 4,000-roast uniform-drop trial (kept roasts don't depend on how the
drop was drawn) by each candidate density, roast_degree tenths fullest/emptiest:
uniform 3.84; log-uniform in T 3.03; log-uniform in (T − T0): T0 145 → 1.47, 150 →
1.39, 155 → 1.30, 157 → 1.27, 164 → 9.7 (piles up at the light end). Confirmed by a
real run with T0 = 155 (`DROP_LOG_FLOOR`; 4,000 roasts, seed 3): tenths 432, 407,
348, 390, 396, 343, 402, 396, 410, 476 (1.39); 3.42 draws per kept roast (3.31
uniform). Adopted; the `v1` tag moved to this commit. The first v1 generation was
stopped in its first shard and its empty output deleted.

## 2026-10-28: v1 frozen

Tagged `v1` (a dataset/release name; the physics is still `Method.version = "v0"`);
summary in `docs/V1.md`. Arrays now hold no NaN (user): RoR stored as 0 for its first
30 s, curves zero-padded after the drop, `length` is the mask.
`tools/generate_v1.sh`: unbalanced, same split sizes and seeds as v0.

## 2026-10-28: how predictable color is from easy markers; browning spread ±25 %

Question (user): after today's changes, how strongly does color follow drop
temperature and other easy markers? R² of quadratic fits, color-balanced subsets
(v0 test set; 4,000-roast trials, seed 3):

| | v0 | browning ±15 % | browning ±25 % |
|---|---|---|---|
| color from drop BT | 0.881 | 0.920 | 0.902 |
| color from drop + development time | 0.885 | 0.956 | 0.951 |
| color from BT gained after crack (cracked roasts) | 0.764 | 0.964 | 0.963 |
| color from drop + true browning speed (hidden) | 0.970 | 0.959 | 0.955 |
| roast loss from drop | 0.801 | 0.844 | 0.847 |
| development time from drop + roast time | 0.877 | 0.764 | 0.757 |
| sd of ln browning speed, all roasts | 0.340 | 0.230 | 0.274 |

- Drop BT predicts color better than in v0, mostly because the archetypes'
  browning spread was narrower than v0's independent draw. Crack color adds
  nothing to drop (it sets crack timing, not final color).
- Crack by color makes "BT gained since first crack" a near-perfect color marker
  (0.96): easy if the crack is marked in the input, a learning task if not.
- Development time is now harder to read from drop and roast time (0.88 →
  0.76): it depends on when crack happened.
- Widened within-type browning sd to ±25 % (`coffees.WITHIN_SD`, ASSUMPTIONS K3):
  drop-only 0.920 → 0.902. Other factors left over beyond browning (drop +
  browning 0.955): crack heat, probe units, profile.

## 2026-10-28: figures of the new features; green color barely matters

`tools/plot_new_features.py` → `docs/crack_heat.png`, `docs/coffee_types.png`,
`docs/green_color.png`, `docs/machine_units.png` (one reference profile, default
drum). Finding: green L* 64 → 55 moves first crack 3 s (0.5 °C) and leaves final
ground L* unchanged (18.28). The third-order color model forgets its start:
(L − 15)^-2 is ~0.0005–0.0016 at the start and ~0.005 at crack, so the starting
term is swamped by the accumulated clock. Decaf's darker green therefore does not
persist into the roasted color, while Swiss Water reports that it does; a
real-coffee check would need ground L* of roasted decaf vs its base coffee.

## 2026-10-28: drop drawn evenly; trial with all new features

User: draw drops evenly rather than aiming at a roast degree; color need not be
flat. `DROP_RANGE` 165–235 °C (displayed BT), uniform; `DEGREE_TO_DROP`,
`AIM_RANGE`, `DROP_JITTER` removed. `--balance` still fills exact quotas.

Trial (4,000 roasts, seed 3, archetypes, crack by color with heat, machine
units, unbalanced): 126 s on 16 cores, 3.31 draws per kept roast, none given up.
roast_degree tenths 194, 253, 282, 273, 303, 330, 407, 511, 634, 813 (dark-skewed:
color levels off at high drops). Kept drops are uneven too (7 bins of 10 °C:
220, 865, 823, 795, 593, 477, 227): the 7–16 min and color filters reject the
ends. r(drop BT, roast_degree) = 0.93. 82 % reach crack; development time
median 108 s, 95th percentile 298 s.

## 2026-10-28: machine units (probe offset and lag)

`Physics.probe_offset`: a fixed error added to everything the roaster sees (logged
BT, dry end, BT triggers including the drop; `Method.probe_start_temp` is the
displayed reading). The dataset draws one per roast with a small lag variation
(ASSUMPTIONS P1): units of one roaster model, as the user asked, not a mix of
machines. Earlier test (pre-commit tests above): a mix of very different probes
(sd 8 °C, K 0.016–0.063) only weakens the drop–color correlation when machines
are pooled; within one machine it is unchanged (r 0.90), so the wide mix was
dropped.

## 2026-10-28: coffee archetypes

`roastsim/coffees.py`: nine origin/process types (Ethiopia washed and natural,
Kenya AA, Colombia washed, Central America SHB, Brazil natural, Sumatra
wet-hulled, robusta, Swiss Water decaf), each a multivariate Gaussian over the
coffee parameters (ASSUMPTIONS K1–K3). The dataset draws them by default
(`--coffee archetypes`; `--coffee independent` is v0's draw) and records the type
in `coffee`. Research: web search of trade tables (bulk density by origin,
screen sizes by grade, moisture norms, wet-hulled moisture, decaf and natural
roasting behaviour) plus Mutovkina 2023 (moisture and density of six origins).
No source measures browning speed by origin, so those factors follow documented
directions (sugar content, decaf roasting speed) with judged sizes.

Trial (2,000 roasts, seed 3, unbalanced): 3.29 draws per kept roast, none given
up. By type: crack temperature 186.4 (decaf) to 193.5 °C (robusta), sd ~3.8
within a type; dry end 397 s (Ethiopia natural, small beans) to 434 s (Sumatra,
12.5 % moisture); 72–81 % reach crack; mean roast_degree 0.49–0.56.

## 2026-10-28: first crack absorbs heat (step B)

`Physics.crack_heat` (kJ/kg dry matter), `blocks.crack_rate`: each bean cracks at
its own ground L*, thresholds ~ N(L_c, 3) across the batch, 5 % cracked at the
coffee's crack color; the batch absorbs `crack_heat` as it cracks. New energy term
`crack`. Literature (SOURCES, "Used for first crack"): Al-Shemmeri 2024 implies
~10–30 kJ/kg, Kelly & Scott 2014 much less; the dataset samples 0–25 uniformly
(ASSUMPTIONS F3). Prototype runs (scratch): at 25 kJ/kg the rate of rise after
crack sags from ~9 to ~6 °C/min for ~2 min and the drop comes ~1 min later; at
3 kJ/kg the change is under 1 °C/min.

Trial vs step A (800 roasts, seed 3): development time 98 → 106 s, mean
roast_degree 0.52 → 0.50, draws per kept roast 3.10 → 3.35, crack temperature
188.5 ± 4.8 °C.

## 2026-10-28: first crack set by color (step A)

`Physics.first_crack_L`: if set, first crack fires when ground L* falls to it
(an exact solver event on the color clock) instead of at `first_crack_temp`.
The dataset draws it per coffee, N(29.7, 1.0) clipped ±2.5 (ASSUMPTIONS F2).
`Outcomes.first_crack_temp` records the true bean temperature at crack;
`roast_progress` now counts from it. `Physics()` still cracks at 190 °C, so
calibration and validation scripts are unchanged; `color_scale` now sets the
crack temperature rather than the crack color (C4).

Trial (800 roasts, seed 3): crack at 188.4 ± 5.2 °C true bean temperature
(5–95 %: 180–197), crack L* 29.8 ± 1.0, 77 % reach crack, 3.1 draws per
kept roast (unchanged).

## 2026-10-28: pre-commit tests of the proposed changes; first-crack literature

**Question.** Ground color tracks drop temperature (r ≈ 0.9). Before changing the
generator, test which proposed changes make the curve, not just the drop, carry
the color: machine probe (lag and offset), first crack set by color (A), a crack
signature in the curve (B), correlated coffee types.

**Method** (scratch scripts, not in the package): 4,000 unbalanced roasts per
variant, same seeds. Roast degree predicted by ridge regression (features and
squares, 70/30 split) from drop BT only; from ~20 hand features of the BT curve
(a stand-in for an embedding), with and without the first-crack time; and from
the curve plus the hidden factors (browning speed, green L*, probe offset) as a
ceiling. R²:

| Variant | Drop | Curve, no FC time | Curve + FC time | Ceiling |
|---|---|---|---|---|
| v0 | 0.870 | 0.884 | 0.884 | 0.984 |
| machine: K log-uniform 0.016–0.063 /s, offset sd 8 °C | 0.582 | 0.751 | 0.848 | 0.972 |
| A: crack at ground L* ~ N(29.7, 1.0) | 0.870 | 0.884 | 0.952 | 0.990 |
| A + machine | 0.582 | 0.751 | 0.934 | 0.976 |
| toy: log browning speed ~ density, ρ 0.7 (invented) | 0.880 | 0.895 | 0.896 | 0.986 |

- In v0 the curve adds almost nothing to the drop; the rest is the hidden
  browning speed.
- The machine probe breaks the drop shortcut. A fixed-temperature crack time then
  helps as a known reference point (reveals the offset).
- A closes about two thirds of the gap to the ceiling, but only through the crack
  time: crack still leaves no mark on the curve. B is what would move this gain
  into the curve itself.
- A gives true crack temperatures of 189 ± 5 °C (probe 175–187 °C); 77 % of
  roasts reach crack (v0: 69 %).
- Correlated coffee types barely change predictability; they are for realism.

**First-crack literature.** Fadai et al. 2017: no accepted physical explanation
of first crack. Geiger et al. 2005: CO2 and reaction water start at 180–200 °C
bean core, no crack signature reported. **Al-Shemmeri 2024 (EngD)** is the one
quantitative source: a model without crack physics, fitted before crack, runs
5–18 °C hotter than measured within ~100 s after crack, residuals rising then
falling (Fig. 6.19, PDF p. 317; spouted bed, 3–10 min roasts). He proposes an
endothermic event around first crack, before the exotherm, and cites Geiger
2004 (ETH thesis) as evidence it is not water or CO2 release. The thermocouple
rate of rise shows a minimum then a rise (Fig. 3.40, p. 180); "exothermic
onset" probe temperatures 212–217 °C, depending on thermocouple size (Table 3.13).

## 2026-10-27: v0 dataset generated

`tools/generate_v0.sh` (tag `v0`) into `runs/v0/` (gitignored, 1.2 GB), 16 workers,
21:24–22:28 (64 min; ~9 min per 20,000 roasts).

| Split | Roasts | Seed | Minutes |
|---|---|---|---|
| train_00 … train_04 | 20,000 each | 1–5 | 8.8–9.5 |
| val | 10,080 | 11 | 4.8 |
| test | 10,080 | 12 | 4.7 |

- val and test hold 10,080, not 10,000: `--balance` gives each of 16 workers a quota
  of ⌈10,000 / 160⌉ = 63 per roast-degree tenth, so 16 × 10 × 63. Train shards
  divide evenly (125).
- Every split is exactly balanced (equal count in each tenth of roast degree).
- 120,160 roasts, 120,160 distinct seeds: no roast in two splits.
- No NaN targets; no worker gave up; ~3.1 simulations per kept roast.
- Ranges in every split: length 421–960 s, roast loss 0.06–0.29, development time
  0–543 s; each of the 11 profile families holds 8.5–9.6 % of a split.

## 2026-10-27: fix: balanced datasets from consecutive seeds shared roasts

In `--balance` mode, dataset seed s gave worker w the random seeds from
s·10⁷ + w·10⁶, so with 16 workers seed s's worker 15 started exactly where seed
s+1's worker 5 did: e.g. a train set (seed 1) and a test set (seed 2) would have
contained the same roasts. Now each dataset seed owns a block of 10⁹ random seeds
and each worker 10⁶ inside it (`dataset.worker_starts`; test checks 4 seeds × 64
workers never overlap). Found after the `v0` tag; datasets generated from the
tag with consecutive seeds should not be used as separate splits.

## 2026-10-27: v0 frozen

Tagged `v0`; summary in `docs/V0.md`.

## 2026-10-27: roasts up to 16 min; path-variety plot

- Accepted roast time widened from 7–12 to **7–16 min** (Anokye-Bempah roasted
  for 16 min); profile horizon 900 → 1020 s so shapes stay defined to the end.
  Physics unchanged. Balanced trial (4,480 roasts, 136 s on 16 cores): roast
  times spread across 7–16 min (322–603 per minute bin); fewer redraws (3.1 per
  kept roast, was 4.7) since the window accepts more.
- Maximum temperatures: ET capped at 290 °C; drop BT (probe) up to ~237 °C
  (99th percentile ~230); a roast is rejected if the true bean temperature
  passes 260 °C (`Method.max_bean_temp`).
- `validation/path_variety.py` → `docs/path_variety.png`: BT curves that share
  an end condition. Same final color (degree 0.9 ± 0.02): roasts of 8–15.5 min
  by visibly different routes. Same total time (14 min): BT at half-time spans
  112–176 °C. Same drop temperature (190 °C): 7.5–15 min.

## 2026-10-27: more varied ET/BT curves (Anokye-Bempah Fig. 1)

Grounding from the user: the project encodes ET + BT time series with foundation
models and classifies the encodings, so curve variety matters.

Anokye-Bempah 2025 Fig. 1 shows BT curves that run nearly straight (slow start),
stall and recover (negative RoR), flatten mid-roast (extended Maillard) and
cross each other. Ours all decelerated: BT's late rate of rise exceeded its
mid-roast rate in only 1.8 % of roasts. In a gas drum the beans heat in
proportion to ET − BT, so a straight BT needs ET climbing all roast and a stall
needs ET cut close to BT.

Added families: `slow_start` (ET climbs 40–90 °C through the roast),
`stall` (deep smooth cut mid-roast, then recovery), `random_spline`
(shape-preserving spline through a 4–8 knot random walk, ± 18 °C per step).
Late/mid RoR ratio after the turning point, median per family: slow_start 0.89
(Anokye-Bempah's slow start ≈ 0.9), flick 0.87, stall 0.87 (10–90 %: 0.60–1.11),
random_spline 0.84, … relu 0.75, hump 0.73, crash 0.65. `docs/profile_variety.png`.
Cost: random_spline needs ~11 draws per kept roast, crash ~10, others 3–6.

**BT probe start fixed:** the probe began at the charge ET (spec default), so
every BT curve started at 250–290 °C. It now starts at the preheated drum's
reading, 170–220 °C per roast (preheated Kaleido M2 ~190, Vosloo's Genio ~170).

## 2026-10-27: roast loss and development time as targets

**Organic roast loss** (dry matter burned off; `blocks.organic_loss`,
`validation/roast_loss_fit.py`), fitted to Schenker 2000 Figs. 9 and 12 (ORL
digitized into `validation/data/schenker2000_*_orl.csv`, roast loss into
`*_rl.csv`), driven by the same measured core temperatures as the drying fit.
Three forms tried:
- depletion, dORL/dt = k(T)(c − ORL)^n: collapsed to a hard 8.3 % ceiling
  with parameters at bounds;
- temperature-dependent plateau, dORL/dt = k(T)(a(T − T0) − ORL): went flat
  at 220 °C, where the data keeps creeping up (5.0 → 6.6 % from 8 to 14 min);
- **power law in an Arrhenius clock, ORL = a (I/100 s)^m, adopted:** a 0.0292,
  E_a 368 kJ/mol, m 0.232; ORL RMSE 0.52 % overall (0.22–0.81 per run). E_a
  and m trade off.
Total roast loss = 1 − (1 − ORL)(1 + X)/(1 + X0), not fitted: matches Schenker's
measured roast loss to 0.3–1.0 % at 220 °C; 2.6 % low at 260 °C (the known
3-minute-roast drying limit). Every roast now reports `outcomes.organic_loss`
and `outcomes.roast_loss`.

**Absolute level, an open question.** On the README reference roast, roast loss
runs 9.4 % (degree 0.39) to 14.6 % (0.91), a few points under real numbers
(City roasts typically 12–13 %; Schenker 15.8 % at L* 24). The color model run
along Schenker's measured temperatures gives L* 17.5–18.8 where he measured 24,
which looked like a temperature-scale offset, but the offset needed differs by
process (29 °C at 220 °C, 18–22 °C at 260 °C), so it is more likely that his L*
instrument reads differently (Anokye-Bempah 2025 report large between-study
L* differences). Not corrected; real roast logs with weights can check it.

**Targets** in the dataset: `roast_degree`, `roast_loss`, `development_time`
(0 s if dropped before first crack, with `reached_first_crack`), in each
record's `targets` and as `target_*` arrays in `curves.npz`. Trial (2,080
balanced roasts): roast loss 8–17 % (5–95 %); color explains 66 % of roast loss,
color + starting moisture 82 %, so roast loss carries information color
doesn't; at degree 0.7–0.8 roast loss spans 10.1–13.8 %. Development time is
89 % explained by color (both follow the drop).

## 2026-10-27: curved profile families; drop temperature drives the target

User asked for more shapes, with curvature, and for ones that skew light or
dark to make `--balance` easier.

**Shapes added** (`roastsim/dataset.py`, plot in `docs/profile_families.png`),
after Anokye-Bempah 2025's seven deliberately different roast profiles (their
Table 1: fast start, slow start, medium, production, exaggerated flick,
negative RoR, extended Maillard) and roasting practice (Rao's declining rate of
rise; "crash" and "flick"): `front_loaded` (exponential decay of heat),
`back_loaded` (heat rising and levelling off), `crash` (smooth sigmoid cut of
20–50 °C near first crack), `flick` (decay, then a smooth late rise of
10–25 °C), `baked` (sigmoid drop to a low plateau mid-roast, partial
recovery). ET slopes capped at 20 °C/min; the linear families stay.

**Finding: shape barely moves the target.** In a 4,000-roast trial every family
had mean roast_degree 0.52–0.59 and the same histogram. Probe drop
temperature alone explains most of it (r = 0.93; degree ≈ 0.06 at 170 °C,
0.57 at 190, 0.87 at 210, residual sd 0.09). The expected skews (crash/baked
light, flick/back-loaded dark) don't appear once the drop temperature is drawn
independently. Shape changes the curve the classifier sees, not the color.

**So balance is done through the drop:** a target roast_degree is drawn
(uniform over −0.1 to 1.1), mapped to a drop temperature by the trial's
medians (`DEGREE_TO_DROP`) ± 3 °C. Aiming only at 0–1 left both end tenths
thin (jitter and the 7–12 min / color filters pull extremes inward). Even so
the darkest tenth stayed at ~half the fullest (232 vs 540 of 4,000).

**`--balance` now fills quotas while generating** (each worker keeps a roast
only if its tenth isn't full) instead of subsampling afterwards: exactly flat,
400 per tenth of 4,000, at about twice the time of an unbalanced run (200 s
vs 104 s per 4,000 on 16 cores; 100,000 balanced ≈ 80 min). The crash family
needs the most draws (~8 per kept roast; others 2.6–4.7).

## 2026-10-27: target as normalized color; plausible profiles only

User feedback: train on color, not string labels; the two labels were
confusing; sampled profiles looked implausible and many never finished.

- **Target:** `roast_degree` = (35 − ground L*) / 18, in [0, 1] (`roastsim/target.py`).
  The City/Full City labels (`labels.py`, `validation/roast_levels.py`,
  `level_crack`, `level_color`) are removed; `roast_progress` stays as a
  diagnostic. The finding that the user's samples are named by weight loss stands.
- **Profiles:** three smooth families (flat-then-falling, rise-then-falling,
  two-stage decline), slopes ≤ 12 °C/min, no late rises, ET within 185–290 °C.
  The "free" family (any shape, incl. jumps and rises to 280 °C) is gone.
- **Timing:** kept only if the drop is within 7–12 min. Solving the ET level
  for a target time (brentq) was tried first: exact times, but ~6 simulations
  per draw and 5.4 min per 3,000 roasts. Rejection sampling (one simulation per
  draw, ~3 draws per kept roast) is ~7× cheaper: 54 s per 3,000.
- **Drop range** set by trial for an even target spread: 185–232 °C (too dark),
  175–225, 172–218, 165–215, 168–212 (darkest tenth empty), 168–220: every
  tenth of `roast_degree` holds 178–508 of 3,000. `--balance` equalizes.
- Earlier today's generator also failed often because it drew blind: ~4 in 10
  draws never reached their drop temperature within 20 min, and kept roasts
  ran 7–19 min.

## 2026-10-27: dataset generator

`roastsim/dataset.py` (`python -m roastsim.dataset`): per roast, a random coffee
(moisture 9–13 % wb, volume 110–190 mm³, density 1150–1350, green L* 60–64,
drying_scale, color_scale), a random v0 roaster (bed efficiency, flow exponent,
reaction scale, gas flow 0.3–0.75), a profile family (relu / declining / free,
in turn) and a probe drop 175–220 °C. Unreachable draws are redrawn (≤ 20).
Color uses one global `blocks.COLOR_K_REF` (from `color_two_point.py`) so
first-crack color varies between profiles as measured. Output: `curves.npz`
(bt, et, ror, 1 s grid, NaN-padded) and `roasts.jsonl`.

Trial (3,000 roasts, 45 s on 16 cores, 1.7 draws per roast; declining profiles
need 2.3): crack labels Light 777 / City 1126 / City+ 285 / Full City 270 /
Full City+ 258 / Vienna+ 284; ground L* 18.0–33.3 (5–95 %); time 426–1119 s.
The two labels agree on 53 %. A first trial with drops at 185–232 °C put 30 %
in Vienna+ and 2 % in Light (the probe reads ~8 °C under the beans at drop);
175–220 °C fixed that.

## 2026-10-27: roast-level labels

Every roast's outcomes now carry `roast_progress` f (0 at first crack, 1 at
second crack, from the true bean temperature at drop), `level_crack` (from f)
and `level_color` (from ground L*). Levels Light / City / City+ / Full City /
Full City+ / Vienna+, boundaries at f = 0, 0.6, 0.8, 1.0, 1.2 (`roastsim/labels.py`).
Source: Sweet Maria's crack-based definitions (City at the end of first crack,
City+ a little beyond, Full City at the verge of second crack, Full City+ a few
snaps in); first crack ends about +16 °C (Vosloo Table 5.2: +9 to +20), f ≈ 0.6.
L* boundaries 29.7 / 22.4 / 21.0 / 20.0 / 19.1 are the mean L* at those f over
the color reference roasts (`validation/roast_levels.py`).

**Color compresses after first crack:** City+ to Full City+ span ~3 L*, less than
the per-coffee color spread, so `level_color` partly reflects the coffee; it
does the same with a real colorimeter. Hence both labels.

**Real-data labels are noisy.** Roasters use the level names differently; some
track weight loss rather than color or crack timing. A weight-loss label needs a
dry-matter-loss model first.

## 2026-10-27: color calibrated to first and second crack

**Problem** (found generating a trial dataset of 2,000 random-profile roasts):
color kept darkening past anything measured. Calibrated at first crack only, the
spec's second-order model gave L* ≈ 6 at second crack and ≈ 1 at a dark drop;
the trial batch's median ground L* was 5. Anokye-Bempah 2025 measured 19.96 ± 1
at second crack and 17.19 ± 1.6 at the end of a 16-min roast to 237 °C.

**Fix** (`validation/color_two_point.py`): dL/dt = −k(T)(L − floor)^n. Over 8
reference ReLU roasts of different speeds, k_ref puts mean L* at first crack on
29.74 and E_a puts mean L* at second crack on 19.96; second crack = first crack
+ 26 °C (Vosloo 2017: 23–30 °C later on the probe). Scanned order 1–3 and floor
12–17. Order 1 can't hit both milestones without darkening beans during drying
(L* 44–47 at 160 °C bean, vs ~60 measured at color change). Chosen: **order 3,
floor 15, E_a 158.4 kJ/mol**; the floor must be ≤ 15.6 (1 sd below the measured
end-of-roast mean) so darker measured ends stay reachable. Spread across
profiles: ± 1.06 at first crack, ± 0.60 at second crack (measured ± 1.9, ± 1.0);
L* 55 at 160 °C; 16.7 at a very dark drop.

`COLOR_SCALE_RANGE` re-derived with the new model: 0.59–1.91 (was 0.78–1.28).

## 2026-10-27: per-coffee color factor

`Physics.color_scale` (default 1) multiplies the calibrated browning rate.
Source: Anokye-Bempah et al. 2025 roasted Ugandan, Indonesian and Salvadoran
arabicas with several profiles; all reached nearly the same color at first
crack, L* 29.7 ± 1.9. The range 0.78–1.28 moves the reference roast's L* at
first crack to 29.7 ∓ 2 sd (`validation/color_scale_range.py`). Because the ±
includes profile differences, the range probably overstates the coffee-only
spread; the paper's per-origin numbers would tighten it (SOURCES item 11).
The user's recalled image dataset (Kaggle, green/light/medium/dark photos) has
no roast curves or calibrated color, so it can't give browning speed.

Paper read (user downloaded it): the ±1.9 is the SD over 39 roasts (7 profiles on
one Ugandan coffee, 3 profiles on all three origins). Origins differed in L* for
only one of the three shared profiles, so the range is an upper bound on the
per-coffee spread; kept as is. Also from the paper, for later: L* at second crack
19.96 ± 1 (a second color check our model doesn't use yet); green coffee at 10.5 ±
0.5 % wb moisture after warehouse-like storage; first crack typically near 196 °C bean temperature.

## 2026-10-27: Task A, drying across coffees

**Data** (`validation/data/schenker2000_*.csv`, each with source, figure, page,
coffee, process and reading accuracy): Schenker 2000 moisture curves for a Costa
Rica arabica (Figs. 9, 12: 260 and 220 °C lab fluid bed; 220 °C at 5.0, 7.3,
11.1, 14.4 % starting moisture) and an arabica blend (Fig. 10: lab 260/220 °C and
a 320 kg Probat drum); bean core temperatures from thermocouples implanted in
beans (Fig. 6 lab, Fig. 7 Probat); pile temperatures at five starting moistures
(Fig. 8). Figures read at 220–500 dpi with a data-coordinate grid.

**Reading notes.** Fig. 12's caption says HTST (260 °C), but its 11.1 % series is
Fig. 9's LTLT (220 °C) series point for point, and its roast loss and time axis
are LTLT's: treated as LTLT. Fig. 8 is pile temperature, not core.

**Method** (`validation/drying_multi_fit.py`). Drying driven by measured
temperatures only, so drying is tested alone: Probat by its core curve, lab
runs by the lab core curve for their process, and the runs at other starting
moistures by the 220 °C curve shifted by Fig. 8's measured moisture effect
(stretched in time by the ratio of heating times, 1.2). A first attempt modeled
the lab heating instead; it missed the measured core curves by 12 °C and
exaggerated the moisture effect 1.5–2×, so it was dropped.

**Results.**
- The current constants (fitted to Vosloo's Brazilian coffee in a gas drum)
  predict the Costa Rica coffee at all four starting moistures to 0.22–0.33
  g/100 g. Refitting gives A 920 (was 922), B 2536 K (2500), exponent 1.9 (2).
  **Constants kept.** Starting moisture needs no extra factor.
- **Coffees differ:** the blend dries at 0.75–0.82× the Costa Rica rate, both in
  the lab and in the 320 kg Probat (fitted RMSE 0.5–0.56 g/100 g).
- **Not covered:** the 3-minute 260 °C fluid-bed runs dry faster than predicted
  (2 g/100 g) for both coffees. At that heating rate the bean surface runs far
  hotter than the core thermocouple, which a one-temperature bean can't
  represent. Kaleido and shop-drum roasts take 7–10 min, like the 220 °C runs.

**Change:** `Physics.drying_scale` (default 1, so existing results are
unchanged) multiplies the drying rate in v0; sampled over
`blocks.DRYING_SCALE_RANGE` = 0.75–1.33 (low end measured, high end mirrored).
ASSUMPTIONS D3.

**Not yet used:** Vosloo's moisture-adjusted roasts (pp. 140–147) and
Al-Shemmeri's Kenyan/Brazilian data would add coffees and test the high end.

## 2026-10-27: plan: many coffees, small electric drums

User: the project must model many types of beans, and the drying refit uses
one coffee lot. The target roasters are small electric drums.

**Kaleido (from the user):** a drum with a fan setting, a heater level, and a
PID loop on a thermocouple *inside the drum* that is the ET probe. So ET is
drum air (between inlet and outlet gas), and the controls are fan + heater
power under PID, which is the spec's v2 structure.

**Drying across coffees: data already on hand**
- Schenker 2000: Colombian, Brazilian, Ethiopian, Robusta; initial water
  adjusted to 5.6–18.2 g/100 g; implanted bean thermocouples (fluid bed).
- Vosloo 2017: one Brazilian arabica at 9.1 / 12.7 / 13.3 / 14.5 wt% and
  eight charge temperatures (gas drum).
- Al-Shemmeri 2024/2025: Kenyan arabica over many conditions (spouted bed);
  Brazilian natural in a 5 kg drum.

**Plan**
1. Fit one set of drying constants to all of these at once, using measured
   bean temperatures where available (so the roaster's heating doesn't leak
   into the drying fit). The residual spread between coffees becomes a
   per-coffee range to sample, the way the ensemble already handles disputed
   physics. Check how much of the spread bean properties (moisture, size,
   density) explain, since those are model inputs.
2. Add the drum-wall heat path (drum temperature state, heater power, contact
   heat to the bean pile, fan convection) and a heater-power PID on in-drum ET
   (Kaleido) or power/fan settings (Bullet).
3. Fit 2 to Bullet and Kaleido logs. Batch weight per log is needed; where
   missing, logs are still usable for shape with batch weight fitted, but less
   informative.

## 2026-10-27: target is home electric drums (Aillio Bullet, Kaleido)

The user's end goal is a home roaster like the Aillio Bullet or a Kaleido. What
that means for the current model:

- **What the fitted values are specific to.** None are fitted to a single bean.
  The model simulates one representative bean, but heat input is per kg of
  batch. The fits are specific to: one roaster and its probe (gas flow,
  efficiency E and probe lag K: the Genio 6 in Vosloo 2017), one coffee lot
  (drying constants: Vosloo's Brazilian arabica, ~9 wt% moisture), and generic
  ground-coffee DSC samples (reaction heat). Bean size and moisture are inputs,
  so other beans are covered as far as the equations hold, but the drying
  refit has only seen one coffee.
- **Electric home drums heat differently.** In the Bullet most beans sit
  against a hot drum wall (Al-Shemmeri 2024, PEPT), and the heat source is the
  drum itself, not hot gas. The current model has no wall-to-bean contact heat
  (ASSUMPTIONS H8), so it does not represent these machines yet.
- **Plan:** add a drum-wall heat path (drum temperature as a state, heater
  power in, contact heat from wall to beans, gas convection kept), make the
  roaster's real controls (power, fan, drum speed) usable as inputs alongside
  ET profiles, and fit to logs from the target machine. Needed: Bullet or
  Kaleido roast logs with batch weight and settings; Al-Shemmeri 2024 already
  gives the Bullet's airflow per fan setting.

## 2026-10-27: Vosloo and Schenker theses; drying and reaction heat refitted; shop-drum defaults

Vosloo 2017 (NWU MEng) is a complete measured roast in a Genio 6 gas drum:
4 kg, gas flow 0.047 kg/s (0.705 kg/(kg·min)), inlet gas, bean probe and
moisture every minute. Schenker 2000 (ETH) is saved but not yet read; it is
the next validation target (fluid bed, implanted thermocouples).

1. **Reaction heat (Block 4) refitted** to measured exotherms (Schwartzberg
   slides, slide 17): A = 5.729e12 kW/kg, H_a/R = 14,686 K, H_et = 327 kJ/kg,
   no 150 °C switch (`validation/exotherm_fit.py`, RMSE 0.022 kW/kg). In a
   roast the heat now arrives after first crack and is ~5% of the energy;
   s_r 0 vs 1 moves the drop ~1 min (it used to stall the roast).
2. **Fit to Vosloo's roast** (`validation/vosloo_genio6.py`): with the
   measured inlet curve and gas flow, the probe curve fits to 2–5 °C, but
   Schwartzberg's drying left 5.4–6.3 wt% water vs 2.3 measured: it barely
   dries below 150 °C, while the real beans dried steadily from the start.
   Vosloo reported the same with this equation.
3. **Drying (Block 3) refitted** jointly with E and K to Vosloo's probe and
   moisture: A = 922.2, B = 2500 K (was 4.32e9, 9889 K). Probe 3.2 °C,
   moisture 0.14 wt%. Independent check: half the water gone at 150 °C true
   bean temperature (Schwartzberg: ≈ 160 °C). At 200 °C the rate is within
   34% of the spec's sanity value.
4. **Defaults now describe a gas-heated shop drum:** ET = inlet gas
   (Vosloo's inlet reads 197–222 °C, so the earlier argument that a 200–280 °C
   ET must be outlet gas no longer holds); flow exponent 0.7 (sample 0.4–1.0:
   three drums keep E ≈ 0.72–0.82 across 7× flow); gas flow 0.3–0.75
   kg/(kg·min); probe K 0.02 (Vosloo fit 0.016); dry-end target 360 s (the
   spec's 285 s became unreachable with realistic drying and lag; Vosloo
   ≈ 395 s). Low gas flows are unreachable at 200–280 °C: that is the
   industrial class (≈ 0.1 with 455 °C+ inlet), kept as data.
5. `Method.probe_start_temp` added (Vosloo's probe started at 170 °C, not at
   the inlet temperature).
6. Docs: ASSUMPTIONS.md rewritten in full; new GUIDE.md (plain language).
7. Open: first crack at 190 °C true temperature may be high for shop drums
   (Vosloo heard it at probe 175–183 °C); constant gas flow; no drum-wall
   heating (wall-heated drums like the Bullet are out of scope by default).

Tests: 44 pass.

## 2026-10-27: Stefanucci patent, Schwartzberg slides, Al-Shemmeri thesis

- Stefanucci US 4,349,573: second industrial drum at ≈ 0.1 kg/(kg·min)
  (if its CFM are at gas temperature).
- Schwartzberg slides: measured exotherm curves (slide 17). Our Block 4
  releases its heat at 150–160 °C under slow heating; measurements peak at
  200–207 °C. Shape wrong, total about right (ASSUMPTIONS R5). E vs gas-flow
  curve (slide 26) suggests U·A grows with flow, against a = 0 (H5).
- Al-Shemmeri 2024 thesis: measured airflow vs fan setting for an Aillio
  Bullet and a Petroncini drum. For the Bullet, gas per kg beans spans
  ≈ 0.02–0.37 kg/(kg·min) over fan settings and batch sizes, so the fan is a
  real control there. PEPT in the Bullet: dense bed against a hot wall plus
  an in-flight stream (H8). Probe diameter effects quantified (P6).
- Download list updated: slides and thesis obtained; the Schwartzberg 2002
  DOI did not resolve for the user. Still wanted: Schenker 2000 dissertation,
  NWU thesis.
- No code changed.

## 2026-10-27: drum heat-transfer defaults, Fig. 2 check, solver fix

Code changes:
- `Physics.flow_exponent` default 0 (was 0.5): drum U independent of gas flow.
- `Physics.et_location`: "outlet" (default) or "inlet"; `batch_heat_coeff`
  uses G·Cg·E/(1−E) or G·Cg·E.
- `Physics.probe_K` default 0.04 s⁻¹ (was 0.1).
- `blocks.GAS_FLOW_RANGE = (0.09, 0.33)`, `blocks.BED_EFFICIENCY_RANGE = (0.72, 0.975)`.
- Bug fix in `relu.solve_charge_temp`: a probe roast that overheated before
  dry end counted as "dry end too late", sending the root-finder the wrong way.
  Overheating now counts as too early. New test.
- `validation/schwartzberg_fig2.py` (+ `.png`).

Fig. 2 check (inlet mapping, flat 455 °C inlet): with E = 0.72 at 0.1 and
a = 0, no gas flow fits (heat caps at ~3 W/(kg·K)). With E ≈ 0.72 at the
fitted flow, g = 0.289 kg/(kg·min), inside the published 0.09–0.33, fits the
first 180 s to 5.3 °C RMSE. Either U ∝ G, or (kept) the Fig. 2 drum has ~3×
the U·A per kg of Mahlman's: a per-roaster E_ref of 0.72–0.975. The full
720 s can't be fit with a flat inlet; the real gas flow and burner fall late.

Consequences found (not resolved):
- With the default outlet mapping, E_ref = 0.72 and a = 0, only g ≈ 0.09
  reaches dry end at 285 s with ET_0 ≤ 280 °C (ET_0 = 272 °C: first crack
  463 s, drop 668 s, X 0.028). g ≥ 0.15 is unreachable (ET_0 would need
  > 280 °C), and E_ref = 0.975 is unreachable at every flow (too hot or, with
  E near 1, exhaust ≈ bean temperature). Under this mapping, realistic
  small-drum roasts need u ≈ 6 W/(kg·K), which pins E·g/(1−E) rather than E
  and g separately.
- The fan therefore has a narrow, counter-intuitive effect in the default
  model (more gas → slower at fixed ET). That undermines fan as one of the
  three ML outputs unless the ET mapping or the reference changes.

## 2026-10-27: papers from the user sorted and read

Received four PDFs and two full journal-issue zips. Kept four papers in
`docs/papers/` (gitignored; text in `docs/papers/txt/`): Schwartzberg's
undated batch-roasting paper (the spec's "Sweet Maria's PDF"), Al-Shemmeri et
al. 2025, Hernández et al. 2007, Bottazzi et al. 2012. Discarded the other 59
articles in the zips. Details in SOURCES.md; consequences in ASSUMPTIONS.md
(H2, H3, H5, H6, R3, R4, P6). No code changed yet.

What they showed:
- Spec values checked against Schwartzberg: C_B, λ ≈ 2760, 480–720 s
  regular roasts, T_BF ≥ 190 °C, dry-matter loss table. Schwartzberg 2002's
  drying and reaction constants are confirmed via Hernández 2007.
- Gas flow: regular roasts use 0.9–3.3 kg gas per kg beans, so our 0.1
  kg/(kg·min) reference is the low end.
- Drums: gas-bean U barely depends on gas flow (our assumed U ∝ G^0.5 is for
  gas-driven beds). Combined with our "ET = outlet gas" mapping, the fan would
  barely change heating at a fixed ET. All published models drive heating with
  inlet gas temperature.
- Reaction heat: Schwartzberg calls it negligible; Al-Shemmeri sets it to zero
  before first crack. Our roasts stall without it, another sign our heat input
  is on the low side.
- Probe lag: fitted K = 0.021–0.063 s⁻¹ (Al-Shemmeri), not 0.01–1.
- New validation target: Schwartzberg Fig. 2, a full industrial roast with
  true and probe bean temperatures and L*/Agtron per roast degree.
- Check run: v0 loses half its moisture at 189–195 °C bean temperature;
  Schwartzberg says ≈ 160 °C for regular industrial roasts. Open.
- The Stefanucci patent is US 4,349,573 (the 2005 paper's 575 was a typo).
- Bottazzi's drum results are non-dimensional; no numbers to use.

Proposed next code changes (not made): flow exponent default 0 for drums;
per-roaster ET mapping (inlet or outlet); probe K default 0.04; gas-flow
range 0.09–0.33 kg/(kg·min); compare a simulated roast to Schwartzberg Fig. 2.

## 2026-10-27: local spec copy, Block 1 rewritten there

The web doc is not edited. `docs/spec/original/spec-rev73.md` freezes the spec
as it stood before implementation (rev 73, last edited 2026-10-26), with the
raw export and converter beside it. `docs/spec/spec.md` is the working copy;
`git diff --no-index docs/spec/original/spec-rev73.md docs/spec/spec.md`
shows every change.

Changed in the working copy:
- Block 1 rewritten around Schwartzberg's batch heat input; the single-bean h
  table kept as a validation mode.
- Model inputs table: fan is gas flow per kg green beans; the ET drop-rate
  bound applies only in single-bean mode.
- "Where the numbers come from": intro and table updated; no guesses remain
  in v0/v1, and the new assumptions are listed.

Still stale in the working copy (they assume the single-bean h or the
air-speed fan), not yet edited:
- Overview, "the one exception is labeled as a guess"
- Block 2 opening: Biot 0.48–0.82 as the reason v1 is needed (now ≈ 0.05)
- Block 2 "What changes between v0 and v1" table, h row
- Block 2 v1, Block 4 rough check (0.3 kW/kg to heat beans at 10 °C/min)
- Block 1 v2 subsection: its air balance uses n_b·A_b·h
- Ensemble step 1 ("nothing drawn from a guessed range except fan air
  speed") and step 4 ("members differ only through h, air speed ...")
- Limitations table, first row; open question on fan to air speed

## 2026-10-27: batch heat input replaces single-bean h

**Problem.** v0 with the spec's Block 1 (Bustos-Vanegas single-bean h,
60–103 W/(m²·K)) heats a bean with a time constant of about 30 s
(m·C_B / (h·A) ≈ 0.3 J/K ÷ 0.011 W/K). Dry end came at 41 s and drop at 111 s
for ET_0 = 240 °C, against the spec's 480–720 s roast. Every ReLU
charge-temperature solve was unreachable ("dry end before 285 s even at
ET_0 = 200 °C").

**Diagnosis.** The Bustos-Vanegas paper confirms each h was measured on a
single bean hung on a thermocouple in the drum. A bean inside a batch sits in a
pile that hot gas passes through and cools in, so per-bean heating is far
slower.

**Scan.** Scaling the single-bean h by c showed realistic roasts only for
c ≈ 0.08–0.10 (first crack ≈ 500 s, drop 680–840 s, final moisture ≈ 2%).
We did not adopt a tuned c; we looked for a published mechanism instead.

**Literature.** Schwartzberg 2005 (AIChE 600b) models batch heating as limited
by gas flow: heat = G·Cg·E·(T_gi − T_b), with E ≈ 0.72 in drums and
Cg ≈ 1.31 kJ/(kg·K). Written against ET as the gas leaving the pile, the
coefficient is G·Cg·E/(1−E). His Table 1 drum row (SGR ≈ 1 kg gas per kg beans
in 600 s), confirmed at its source (Mahlman et al. 1985, US 4,501,761: "about
1.0 kg air ... /1.0 kg roasting coffee beans"), gives G = 0.1 kg/(kg·min) and a
coefficient of 6.26 W per kg dry matter per K. The single-bean equivalent at
240 °C is about 67, a ratio of 0.093: inside the range the scan found
empirically. The second Table 1 drum row (Stefanucci) gives the same flow, but
its patent citation is wrong and could not be checked.

**Change.**
- `Settings.fan_speed` (m/s at the bean, the spec's one guess) became
  `Settings.gas_flow`, kg gas per kg green beans per minute.
- `blocks.batch_heat_coeff` and `blocks.bed_efficiency` implement the batch
  heat input. E varies with flow through E = 1 − exp(−NTU), NTU ∝ G^(a−1),
  a = 0.5 (assumption H5).
- `Physics.heat_model = "single_bean"` keeps the old table for the spec's
  single-bean validation check. In batch mode the 200–280 °C ET limit no longer
  applies.

**Result, no tuning** (Bean defaults, t_DE* = 285 s, gas_flow 0.1): solved
ET_0 = 277 °C; with r = 0–10 °C/min and T_drop 200–215 °C, turning point
36 s, first crack 473–524 s, drop 655–699 s, final moisture 0.030–0.035 kg/kg
(spec target ≈ 0.02). gas_flow 0.07 is unreachable (ET_0 would need > 280 °C);
gas_flow 0.14 solves at ET_0 = 269 °C.

**Findings to carry forward.**
- Reaction heat is now about a third of the bean's energy. s_r from 1 to 0.5
  moves drop from 676 s to 918 s; s_r = 0 stalls. The s_r range dominates the
  ensemble (ASSUMPTIONS R3).
- Biot falls to about 0.05, so the lumped v0 is defensible and the spec's main
  reason for v1's radial shells goes away (ASSUMPTIONS B4).
- The solved ET_0 sits near the top of the 200–280 °C search range at the
  reference flow; t_DE* = 285 s may be slow for this heat input, or real ET
  probes may read lower than our "gas leaving the pile" assumption (H2).

**Tests.** 41 pass, including the batch coefficient at the reference flow
(6.26), efficiency falling with flow, energy closure in both heat models, and a
reference batch roast meeting the spec's plausibility targets.

## 2026-10-27: v0 simulator

- `properties.py` (bean geometry, specific heat, air properties), `blocks.py`
  (Blocks 1, 3, 4, 5), `v0.py` (one-temperature bean and lagged probe),
  `simulate.py` (event-driven integrator shared by all versions), `logs.py`
  (rate of rise), `calibration.py` (k_ref so L* = 29.7 at first crack).
- The integrator stops at every event (turning point, dry end, first crack,
  profile triggers, fail-safes) and restarts, so profiles stay pure functions.
- Color is integrated as an Arrhenius clock; L* follows in closed form for any
  k_ref, so calibration is exact and roasts can be recolored.
- Checks that passed: drying-rate sanity point (≈1.4 × 10⁻³ s⁻¹), reaction-heat
  spec check (0.26 and 1.0 kW/kg), energy closure within 1%, turning point at
  the BT minimum, calibration to 29.7 ± 0.05.
- Bug found and fixed: an ET held exactly at 200 °C was flagged as leaving the
  h table because the fail-safe margin equalled the event-coincidence tolerance.

## 2026-10-27: I/O contract, profiles, ReLU solve

- `simulate(bean, settings, physics, method) -> RoastResult`, identical for
  v0/v1/v2. Per-shell arrays always (n_t, n_shells); v0 is n_shells = 1.
- ET setpoint is a `Profile` evaluated as `setpoint(t, bt, et, events)`;
  profiles declare their own triggers (ReLU: BT crosses 150 °C, BT reaches
  T_drop). `ReluProfile` and `PiecewiseProfile` (comparison set, or replaying a
  logged ET curve).
- `relu.solve_charge_temp` finds ET_0 with brentq so dry end hits t_DE*,
  cached per bean/physics/fan, unreachable cases kept as data, and every
  record reports the solve's simulator calls.
- Environment: Python 3.14 venv at `.venv` (numpy 2.5.4, scipy 1.18.1,
  matplotlib 3.11.2, pytest 9.1.1).
