# Assumptions and decisions

Every modeling choice that is not a plain published value: what we chose, the
evidence, where it lives in the code, and how sure we are. Sources are in
[SOURCES.md](SOURCES.md); the story of how each choice was reached is in
[LOG.md](LOG.md); a plain-language overview is in [GUIDE.md](GUIDE.md).

Confidence: **measured** (fitted to or checked against real roast data),
**published** (taken from a source we read), **assumed** (our choice, no
direct evidence), **open** (known problem, not fixed).

Last rewritten 2026-10-27.

## The roaster the defaults describe

The defaults describe one consistent machine: a **gas-heated shop drum
roaster** like the Genio 6 in Vosloo 2017: hot gas through the drum at
0.3–0.75 kg per kg beans per minute, with the logged ET reading the gas
entering the drum at 200–280 °C. Industrial drums (low gas flow, 450 °C+
inlet gas) and electric drums heated through the drum wall (Aillio Bullet) are
different roaster classes the current model does not cover by default.

## Heat into the beans (Block 1)

| # | Choice | Code | Evidence | Confidence |
|---|---|---|---|---|
| H1 | Beans heat only through the hot gas flowing through the drum: heat = G·Cg·E·(ET − T_bean) per kg, with E the share of the gas's excess heat the beans take (Schwartzberg's batch model). Replaces the spec's single-bean h, which heats a bean in ~1 minute | `blocks.batch_heat_coeff` | Every published batch model uses this form (Schwartzberg, Hernández, Al-Shemmeri, Bottazzi, Vosloo) | published |
| H2 | **ET is the gas entering the drum** (`et_location="inlet"`, default). Alternative: gas leaving the bean pile (`"outlet"`), heat = G·Cg·E/(1−E)·(ET − T) | `Physics.et_location` | Published models all drive with inlet gas; Vosloo's shop drum shows inlet gas at 197–222 °C, in the same range as typical logged ET. Depends on probe placement, so it is per roaster | measured (one roaster) |
| H3 | Fan = gas mass flow per kg green beans, 0.3–0.75 kg/(kg·min) for shop drums | `Settings.gas_flow`, `blocks.GAS_FLOW_RANGE` | Genio 6: 0.705 measured hot (Vosloo). Industrial drums 0.09–0.33 (Schwartzberg; Mahlman and Stefanucci patents ≈ 0.1) | measured |
| H4 | E = 0.72–0.975 at the 0.1 kg/(kg·min) reference flow, per roaster | `Physics.bed_efficiency`, `blocks.BED_EFFICIENCY_RANGE` | 0.72: Schwartzberg's drum estimate. Vosloo fit: E = 0.82 at 0.705; Schwartzberg Fig. 2 fit: E ≈ 0.72 at 0.37 | measured (two fits) |
| H5 | Heat transfer grows with gas flow, U ∝ G^0.7 (sample 0.4–1.0), so more fan means more heat with diminishing returns | `Physics.flow_exponent`, `blocks.FLOW_EXPONENT_RANGE` | Three drums keep E ≈ 0.72–0.82 over 7× flow (implies ≈ 1); Schwartzberg's E-vs-G slide implies 0.4–0.7; his text says drum U barely depends on flow (≈ 0). Conflicting, so sampled | assumed, bracketed |
| H6 | Gas heat capacity 1.31 kJ/(kg·K) | `blocks.GAS_CP` | Schwartzberg 2005 (his undated paper uses 1.12 for enthalpy balances) | published |
| H7 | Gas flow is constant through a roast | `Settings.gas_flow` | Schwartzberg: blower mass flow falls as the gas warms; not modeled | assumed |
| H8 | No heat from the drum wall by contact. All heat comes through the gas | — | Al-Shemmeri 2024: in the Bullet most beans sit against a 250–300 °C wall. Fits for gas drums (Vosloo fit is good); wrong for wall-heated drums | open for wall-heated drums |
| H9 | One representative bean; no bean-to-bean spread | `v0` | Spec | assumed |
| H10 | The spec's single-bean h table is kept only for the spec's single-bean validation check | `Physics.heat_model="single_bean"` | Bustos-Vanegas 2025 | published |
| H11 | Charge-temperature search 200–280 °C | `Method.charge_bounds` | Matches shop-drum inlet gas (Vosloo 197–222 °C). The spec's reason (single-bean table range) no longer applies | measured (one roaster) |

## Bean heating, drying and reaction heat (Blocks 2–4)

