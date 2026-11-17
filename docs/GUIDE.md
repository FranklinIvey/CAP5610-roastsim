# How the roast simulator works (plain-language guide)

This is the readable overview: what the simulator does, the decisions behind
it, what changed from the group's spec and why, and what is still uncertain.
Details live in [ASSUMPTIONS.md](ASSUMPTIONS.md) (every choice, with
evidence), [LOG.md](LOG.md) (what was done, in order) and
[SOURCES.md](SOURCES.md) (papers). Last updated 2026-10-27.

## What it does

You give it a bean (moisture, size), a roaster, and roast settings. It
simulates one roast second by second and returns what a roaster would see in
Artisan (the bean probe "BT", the environment temperature "ET", rate of rise),
the milestones (turning point, dry end, first crack, drop) and the result
(ground color, development time, final moisture). The ML model will learn from
thousands of these, then be scored by the simulator.

The roast is the spec's **ReLU profile**: ET held flat, then lowered in a
straight line after dry end. The ML model picks three numbers: the **fan**,
the **ramp rate** after dry end, and the **drop temperature**. The starting ET
is solved automatically so dry end lands at a fixed time.

## The physics in one paragraph each

**Heating.** Hot gas blows through the drum and gives up part of its heat to
the beans. How much depends on how much gas flows (the fan) and how good the
drum is at passing heat to the beans (a per-roaster "efficiency"). The ET
probe is taken to read the gas going in.

**The bean.** Treated as one temperature per bean. Heat in raises its
temperature; water evaporating takes heat away; roasting reactions add a
little heat late in the roast.

**Drying.** Water leaves steadily from the start of the roast, faster as the
bean gets hotter and the wetter it still is. The same equation works for
different coffees and starting moistures; coffees differ by a "drying speed"
factor (a blend measured at about 0.8× a Costa Rica coffee), which the
simulator varies between roasts so the classifier sees that spread.

**Reaction heat.** Browning reactions release heat, mostly after first crack.

**Color.** Each bean darkens faster the hotter it is, quickly at first and then
more and more slowly as it approaches a darkest possible color (L* 15). It is
calibrated to two published milestones: L* 29.7 at first crack and 20 at second
crack, which a 2025 study found to hold for very different roast styles and
three origins. Coffees brown at slightly different speeds, so the simulator
varies browning speed between roasts (a factor of about 0.6 to 1.9, which moves
first-crack color by ±3.8 L*, twice the measured spread).

**First crack is set by color (datasets, from 2026-10-28).** The same 2025 study
found coffees reach about the same color at first crack (L* 29.7) whatever the
origin or profile. So in generated datasets a coffee cracks when its ground color
reaches its own crack color (29.7, varying ±1 L* between coffees), not at a fixed
190 °C. The crack temperature then follows from the coffee: a fast-browning coffee
cracks sooner and cooler, a slow one later and hotter (about 189 ± 5 °C across
coffees). Before this, crack was only a marker that the physics ignored; now when
it happens tells you something about how the coffee browns. The plain `Physics()`
default still cracks at 190 °C, so the validation scripts are unchanged.

**First crack absorbs heat (datasets, from 2026-10-28).** One study (Al-Shemmeri
2024) found that a model without crack physics runs 5–18 °C too hot within two
minutes after crack, and concluded the crack itself absorbs heat before the
browning reactions start giving heat off. Another (Kelly & Scott 2014) saw only
a small, brief effect. We don't know which is right for a drum, so each generated
roast draws the crack's heat between none and the larger estimate (0–25 kJ per kg).
Beans don't all crack at once: across a batch cracking lasts about two minutes,
so the heat is taken over that time. In the curve it shows as the rate of rise
sagging for a minute or two after first crack, a little like a roaster's "crash".

**The probe.** A real probe lags the beans, so it reads too hot at charge
(it was sitting in the hot drum), dips to the "turning point", then reads a
little below the beans for the rest of the roast.

## What changed from the spec, and why

The spec is frozen in `docs/spec/original/`; our working copy is
`docs/spec/spec.md`. Each change was forced by a test against data:

