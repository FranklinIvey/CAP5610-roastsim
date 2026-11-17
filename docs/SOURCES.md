# Sources

What each source supplies to the simulator, whether we have read it ourselves,
and what we still need. "Via spec" means the value came from the group's
physics spec ("Roast Simulator — Physics Model Spec"; frozen copy in
`docs/spec/original/spec-rev73.md`) and has not yet been re-checked against
the original paper.

PDFs we hold are in `docs/papers/` (gitignored), with text extracts in
`docs/papers/txt/`. See "Papers on hand" at the end.

## Used in the simulator before the batch-heating update (2026-10-27)

| Source | What it supplies (code location) | Checked by us? |
|---|---|---|
| Bustos-Vanegas, J. D. et al. (2025). Modeling and simulation of coffee bean heating during roasting: effect of heat generation. *Frontiers in Food Science and Technology* 5. [doi:10.3389/frfst.2025.1603783](https://www.frontiersin.org/journals/food-science-and-technology/articles/10.3389/frfst.2025.1603783/full) | Single-bean h table 200–280 °C (`blocks.H_TABLE_*`); 0.02 m/s baseline air speed (`blocks.BASELINE_AIR_SPEED`); bean volume 143.6 mm³ and area 163 mm² (`properties`); reaction switch-on at 150 °C; Schwartzberg's drying and reaction equations as they implement them | Yes, partly (2026-10-27): confirmed **single bean** on a thermocouple in a 45 rpm gas drum, 10 min runs, the h table, V and A, Biot 0.48–0.82. Equations not rendered in the text we could read. |
| Schwartzberg, H. G. (undated). *Batch coffee roasting; roasting energy use; reducing that use.* Sweet Maria's library. | Specific heat C_B = 1.099 + 0.0070 T + 5.0 X (`properties.specific_heat`); λ upper bound 2760 kJ/kg; drop range 190–236 °C; roast time 480–720 s; dry-matter loss table; first-crack anchors | **Yes (2026-10-27).** C_B (dry matter 1.099 + 0.007 T, moisture 5.0 X), λ ≈ 2760 kJ/kg (1.2 × water), 480–720 s "regular" roasts (up to 900–1200 s), T_BF < 190 °C inadequate, P−S = 0.022 / 0.068 / 0.160 at T_BF 214 / 236 / 255 °C (very light / medium / very dark) all confirmed. 236 °C is a *true* bean temperature for a medium roast, while the spec uses it as a *probe* reading. See "Findings" below. |
| Schwartzberg, H. G. (2002). Modelling bean heating during batch roasting of coffee beans. Ch. 52 in *Engineering and Food for the 21st Century*, CRC Press, pp. 871–890 | Drying rate −dX/dt = 4.32e9 X²/d_p² exp(−9889/(T+273.2)) (`blocks.drying_rate`); reaction heat Q_r, A = 116,200 kW/kg, H_a/R = 5500 K, H_et = 232 kJ/kg (`blocks.reaction_rate`) | Not read, but every constant is confirmed second-hand by Hernández et al. 2007, which quotes them from Schwartzberg 2002 (also C_B(1+X) = 1.099 + 0.0070 T + 5.0 X, and λ = 2790 kJ/kg). |
| Fadai, N. et al. (2016). A heat and mass transfer study of coffee bean roasting. *Int. J. Heat Mass Transfer* 104 | λ lower bound 2300 kJ/kg; conductivity 0.08 W/(m·K); drying-front expectation | Via spec |
| Fabbri, A. et al. (2011). Numerical modeling of heat and mass transfer during coffee roasting process. *J. Food Eng.* 105 | Conductivity 0.11 W/(m·K) (`Physics.conductivity`); 0.02 m/s air speed | Via spec |
| Al-Shemmeri, M. et al. (2025). Batch-scale simulation of heat and mass transfer of coffee roasting in spouted bed roasters. *Beverages* 11(6), 162 | Probe lag form dT_BT/dt = K(T_s − T_BT), K 0.01–1 s⁻¹ (`v0.rhs`); lumped-gradient correction η_A (`blocks.lumped_h`) | **Yes (2026-10-27).** 0.01–1 s⁻¹ is only their *fitting bound*; fitted K were **0.021–0.063 s⁻¹** (Tables 4–5). Roaster: spouted bed (FreshRoast), 200–500 g, 0.0141–0.031 kg/s air, inlet 220–280 °C. Model is Schwartzberg's batch balance with inlet air as the driver; η_A 0.25–0.90 fitted; exothermic heat assumed zero before first crack. |
| Al-Shemmeri, M. et al. (2023). Coffee bean particle motion in a rotating drum measured using PEPT. *Food Research International* 163 | Green density 1279 kg/m³ (`Bean.density`) | Via spec |
| Azeredo, A. M. C. (2011). *Coffee roasting: color and aroma-active sulfur compounds.* PhD diss., Univ. of Florida | Color kinetics order n = 2, E_a = 145.9 kJ/mol; n = 1 gives 128.7 (`ColorModel`) | Via spec |
| Wang, X., Lim, L.-T. (2014). A kinetics and modeling study of coffee roasting under isothermal conditions. *Food Bioprocess Technol.* 7 | Two-stage color E_a 59.7 / 170.2 kJ/mol (`ColorModel.switch_L`) | Via spec |
| Anokye-Bempah, L. et al. (2025). A universal color curve for roasted arabica coffee. *Scientific Reports* 15, 24192 | Ground L* = 29.7 ± 1.9 at first crack (`blocks.FIRST_CRACK_L`, calibration target); a*, b* from L* (`blocks.color_ab`); green L* 60–64 | Via spec |
| Faella, P., Zuliani, C. (2022). *Sustainable solar roasting of coffee beans.* MSc executive summary, Politecnico di Milano | Final moisture ≈ 2% plausibility target; first-crack anchor 180–190 °C | Via spec. A copy sits in the session scratchpad, not read closely. |
| Guatemala Morales, G. M. et al. (CIATEJ); North-West University thesis | First-crack temperature range 175–200 °C (`Physics.first_crack_temp` default 190) | Via spec |
| Ranz–Marshall correlation; Sutherland's law | Fan correction to convective h, air conductivity and viscosity (`blocks.convective_h`, `properties`) | Standard textbook relations |

## Used for the batch-heating update (2026-10-27)

| Source | What it supplies | Checked by us? |
|---|---|---|
| Schwartzberg, H. G. (2005). Evolution of coffee roasting. AIChE Annual Meeting, paper 600b. [PDF](https://skoge.folk.ntnu.no/prost/proceedings/aiche-2005/topical/pdffiles/T9/papers/600b.pdf) | Batch bean balance (his Eq. 4): heat to beans = G·Cg·E·(T_gi − T_b); efficiency E = (T_gi − T_go)/(T_gi − T_b) ≈ 1 − exp(−UA/(G·Cg)) (Eq. 3); **E ≈ 0.72 for rotary drums**, 0.61 spouted beds; Cg ≈ 1.31 kJ/(kg·K) in drums; "U increases less rapidly than G"; Table 1 SGR (kg gas per kg beans per roast) ≈ 1 over 600 s for a batch rotary drum; drum roasts 10–15 min, faster with smaller loads; probe reads 10–20 °C below true bean temperature at the end of a roast | Yes, read in full |
| Mahlman, J. P., Schecter, S. M., Scher, L. (1985). Controlled coffee roasting. US Patent 4,501,761. [Google Patents](https://patents.google.com/patent/US4501761A/en) | Primary source for the Table 1 drum row: "the air to bean ratio is about 1.0 kg air (roasting atmosphere)/1.0 kg roasting coffee beans" for a conventional commercial roaster, 10 min slow roast, inlet 370–560 °C. Gives 0.1 kg gas/(kg beans·min) (`blocks.REFERENCE_GAS_FLOW`) | Yes |
| Stefanucci, A., Protomastro, M. G. (1982). Low density coffee process | Second Table 1 drum row (SGR ≈ 0.7 over 420 s; same flow per minute) | **Yes (2026-10-27)**, `docs/papers/stefanucci-1982_US4349573.pdf` (Schwartzberg 2005's "4,349,575" was a typo). Table I, standard roast in a Thermalo drum: 1200 lb (544 kg) batches, flame time 10–12 min, cycle 15.5–17.5 min, combustion air 480 CFM + recirculating air 3650–3850 CFM, modulation temperatures 700–1040 °F, end bean temperatures 409–432 °F. Fast roast: 1000 lb, 5–7.5 min flame, 550–600 + 4500–4700 CFM, 1200 °F. If the CFM are at gas temperature (~465 °C, ρ ≈ 0.48 kg/m³; the patent does not say), the standard roast is ≈ 0.1 kg gas/(kg beans·min), matching Mahlman. If they are standard CFM, ≈ 0.26. |
| Schwartzberg, H. (undated, c. 2008). *Batch coffee roasting; roasting energy use; reducing that use.* (the "Sweet Maria's PDF"; `docs/papers/schwartzberg_batch-roasting-energy-use.pdf`) | Same batch balance as 2005 (his Eq. 2) plus: bypass fraction f_C and a back-mixed form of E (Eqs. 3–4); **G/R for regular roasts 0.9–3.3 kg gas per kg beans** over the roast (high-speed > 10); **in drums U "is not greatly affected" by gas flow**; roast-time estimate t_R ≈ 0.51 R_D/(E G′) [ln((T_GI−T_BO)/(T_GI−T_BF)) + 1250 X_0/(T_GI−160)] (Eq. 5); T_GI 235–535 °C typical; reaction heat "appears negligibly small"; half the moisture gone at T_B ≈ 160 °C in regular industrial roasts; blower mass flow falls as T_GO rises; Fig. 2: a regular industrial roast (T_GI = 455 °C), true and probe T_B over 720 s, with L*, Agtron and roast loss for nine roast degrees | Yes, read in full |
| Hernández, J. A., Heyd, B., Irles, C., Valdovinos, B., Trystram, G. (2007). Analysis of the heat and mass transfer during coffee batch roasting. *J. Food Eng.* 78, 1141–1148 (`docs/papers/hernandez-2007_jfe-78.pdf`) | Confirms Schwartzberg 2002 constants (above). Roaster is a 25 g hot-air roaster at 4 m/s, 190–300 °C air, not a drum; effective α = h_e/(1 + 0.3 Bi); model fits below 250 °C with no adjusted parameters | Yes, read the model and setup |
| Bottazzi, D., Milani, M., Montorsi, L., Farina, S. (2012). A numerical approach for the analysis of the coffee roasting process. *J. Food Eng.* 112, 243–252 (`docs/papers/bottazzi-2012_jfe-112.pdf`) | Whole-roaster model (burner, recirculation, drum walls, case) driven by drum-inlet air temperature; bean-air Nusselt from Feng & Michaelides; validated on a 100 g lab roaster (Schenker 2000 data) and an industrial drum shown only in non-dimensional form. **No usable batch-scale numbers**; a template for v2 | Yes, skimmed |
| Schwartzberg, H. *Roasting chemistry and profile roasting* (slide deck, undated; `docs/papers/schwartzberg_roasting-chemistry-slides.pdf`) | Slide 17: **measured exotherm rates** dQ_R/dt vs T at 1 K/min (Raemy; Raemy & Lambelet; Eggers & v. Blittersdorff with evaporation not suppressed): onset ≈ 140 °C, peak ≈ 0.15 kW/kg at 200–207 °C (sealed), ≈ 0.05 kW/kg at 180–190 °C rising to 0.11 at 255 °C (unsealed); slide 17: envelope of seven industrial probe profiles (start ≈ 380 °F, turning point ≈ 160–185 °F at ≈ 1.5–2 min, end ≈ 410 °F at 10–12 min); slide 26: E vs gas mass flow (uniform flow E = 1 − exp(−L), back-mixed E = L/(1+L), L = UA/G·Cg) for an unnamed roaster, E ≈ 0.85 → 0.39 as G goes 0.25 → 4 lb/s; slide 9: Schenker's HTST/LTLT inlet and bean profiles; slide 16: probe reading vs bean size, ambient temperature and moisture | Yes, read the relevant slides. Figures read by eye. |
| Al-Shemmeri, M. (2024). *A data driven approach to process & product simulations of coffee roasting.* EngD thesis, Univ. of Birmingham (`docs/papers/AlShemmeri2024EngD.pdf`, 439 pp.) | **Measured airflow vs fan setting for two drum roasters** (Table 2.3; hot-wire anemometer on the exhaust, roaster at ambient 20–25 °C): Aillio Bullet R1 V2 (0.3–1.0 kg, fan 1–9) G_a = 3.17e-4·f + 1.01e-4 kg/s; Petroncini TT8-10 (3–8 kg, fan 50–100%) G_a = 1.93e-3·f + 9.19e-2 kg/s. Feasible ranges (Table 2.2): Bullet 1 kg / power 7 / 800 s to 0.3 kg / power 9 / 360 s; Petroncini 8 kg / 500 °C inlet / 900 s to 3 kg / 550 °C / 360 s. Bullet in-drum thermocouple steady state Ts = 0.8·T_set − 32.3 (Eq. 2.4). Ch. 4: PEPT in the Bullet drum: dense bed (0–0.5 m/s) + in-flight region (0.5–2 m/s); bed area grows as beans roast; drum wall 250–300 °C conducts into the bed. Ch. 3.5: probe diameter 0.5–1.5 mm moves the turning point 15 → 30 s and 128 → 162 °C, and end-of-roast reading by up to 7 °C (spouted bed). Ch. 6 fits only the spouted bed; no drum heat-transfer fit. | Yes, read Ch. 2.1–2.2, 3.5, 4.3–4.4 |
| Vosloo, J. (2017). *Heat and mass transfer model for a coffee roasting process.* MEng dissertation, North-West University (`docs/papers/Vosloo_J_2017.pdf`) | **A complete measured shop-drum roast** (Genio 6 gas drum, 25 kW, 660 m³/h fan): 4 kg batches (3.64 kg dry), gas flow 0.047 kg/s by pitot at the exhaust at gas temperature (Table 5.3), 10 min roasts from 170–240 °C starts; inlet gas, bean probe and moisture vs time (App. G); first crack at probe 175–183 °C, 367–590 s; final moisture 0.9–2.8 wt%. His Schwartzberg-type model needed the bean area cut from 3.75 to 0.9 m² and dried too slowly. Used for `validation/vosloo_genio6.py` and the drying refit | Yes, read Ch. 3, 5, App. G |
| Schenker, S. (2000). *Investigations on the hot air roasting of coffee beans.* Diss. ETH No. 13620 (`docs/papers/roasting_hot_air_doctorate.pdf`) | Fluid-bed roasts with implanted bean thermocouples (HTST/LTLT) | On hand, **not yet read**. Next validation target |

## Used for first crack (2026-10-28)

| Source | What it supplies (code location) | Checked by us? |
|---|---|---|
| Anokye-Bempah, L. et al. (2025). *Sci. Rep.* 15:24192 | Ground L* 29.74 ± 1.9 at first crack across origins and profiles: crack by color (`Physics.first_crack_L`, `dataset.CRACK_L_SD`) | Yes |
| Al-Shemmeri, M. (2024). EngD thesis (Sec. 6.2.6, Fig. 6.19, PDF p. 317; Fig. 3.40, p. 180; Table 3.13) | Endothermic event at first crack before the exotherm; a model without it runs 5–18 °C hot within ~100 s: upper end of `blocks.CRACK_HEAT_RANGE` (~10–30 kJ/kg, our conversion) | Yes |
| Kelly, C. & Scott, J. (2014). Online thermal analysis of batch roasted coffee beans. ENZCon 2014, Hamilton NZ | Fluid bed, bean temperature on a 0.28 °C/s ramp: crack is a brief (15–20 s) dip then peak in heat load, ~5 %, possibly an airflow artifact; the roast is never net exothermic: lower end of `CRACK_HEAT_RANGE` | Yes |
| Wilson, P. S. (2014). Coffee roasting acoustics. *J. Acoust. Soc. Am.* 135(6), EL265 | A batch's first-crack chorus lasts ~2 min at ~200 °C internal: `blocks.CRACK_SPREAD_L` | Yes |
| Geiger, R. et al. (2005). *J. Food Sci.* 70(2), E124 | CO2 and reaction water start at 180–200 °C bean core; no crack signature | Yes |
| Fadai, N. et al. (2017). *Int. J. Heat Mass Transfer* | "A detailed physical explanation for First Crack has not yet been found" | Yes (crack passages) |
| Mutovkina, E. & Bredikhin, S. (2023). *Food Sci. Technol.* 43, e119722 | DSC of six origins: endothermic then exothermic, sharp events peaking 207–219 °C; heat in uncalibrated µV/mg and the table is internally inconsistent; heat demand rises with density | Yes (qualitative only) |
| Münchow, M. et al. (2020). *Beverages* 6(2), 29 | Probat roasts to equal Agtron color with development 1:20–6:45 min (Table 2); a possible color check, not used | Yes |
| Geiger, R. (2004). ETH Diss., doi:10.3929/ethz-a-004717409 | Al-Shemmeri cites it as evidence crack cooling is not steam or CO2 release | **Not obtained** |

## Used for the coffee archetypes (2026-10-28; web, mostly trade sources)

Found by web search; pages read through search summaries only (not saved).
Rough by intent (ASSUMPTIONS K1–K3); values in `roastsim/coffees.py`.

| Source | What it supplies |
|---|---|
| Mutovkina & Bredikhin 2023 (above; `document.pdf`) | Moisture and bulk density of six origins (Table 2): Ethiopia washed 9.2 %, 777 g/L; Brazil natural 8.6 %, 775; Colombia washed 11.6–11.7 %, 831–834; Brazil canephora 11.5 %, 836; moisture and density rise together (Fig. 2) |
| [Keffa Coffee, "Density & screen size in green coffee"](https://keffacoffee.com/resources/quality/density-screen-size) | Bulk density by origin: Ethiopia highland 710–780, Colombia 700–760, Brazil 660–720, Sumatra 650–710 g/L |
| [Mill47, "Green bean density"](https://mill47.coffee/blogs/deep-dive-beans/green-been-density) | Density tiers: Brazil lowland 640–670; high-grown washed East Africa, Costa Rica, Colombia 700–730; Ethiopia 1,800 m+, Kenya AA >730 g/L |
| [Coffee ad Astra, "The hardness of green coffee"](https://coffeeadastra.com/2019/11/23/the-hardness-of-green-coffee/) | Measured: Brazil ~660–680, Ethiopia and Kenya ~690–720 g/L; density rises with elevation |
| [Royal Coffee, moisture content and water activity](https://royalcoffee.com/green-coffee-analytics-relevance-to-roasters-buyers-and-producers-part-i-moisture-content-and-total-water-activity/); [Cafe Imports water-activity study (Fretheim)](https://images.cafeimports.com/Cafe_Imports_Water_Activity_In_Specialty_Green_Coffee_A_Long_Term_Observational_Study_Ian_Fretheim.pdf) | Green moisture norm 10–12 % (SCA); no reliable origin breakdown |
| [specialtycoffee.id, wet-hulled process](https://specialtycoffee.id/articles/wet-hulled-coffee-process/); [Algrano, Gayo wet-hull lot](https://www.algrano.com/products/8358-indonesia-gayo-wet-hull-giling-basah-dp-g1-us-organic-organic-arabica-semi-washed-sep-2025-jul-2026) | Wet-hulled Sumatra dried to 11–13 % (lots at 12–13 %; Indonesian G1 cap 12.5 %) |
| [Perfect Daily Grind, Kenya AA and Colombia Supremo grading](https://perfectdailygrind.com/2018/11/kenya-aa-colombia-supremo-understanding-coffee-grading/) | Screen sizes: Kenya AA 17–18, AB 15–16; Colombia Supremo 17–18, Excelso 15–16; Brazil 14–18 |
| [Sucrose accumulation in coffee (US patent 8,969,541)](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8969541) | Sucrose: arabica ~7–11 %, robusta ~4–5 % dry weight: robusta browns slower |
| [Fine Coffee Company, washed vs natural](https://www.finecoffeecompany.com/washed-coffee-vs-natural-coffee/) (citing Knopp et al. 2006) | Naturals hold more glucose and fructose than washed: browning ×1.15 |
| [Roast Magazine, "Decaf reconsidered"](https://www.roastmagazine.com/stories/decaf-reconsidered) (ZHAW research) | Decaf: higher density and water activity, darker surface, faster roast progression |
| [Swiss Water roasting guide](https://www.swisswater.com/roasting-guide); [Sweet Maria's decaf overview](https://library.sweetmarias.com/decaf-coffee-overview/) | Decaf green is darker (light brown to green-brown) and roasts a bit faster after first crack |
| [Barista Magazine, altitude](https://www.baristamagazine.com/altitude-the-hidden-factor-in-coffee-preparation/) | Roaster-site altitude moves crack (boiling point), not farm altitude; not modelled |
| Roaster blogs ([Bean Brew Digest](https://beanbrewdigest.com/bean-origins/how-does-arabica-coffee-compare-to-robusta-coffee)) | Robusta first crack ~202 °C vs arabica ~196 °C (unverified): direction only |

For the exhaust (ET2) calibration (2026-10-28): Bottazzi et al. 2012, *J. Food Eng.* 112, Fig. 8(e)
(measured industrial drum outlet temperature; `bottazzi-2012_jfe-112.pdf`, p. 8); Vosloo 2017
App. G (Genio 6 inlet air, pp. 173–186); [CoffeeRoast Co., "Coffee bean roasting curve
explained"](https://coffeeroastco.com/blogs/coffee-roast-co-blog/the-coffee-bean-roasting-curve)
(30–60 °C drop, unsourced); [Hoos Coffee Consulting, "Exhaust air temperature"](https://hoos.coffee/blog/blog/2016/exhaust-air-temperature)
(exhaust dips at charge; qualitative).

Web pages also consulted for first crack (secondary, not used for numbers):
[Barista Hustle on exo-/endothermy](https://www.baristahustle.com/lesson/rs-3-10-the-roles-of-exothermy-and-endothermy-in-roasting/),
[Mill City Roasters, roast sensory cues](https://millcityroasters.com/blogs/coffee-articles/roastery-sensory-cues),
[Daily Coffee News on Wilson 2014](https://dailycoffeenews.com/2014/05/26/a-quantitative-description-of-the-sounds-of-cracks-during-roasting).

## Wanted: papers to download

Put PDFs in `docs/papers/` (gitignored, since most are copyrighted). Links
found by web search on 2026-10-27; we did not open them (see memory rule: the
user downloads). Obtained so far: see "Papers on hand".

| # | Paper | Where to get it | Priority |
|---|---|---|---|
| 1 | ~~Schenker, S. (2000)~~ **Obtained 2026-10-27.** | — | — |
| 1b | (was) **Schenker, S. (2000)**, *Investigations on the hot air roasting of coffee beans*, Diss. ETH No. 13620 | Free PDF: [library.sweetmarias.com/.../roasting_hot_air_doctorate.pdf](https://library.sweetmarias.com/wp-content/uploads/2020/08/roasting_hot_air_doctorate.pdf) | High: implanted-thermocouple bean temperatures and moisture vs time; the data Bottazzi validated against |
| 2 | ~~Schwartzberg, "Roasting chemistry and profile roasting" (slides)~~ | **Obtained 2026-10-27** | — |
| 3 | **Schwartzberg (2002)**, "Modeling bean heating during batch roasting of coffee beans," Ch. 52 in *Engineering and Food for the 21st Century*, CRC Press | The DOI 10.1201/9781420010169.ch52 (taken from a citing paper, not verified) did not resolve for the user. ResearchGate requires an access request. Optional: constants already confirmed via Hernández 2007. | Low |
| 4 | ~~Al-Shemmeri, M. (2024), EngD thesis~~ | **Obtained 2026-10-27** | — |
| 5 | ~~Vosloo (2017), NWU thesis~~ | **Obtained 2026-10-27** | — |
| 6 | **Geiger, R. (2004)**, *Development of coffee bean structure during roasting: investigations on resistance and driving forces*, Diss. ETH No. 15430 | Not found by search. Try ETH Research Collection ([research-collection.ethz.ch](https://www.research-collection.ethz.ch)) searching "Geiger coffee". | Low |
| 7 | **Schwartzberg (2004)**, "Effect of the characteristic behavior of roaster blowers on bean heating in batch roasters," ICEF 9, Montpellier | Not online as far as search shows; conference proceedings only. A university library or interlibrary loan request is the only route. **Fine to skip:** his undated paper already gives the key point (blower mass flow ∝ gas density at T_GO, so G′ falls during a roast). | Low |
| 8 | **Schwartzberg (2006)**, "Improving industrial measurement of the temperature of roasting coffee beans," and **(2004/2006)** "Modelling exothermic heat generation during the roasting of coffee," 21st ASIC conference | Not online; ASIC proceedings. Library/ILL only. Item 2 may cover the same ground. | Low |
| 9 | Bustos Vanegas (2015) MSc thesis, UFV | [locus.ufv.br](https://locus.ufv.br/items/7cdb83b6-0d0b-476d-a8bb-af212f448761) | Optional (single-bean mode only) |

| 10 | **Tsotsas, E., Kwapinska, M., Saage, G. (2007)**, "Modeling of contact dryers," *Drying Technology* 25(7) | The spec's Sources link: [tvt.ovgu.de PDF](https://www.tvt.ovgu.de/tvt_media/Downloads/Publikationen/Selected+Papers/B141_Tsotsas_Kwapinska_Saage_Drying+Technol_2007.pdf) | **High for Task B** (wall-to-bean contact heat in drums; see HANDOFF.md) |

| 11 | **Anokye-Bempah, Styczynski, Ristenpart & Donis-González (2025)**, "A universal color curve for roasted arabica coffee," *Sci. Rep.* 15:24192, and its correction (Oct 2025) | Open access: [PMC12234775](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12234775/), correction [PMC12514254](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12514254/) | **Received 2026-10-27** (see Papers on hand) |

Considered, not used: the Kaggle "Coffee Bean Dataset" (4,800 lightbox photos, classes green/light/medium/dark; each class a different single coffee, e.g. Laos Typica, Doi Chaang, Brazil Cerrado; [description](https://gts.ai/dataset-download/coffee-bean-dataset-resized/)). No roast curves or calibrated color, so it can't give browning speed; possibly a test set for a color-based label later.

Dropped: Mondry (2004) SCAA talk (not published in findable form; only matters for Agtron↔L*).

## Wanted: roast logs

Artisan `.alog` files (or CSV exports) from **drum** roasters, to fit and check
the batch heat coefficient. Not air poppers or fluid beds. Most useful when each
log comes with:

- roaster make and model, and drum capacity
- green batch mass (the heat coefficient is per kg, so this is essential)
- where the ET probe sits (inlet air, drum air above the beans, or exhaust) and
  where the BT probe sits; probe type and diameter if known
- fan / airflow setting over the roast, and burner or heater power if logged
- green moisture and density if measured; roasted color (Agtron or L*) and
  weight loss if measured
- several batch sizes on the same machine, which tests the per-kg scaling directly

Put logs in `data/logs/<roaster>/` (`data/` is gitignored).

## Kaleido M2 facts (web, 2026-10-27; retailer and forum pages, not datasheets)

| Fact | Source |
|---|---|
| Carbon-fibre infrared heating tube; "infrared direct fire + hot air"; 50–400 g | [mycoffeestage.com](https://mycoffeestage.com/en/products/kaleido-m2-m2s-coffee-roasting-machine), [cliffandpebble.com](https://cliffandpebble.com/products/m2-dual-system-400g-coffee-roaster-kaleido-artisan-version-2-sealed) |
| M2 Pro rated 0.8 kW (user-posted spec table) | [home-barista.com](https://www.home-barista.com/roasting/kaleido-sniper-coffee-roaster-t71759.html) |
| No manufacturer heater rating found; kaleido-sniper.com may have a datasheet | — |

## Papers on hand

| File in `docs/papers/` | Paper | Received |
|---|---|---|
| `schwartzberg_batch-roasting-energy-use.pdf` | Schwartzberg, *Batch coffee roasting; roasting energy use; reducing that use* (the spec's "Sweet Maria's PDF") | 2026-10-27 |
| `al-shemmeri-2025_beverages-11-162.pdf` | Al-Shemmeri et al. 2025, *Beverages* 11(6), 162 | 2026-10-27 |
| `hernandez-2007_jfe-78.pdf` | Hernández et al. 2007, *J. Food Eng.* 78, 1141–1148 | 2026-10-27, from a full-issue download |
| `bottazzi-2012_jfe-112.pdf` | Bottazzi et al. 2012, *J. Food Eng.* 112, 243–252 | 2026-10-27, from a full-issue download |
| `stefanucci-1982_US4349573.pdf` | Stefanucci & Protomastro 1982, US Patent 4,349,573 | 2026-10-27 |
| `schwartzberg_roasting-chemistry-slides.pdf` | Schwartzberg, *Roasting chemistry and profile roasting* (slides) | 2026-10-27 |
| `AlShemmeri2024EngD.pdf` | Al-Shemmeri 2024, EngD thesis, Univ. of Birmingham | 2026-10-27 (copied locally by the user) |
| `Vosloo_J_2017.pdf` | Vosloo 2017, MEng dissertation, North-West University | 2026-10-27 |
| `roasting_hot_air_doctorate.pdf` | Schenker 2000, Diss. ETH No. 13620 | 2026-10-27 |
| `anokye-bempah-2025_sci-rep-15-24192.pdf`, `anokye-bempah-2025_correction.pdf` | Anokye-Bempah et al. 2025, *Sci. Rep.* 15:24192, and correction | 2026-10-27 |
| `Journal of Food Science - 2006 - Geiger - ….pdf` | Geiger et al. 2005, *J. Food Sci.* 70(2), E124–E130 | 2026-10-28 |
| `NabilCoffee18.pdf` | Fadai et al. 2017, *Int. J. Heat Mass Transfer* (author copy) | 2026-10-28 |
| `1-s2.0-S0260877407006127-main.pdf` | Hernández, Heyd & Trystram 2008, *J. Food Eng.* 87, 314–322 (on-line brightness) | 2026-10-28 |
| `OnlineThermalAnalysisOfbatchRoastedCoffeeBeans-KellyScott.pdf` | Kelly & Scott 2014, ENZCon | 2026-10-28 |
| `document.pdf` | Mutovkina & Bredikhin 2023, *Food Sci. Technol.* 43, e119722 | 2026-10-28 |
| `el265_1_1.4874355.pdf` | Wilson 2014, *J. Acoust. Soc. Am.* 135(6), EL265–EL269 | 2026-10-28 |
| `beverages-06-00029-v2.pdf` | Münchow et al. 2020, *Beverages* 6(2), 29 | 2026-10-28 |

The two journal-issue downloads also held 59 unrelated articles, which were not kept.