| # | Choice | Code | Evidence | Confidence |
|---|---|---|---|---|
| B1 | One temperature per bean (v0) is adequate | `v0` | With batch heating the Biot number is ≈ 0.04–0.11 across shop-drum settings, at or below the 0.1 lumped limit, so the spec's main argument for v1's radial shells is much weaker | assumed |
| B2 | Bean size fixed at green size (no swelling) | `properties.geometry` | Spec | assumed |
| D1 | **Drying constants refitted:** −dX/dt = 922 X²/d² exp(−2500/T). Schwartzberg's constants (4.32e9, 9889 K) dry almost nothing below 150 °C | `blocks.DRYING_A/B` | Fitted to Vosloo's measured moisture (error 0.14 wt%, was ~3 wt%). Independent check: half the water gone at 150 °C true bean temperature; Schwartzberg says ≈ 160 °C | measured (one roast); **checked across coffees, see D3** |
| D3 | **Same drying constants for every coffee, times a per-coffee factor `drying_scale` sampled over 0.75–1.33.** Starting moisture needs no factor: it enters through X | `Physics.drying_scale`, `blocks.DRYING_SCALE_RANGE` | Schenker 2000 (`validation/drying_multi_fit.py`): driven by measured core temperatures, the D1 constants predict a Costa Rica arabica at 5, 7.3, 11.1 and 14.4 % starting moisture to 0.2–0.3 g/100 g (about the figure-reading accuracy); a refit returns the same constants (A 920, B 2536 K, exponent 1.9). An arabica blend dries at 0.75–0.82× that rate (lab and 320 kg Probat). The range's high end mirrors the low end; no faster-drying coffee has been measured. Not covered: 3-minute fluid-bed roasts at 260 °C, which dry faster than a one-temperature model allows (bean surface far hotter than the core) | measured (3 coffees, 2 roasters); upper end assumed |
| D2 | Latent heat 2300–2760 kJ/kg | `Physics.latent_heat` | Fadai 2016; Schwartzberg (2760; Hernández quotes 2790) | published |
| R1 | **Reaction-heat constants refitted:** A = 5.7e12 kW/kg, H_a/R = 14,686 K, total 327 kJ/kg, no 150 °C switch. The published set released the heat at 150–160 °C | `blocks.REACTION_*` | Fitted to measured exotherms (Schwartzberg slides, slide 17), error 0.02 kW/kg. In a roast the heat now arrives after first crack (~5% of the energy), matching Al-Shemmeri, Schwartzberg and Vosloo | measured |
| R2 | Reaction scale s_r 0–1 scales only the heat, not reaction progress | `blocks.reaction_rate` | Sources still disagree on the amount (Schwartzberg: negligible; DSC: up to ~400 kJ/kg). Now moves the drop time by ~1 minute instead of dominating | assumed, bracketed |
| R3 | **Dry matter burned off follows a power law in an Arrhenius clock**, ORL = 0.0292 (I/100 s)^0.232, E_a 368 kJ/mol; roast loss combines it with drying | `blocks.organic_loss`, `blocks.roast_loss`, `Outcomes.roast_loss` | Schenker 2000 Figs. 9, 12 (`validation/roast_loss_fit.py`): ORL RMSE 0.52 %, roast loss (unfitted) 0.3–1.0 % at 220 °C. Absolute level may be 1–3 points low for drum roasts (temperature scale vs Schenker's core thermocouples unresolved; LOG) | measured (one coffee, lab) |

## Color and first crack (Block 5)

| # | Choice | Code | Evidence | Confidence |
|---|---|---|---|---|
| C1 | Color computed from an Arrhenius "clock", exact for any calibration | `blocks.lightness` | Math | checked |
| C2 | **Color calibrated to two milestones:** ground L* 29.74 at first crack (k_ref per ensemble member) and 19.96 at second crack (fixes the kinetics: 3rd order toward a floor of L* 15, E_a 158 kJ/mol). Second crack = first crack + 26 °C | `ColorModel`, `calibration.color_k_ref`, `blocks.SECOND_CRACK_*` | Anokye-Bempah 2025 (three origins, seven profiles: 29.74 ± 1.9, 19.96 ± 1, end of roast 17.19 ± 1.6); Vosloo 2017 Tables 5.2/5.7 (second crack 23–30 °C after first). `validation/color_two_point.py`: across roasts of different speeds the model's spread is ± 1.1 at first crack and ± 0.6 at second crack, inside the measured ±. Order 1 and 2 were tried: order 1 can't reach both milestones without darkening beans during drying | published (two points), form fitted |
| C3 | Ground color mixes shells in luminance | `blocks.ground_lightness` | Spec | assumed |
| C4 | **Coffees brown at different speeds: `color_scale` multiplies the calibrated rate, sampled over 0.59–1.91.** With crack by color (F2) it no longer moves crack color; it sets crack temperature (189 ± 5 °C) Green color (`Bean.initial_L`, 60–64) also varies | `Physics.color_scale`, `blocks.COLOR_SCALE_RANGE` | Anokye-Bempah 2025: three origins (Uganda, Indonesia, El Salvador), several profiles, all near L* 29.7 ± 1.9 at first crack; the range moves L* at first crack by ±2 sd with the two-point color model (it was 0.78–1.28 with the old one) (`validation/color_scale_range.py`). The paper (read 2026-10-27): 39 roasts in a 5 kg Probat, 7 profiles on the Ugandan coffee and 3 on all three origins; the ± is the SD over all of them. Origins differed significantly in L* for only one of the three shared profiles (p < 0.05; none for the fast-start profile), so the per-origin spread is smaller than ±1.9 and the range is an upper bound. Per-origin values are only in its Supplementary Table S1 (not on hand). Not modeled: Schenker's observation that roast loss vs color varies widely between origins | published (3 origins); range derived |
| C5 | **Training target `roast_degree`:** ground L* after the drop scaled to 0–1, 0 at L* 35 (slightly underdeveloped, lighter than first crack's 29.7) and 1 at L* 17 (measured end-of-roast color of very dark roasts). Dataset roasts outside it are redrawn | `roastsim/target.py`, `Outcomes.roast_degree`, `roastsim/dataset.py` | Anokye-Bempah 2025 (17.19 ± 1.6 at end of roast); range a choice for the group. Replaces the City/Full City string labels of earlier the same day | **method choice for the group** |
| F1 | First crack at true bean temperature 190 °C (sample 175–200) | `Physics.first_crack_temp` | Vosloo heard first crack at probe 175–183 °C (true temperature a few degrees higher with probe lag), so 190 may be high for shop drums | open |
| F2 | **First crack by color in datasets:** crack fires when ground L* reaches a per-coffee value ~ N(29.7, 1.0), clipped to ±2.5; crack temperature follows from browning speed. F1 stays the default for `Physics()` and validation | `Physics.first_crack_L`, `dataset.CRACK_L_SD` | Anokye-Bempah 2025: 29.74 ± 1.9 at first crack across three origins and seven profiles; that sd also holds the roaster's judgment of when crack started and instrument error, so half is given to the coffee (assumed). With `COLOR_SCALE_RANGE` this gives true crack temperatures 189 ± 5 °C (LOG 2026-10-28); Mutovkina 2023 DSC: crack-range heat events peak at 207–219 °C across six origins (spread 12 °C, uncalibrated) | assumed |
| F3 | **First crack absorbs heat:** a sink of `crack_heat` kJ per kg dry matter, spread over the batch as beans crack (per-bean crack color ~ N(onset − 1.645·3, 3) L*, so 5 % cracked at the audible onset and 5–95 % in ~1.6 min); a property of the coffee, drawn with it: N(12.5, 6.25) kJ/kg clipped to 0–25, the same for every coffee type (uniform 0–25 with `--coffee independent`) | `Physics.crack_heat`, `blocks.crack_rate`, `blocks.CRACK_HEAT_RANGE`, `CRACK_SPREAD_L` | Al-Shemmeri 2024 (endotherm at crack, ~10–30 kJ/kg from model residuals, spouted bed) vs Kelly & Scott 2014 (~5 % load change for 15–20 s, fluid bed): the size is uncertain by ~10×, so it is sampled. Spread from Wilson 2014 (~2 min chorus). Mechanism unknown (Fadai 2017); not steam or CO2 per Al-Shemmeri citing Geiger 2004. Exotherm unchanged (R-entries) | assumed, range from two sources |
| K1 | **Coffees are drawn from nine origin/process archetypes** (uniform), each a Gaussian over moisture, ln volume, density, green L*, ln drying speed, ln browning speed and crack color, clipped to physical bounds; `--coffee independent` keeps v0's uniform draws | `roastsim/coffees.py`, `dataset.sample_coffee_physics` | User's design. Archetype means from trade tables and a few studies (sources in the module docstring); rough by intent | assumed |
| K2 | **Archetype means:** volume from screen size, V = 143.6 (screen/16)³ mm³; intrinsic density from bulk density, 1279 × ρ_b / 710; elevation acts only through density; naturals brown ×1.15 (more reducing sugars, Knopp 2006), robusta ×0.65 (about half the sucrose; roaster guides put its crack ~6 °C hotter), decaf ×1.35 and dries ×1.15 (faster roast, higher water activity, ZHAW via Roast Magazine), green L* 55 for decaf, 60–61 for wet-hulled, naturals and robusta | `coffees.ARCHETYPES` | Screen and density tables are trade sources; the ×factors are judgment calls on documented directions, not measured rates | assumed |
| K3 | **Spread within an archetype:** moisture sd 0.6 %, screen sd 0.6 (ln-volume 0.11), bulk density sd 15 g/L, green L* sd 1.2, ln drying 0.12, ln browning 0.223 (±25 %, widened from 0.15 on 2026-10-28; Anokye-Bempah's crack-color spread implies ±34 % across origins and profiles), crack color 1.0, crack heat 6.25 kJ/kg around 12.5 for every type; moisture–density correlation 0.5, all others 0 | `coffees.WITHIN_SD`, `WITHIN_CORR` | Mutovkina 2023 Fig. 2: moisture and density rise together across six origins; the within-type value and the sds are assumed | assumed |
| P1 | **Units of one roaster model differ slightly in their BT probe:** fixed offset ~ N(0, 1.5 °C) clipped ±3 °C; lag K = 0.02 /s × exp(N(0, 0.1)) clipped 0.016–0.025 /s. Applied to everything the roaster sees (logged BT, dry end, BT triggers, drop); the beans are unchanged | `Physics.probe_offset`, `Physics.probe_K`, `dataset.PROBE_OFFSET_SD`, `PROBE_K_LOG_SD` | Type K thermocouple class 2 tolerance ±2.5 °C at 200 °C (IEC 60584-1); lag from insertion depth and bean contact (Vosloo's drum fitted 0.016 /s; Al-Shemmeri 2024 Table 3.13: thermocouple size moves readings by up to 7 °C, i.e. different models, not units). User: simulate physical units of one model, not different machines | assumed |
| P2 | **Two ET probes, logged only.** ET1 = commanded inlet gas through a first-order probe (τ 10 s × exp(N(0, 0.1)), 8–12.5 s) plus a unit offset (as P1). ET2 = exhaust: a mix of gas that passed through the beans, T_go = T_b + (1 − E)(T_gi − T_b), with share w ~ U(0.25, 0.55) per unit (probe placement), and gas that bypassed them at the inlet temperature, through a lag standing for drum, air and probe (τ 30 s × exp(N(0, 0.2)), 20–45 s) plus its own offset; starts at the preheated inlet. Profile triggers act on the commanded ET | `Physics.et_probe_K`, `et_probe_offset`, `et2_K`, `et2_offset`, `blocks.exit_gas_temp`, `blocks.first_order_lag`, `dataset.ET1_TAU`, `ET2_TAU` | T_go from Schwartzberg 2005's bed balance. User: log both and choose later. w is a rough calibration: with w = 1 ET2 dipped a median 121 °C; with w 0.25–0.55 it dips 26–79 °C (median 49), minimum at a median 80 s, against ~40 °C measured at an industrial drum's outlet (Bottazzi 2012 Fig. 8e, read as kelvin), 30–60 °C quoted for Probat UG-15 / Giesen W6A (unsourced blog), and 25–50 °C on the Genio 6's inlet air (Vosloo 2017 App. G). ET2 ends a median 38 °C above BT at the drop; Bottazzi's outlet ends about at BT. The Kaleido's in-drum ET is held by its heater PID and is a different design | assumed; ET2 dip roughly calibrated |

## Probe and method (Block 6, Events)

| # | Choice | Code | Evidence | Confidence |
|---|---|---|---|---|
| P1 | Probe lag K = 0.02 s⁻¹ (sample 0.01–0.065) | `Physics.probe_K` | Vosloo shop-drum probe fitted 0.016; Al-Shemmeri thin thermocouples 0.021–0.063; probe size shifts the turning point by 15 s and end reading by up to 7 °C | measured |
| P2 | Probe starts at the charge ET unless told otherwise | `Method.probe_start_temp` | Spec; Vosloo's probe started 50 °C below inlet gas, so the option exists | assumed |
| P3 | Dry-end target 360 s (was 285) | `Method.dry_end_target` | With measured drying and probe lag a shop drum reaches probe 150 °C later (Vosloo ≈ 395 s); 360 s is mid-way in the feasible window. A method choice for the group | assumed |
| P4 | Rate of rise: backward difference over 30 s | `logs.rate_of_rise` | Match whatever we apply to real logs | assumed |
| P5 | A roast that drops before first crack is valid, development time NaN | `simulate._finish` | — | open |

## Validation runs

| Script | Result |
|---|---|
| `validation/vosloo_genio6.py`: measured 4 kg shop-drum roast, measured inlet gas and gas flow | Probe within 3.2 °C, moisture within 0.15 wt% (fitting E, K and the two drying constants) |
| `validation/schwartzberg_fig2.py`: industrial roast, 455 °C inlet | First 180 s within 2.5 °C at 0.37 kg/(kg·min); the full 720 s needs the falling gas flow the paper doesn't give |
| `validation/exotherm_fit.py`: measured exotherms at 1 K/min | Within 0.02 kW/kg; peak 207 °C |