| Spec said | Problem found | Now | Evidence |
|---|---|---|---|
| Heat transfer measured on a single bean (Bustos-Vanegas) | A single bean in hot air roasts in about 1 minute; every simulated roast was impossible to slow down | Gas-flow-limited heating of the whole batch (Schwartzberg) | Four batch models; fits a real 4 kg roast to 3 °C |
| Fan = air speed at the beans, a guess | No source; not measurable | Fan = kg of gas per kg of beans per minute | Measured on real roasters (Genio 6, Aillio Bullet, industrial patents) |
| ET range 200–280 °C because of the heat-transfer table | Table no longer used | Same range, now justified by measured shop-drum inlet gas | Vosloo: 197–222 °C |
| Drying equation (Schwartzberg) | Almost no drying below 150 °C; a real roast dries steadily from the start | Same equation, refitted constants | Real roast moisture matched to 0.14 wt% |
| Reaction heat (Schwartzberg constants), on at 150 °C | Released at 150–160 °C; measured peaks are at 200–207 °C, and it dominated every result | Same equation, refitted constants | Measured heat-release curves matched |
| Probe lag 0.01–1 per second | That was a fitting bound, not a finding | 0.01–0.065, default 0.02 | Fitted values in two studies |
| Dry-end target 240–330 s | With realistic drying and probe lag, unreachable for most settings | 360 s default (still the group's choice) | Real shop roast: ≈ 395 s |

## Decisions made, in plain words

1. **The default roaster is a gas-heated shop drum** (like a Genio 6),
   because that is the machine we have complete measured data for. Industrial
   roasters and wall-heated drums (Aillio Bullet) behave differently and are
   not covered by default.
2. **ET means the gas going into the drum.** This is where heat input is
   measured in every published model, and it matches the temperatures a shop
   drum shows. It is a per-roaster setting, because real probes sit in
   different places.
3. **More fan means more heating, with diminishing returns.** The evidence
   on *how much* conflicts, so the simulator samples a range of roasters
   rather than picking one answer.
4. **Calibrate against measurements, never by eye.** Every fitted number has a
   script in `validation/` that reproduces it from the data.
5. **Uncertain quantities become ranges to sample**, so conclusions are only
   trusted if they hold across the range (the spec's "ensemble").

## Making a dataset

`python -m roastsim.dataset --n N --out runs/NAME [--balance]` simulates N roasts.

**What each roast draws.** A random coffee (see "Coffee types" below: moisture,
bean size and density, green color, drying and browning speed, crack color and
the heat its beans absorb at crack) and a random shop-drum roaster
(heat-transfer efficiency, fan). Then a heat profile from eight shapes: three
straight-line ones (flat then falling, a rise to a peak then falling, two
declines) and five curved ones modelled on the deliberately different roast
styles of a 2025 study and on roasters' practice: "fast start" (heat decaying),
"slow start" (heat building), a "crash" (a big heat cut near first crack), a
"flick" (heat added back late) and "baked" (a mid-roast slump). Three more
give the variety of real logged curves: a true "slow start" (heat climbing all
roast, so BT rises almost in a straight line), a "stall" (heat cut deeply, then
restored, so BT plateaus and picks up again), and a random smooth curve through
4–8 random points. See `docs/profile_families.png` and `docs/profile_variety.png`.
The bean probe starts each roast at the preheated drum's temperature
(170–220 °C), as real logs do. `docs/path_variety.png` shows how differently
the generated roasts reach the same end: the same final color by roasts of 8 to
15 minutes, or the same roast time with BT 60 °C apart halfway through. No profile jumps or changes faster than 20 °C/min,
and ET stays within 185–290 °C. The drop temperature (what the probe
shows) is drawn between 165 and 235 °C, favouring lower drops (log-uniform in the
distance above 155 °C). Color levels off at high drop temperatures, so drawing
drops evenly over-represents dark roasts; this draw gives a nearly even spread of
color (each tenth within 1.4× of the others). `--balance` gives an exact one.

**What it records as targets.** Three numbers per roast: `roast_degree` (how
dark, from color), `roast_loss` (how much weight the beans lost: water plus
dry matter burned off, fitted to a 2000 ETH thesis) and `development_time`
(seconds from first crack to the drop; 0 if dropped before first crack).
Roast loss is not just color in disguise: at the same color it varies by 3–4
points, mostly with the green coffee's moisture and how hot the roast ran.
Its absolute level may run a point or two low; real roast weights can check it.

**Machines (from 2026-10-28).** Each roast also gets its own physical unit of
the same roaster model. Units differ slightly in their bean probe: a fixed
reading error of about ±1.5 °C (never more than 3 °C, within a standard
thermocouple's tolerance) and a probe response up to about 25 % faster or
slower. The roaster drops by what the probe shows, so on a unit that reads
2 °C high the beans come out 2 °C cooler. This is different from `--noise`,
which adds random jitter to every logged second.

**Two ET probes (from 2026-10-28).** The dataset logs two environment
temperatures. ET1 is the hot gas going into the drum, read by a fast probe with
its own small error: it barely notices the beans. ET2 is the gas after it has
passed over the beans, like an exhaust probe: at charge the cold beans pull it
down sharply, then it climbs with them through the roast. Neither feeds back into
the physics; use either or both. ET2 mixes gas that passed over the beans with gas
that bypassed them, sized so its dip is a rough 30–60 °C as reported for real drums
(`docs/et_probes.png`). `docs/example_roast.png` shows one complete data point.

**Coffee types (default, from 2026-10-28).** Each roast first picks one of nine
coffee types, based on real origins, processes and elevations, then draws a
coffee around that type's typical values (a Gaussian: lots of the same type
differ a little, and wetter lots tend to be denser). `--coffee independent`
instead draws every value on its own, as v0 did. The types:

| Type | Elevation (m) | What sets it apart in the model |
|---|---|---|
| Ethiopia washed | 1800–2200 | smallest beans, densest |
| Ethiopia natural | 1800–2200 | as above, browns a little faster (more sugar), browner green |
| Kenya AA | 1600–1900 | largest beans, dense |
| Colombia washed | 1400–1900 | typical washed arabica, slightly wetter |
| Central America SHB | 1200–1700 | typical washed arabica |
| Brazil natural | 800–1200 | low-grown, least dense arabica, browns a little faster |
| Sumatra wet-hulled | 1100–1500 | wettest (12–13 %), low density, darker green |
| Robusta | 300–900 | browns slower (about half the sugar), so cracks ~4 °C hotter |
| Decaf (Swiss Water) | 1400–1900 | browns and dries faster, denser, much darker green |

Higher elevation enters through density. The numbers are rough estimates from
trade tables and a few studies (details and sources in `roastsim/coffees.py` and
ASSUMPTIONS K1–K3), meant to be vaguely representative, not to describe any lot.
Each roast records its type in `coffee`, so results can be broken down by type.

Figures (`python tools/plot_new_features.py`): `docs/crack_heat.png` (what the
crack's heat does to the curve), `docs/coffee_types.png` (each type's values,
crack temperature and dry end on one profile), `docs/machine_units.png` (units
of one roaster model), `docs/green_color.png` (green color barely matters).

**What is kept.** Only roasts that drop within 7–16 minutes and end up with a
ground color between L* 35 and 17. Each draw costs one simulation; it takes
about 3 draws per kept roast.

**The target** is `roast_degree`: the ground color after the drop, scaled so
0 is L* 35 (a little lighter than first crack: slightly underdeveloped) and 1
is L* 17 (the measured color of very dark roasts). `--balance` makes the
dataset exactly even across the range (equal numbers in each tenth), at about
twice the generation time.

Speed on 16 cores: 4,000 roasts in about 100 s, or 200 s with `--balance`
(100,000 balanced ≈ 80 min). Roast times 7–16 min.

How realistic: BT curves and timings come from physics checked against real
shop-drum roasts; color is checked at two published points (first and second
crack). It is a shop-drum simulator, not yet the Kaleido. ET here is the
commanded inlet-gas temperature, so it lacks the dip at charge a logged ET
probe shows; use BT for training.

**About real labels.** The roaster whose 12 logs we have names his roasts
(City, Full City, ...) by weight loss, not by color or by how far past first
crack he went, so his names can't be compared directly with `roast_degree`.

## Drying across coffees (checked 2026-10-27)

Measured data from a 2000 ETH thesis (Schenker), where thermocouples were
pushed into single beans, let us test drying on its own, without the heating
model. The drying equation we fitted earlier to one Brazilian coffee predicted
a Costa Rica coffee at four very different starting moistures (5 to 14 %)
about as well as the figures can be read. Refitting from scratch gave the same
numbers. A commercial blend dried about 20 % slower, in both a lab roaster and
a 320 kg factory drum: that is the "drying speed" factor. Only one very fast
lab process (3-minute roasts) didn't fit; drum roasts are much slower.

## How confident to be

**Solid:** the overall roast shape, timing of dry end and first crack, final
moisture, turning point. These match a real measured roast and a published
industrial one.

**Reasonable but thin:** the real roast we fit is a single roaster
(eyeball-read from a thesis figure). Gas flow and efficiency vary between
machines; the fitted values are a sample of one or two.

**Known gaps:**
- First crack may be set a few degrees too hot for shop drums.
- Gas flow is held constant; in real roasters it drops as the gas heats up.
- Heat through the drum wall is ignored (matters for electric drums).
- Color has only one calibration point; no measured color curve from a full
  roast yet.
- The starting (green) color is forgotten by first crack in the color model, so
  decaf's darker green does not carry into its roasted color, though decaf
  makers say it does (`docs/green_color.png`).

## How to check any claim

```bash
.venv/bin/pytest                               # 44 tests
.venv/bin/python validation/vosloo_genio6.py    # real shop-drum roast fit (+ plot)
.venv/bin/python validation/exotherm_fit.py     # reaction-heat refit
.venv/bin/python validation/schwartzberg_fig2.py
git diff --no-index docs/spec/original/spec-rev73.md docs/spec/spec.md   # spec changes
```

## The target: home electric drums (Kaleido M2)

**What the project is now.** After meeting the professor, the group will
classify roast level (City, Full City, ...) from a bean-temperature curve. The
simulator's job is to produce many realistic, labelled curves, so it should
behave like a real machine. The target is the Kaleido M2.

**Why the Kaleido needs more than the shop-drum model.** The M2 heats the
beans partly by radiation from its infrared heating tube and by contact with the
drum, not only through the air. So the drum-air temperature (ET) can't be
treated as the heat source; it's a result, like BT. Modelling that drum-wall
path is future work; the simulator doesn't include it yet.

## What would help most next

Artisan logs from a **gas** drum roaster with: batch weight, where the ET and
BT probes sit, the fan setting, and ideally a measured color and weight loss.
Several batch sizes on one machine would test the per-kg scaling directly.
