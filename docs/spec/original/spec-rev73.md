# Roast Simulator — Physics Model Spec

2026-10-26 · @Bo

## Overview

This simulator generates synthetic coffee roasts so we can train a generative model without real roast data. Given a bean and a target result (ground color and development time), the model will propose roast settings. The simulator supplies the thousands of example roasts it learns from, and it scores the model's proposals.

**Why simulate.** Public roast logs paired with measured outcomes across many beans essentially don't exist; roasters keep their logs private. We build the data from physics instead.

**What it is and isn't.** Every equation and number comes from published roasting research and is cited where it's used. The one exception is labeled as a guess. The result is physically plausible but not validated against any real roaster, so our conclusions are about the method, not about a specific machine.

**How this doc is organized**

1. **The ReLU roast profile:** what a simulated roast looks like and which settings the model controls.
2. **What the simulator includes:** the three versions we plan to build, and what each one simulates.
3. **Blocks 1–6:** the physics, one block per section: air and heat transfer, bean heating, drying and reaction heat, bean properties, color, probes.
4. **Events and the dataset:** how roast milestones are detected and what each generated roast records.
5. **Numerical implementation and validation:** how to solve it, and the checks it must pass before we generate data.
6. **Where the numbers come from, limitations, sources.**

## The ReLU roast profile

A ReLU roast holds the environment temperature (ET, the hot air around the beans) flat until dry end, then lowers it in a straight line until the beans reach the drop temperature. Flat-then-linear is the shape of the ReLU function, hence the name. The heater runs under PID control, so the roaster follows an ET setpoint rather than a power setting.

> **[Figure: ReLU roast profile · schematic, not to scale]** Interactive diagram in the web doc (node/3650ef73-f615); not copied.

**The setpoint**

```latex
ET_{set}(t) = \begin{cases} ET_0 & t < t_{DE} \\ ET_0 - r\,(t - t_{DE}) & t \ge t_{DE} \end{cases}
```

t_DE is the moment dry end is detected (probe bean temperature crosses a threshold; see Events). The roast ends when probe bean temperature reaches the drop temperature T_drop.

**Why this is easy for a beginner.** A roast comes down to three steps, and only the last two are choices:

1. **Charge temperature ET_0 is solved, not chosen.** It is set per bean so dry end lands at a fixed target time t_DE*. Because ET is flat before dry end, this depends only on the bean and the fan, never on the later settings.
2. **After dry end, ET falls at rate r.**
3. **The roast drops when the probe reads T_drop.**

**Model inputs and outputs**

| Role | Variable | Range and where it comes from |
| --- | --- | --- |
| Model input | Bean: moisture, density, size, batch mass | Published ranges (Bean properties section) |
| Model input | Targets: ground color L*, development time in seconds | Whatever the simulator can reach |
| Model output | Fan, expressed as air speed v at the beans | **Guess:** the one number with no published source (Block 1) |
| Model output | ET drop rate r after dry end, °C/min | **Derived:** r ≤ (ET_0 − 200 °C) / (time from dry end to drop), so ET stays in the 200–280 °C range where heat transfer was measured |
| Model output | Drop temperature T_drop (probe reading) | 190–236 °C: 190 °C is the minimum for acceptable flavor, 236 °C a medium-roast reference ([Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf)) |
| Solved per bean | Charge temperature ET_0 | Root-find within 200–280 °C so dry end hits t_DE* |
| Fixed method settings | Target dry-end time t_DE*; dry-end threshold T_DE | Group to pick. Start with 240–330 s, so total roast time lands in the 480–720 s Schwartzberg reports as regular, and 150 °C |

**Why the model must be generative.** Three outputs serve two targets, so for a given bean a whole family of settings hits the same color and development time. The model should return that family, not one averaged answer.

**Solving for charge temperature.** Use a bracketing root-finder on ET_0 (`scipy.optimize.brentq`). Each solve costs several simulator calls, but it can be cached per bean and fan setting and reused across every r and T_drop. If no ET_0 in 200–280 °C reaches dry end on time, store the bean as unreachable instead of dropping it. Unreachable cases are data for the question "which roasts can a ReLU profile hit?"

**Development time is a result, not a setting.** It equals drop time minus first-crack time, and the model has to choose r and T_drop so it comes out on target. Development time ratio (development time divided by total time) is computed afterward for analysis only.

## What the simulator includes

We build the simulator in three versions with identical inputs and outputs, so the ML pipeline never changes. v1 is the version the report's conclusions rest on; v2 is a stretch goal.

| Piece | v0 (week 1) | v1 (report) | v2 (stretch) |
| --- | --- | --- | --- |
| Air temperature (ET) | Set equal to the setpoint (perfect PID) | Same as v0 | Simulated: heater, drum heat storage and PID loop; ET becomes a result |
| Bean temperature | One temperature per bean | 10 radial shells, center to surface | Same as v1 |
| Drying, reaction heat, color | Whole bean | Each shell separately | Same as v1 |
| Probe reading (BT) | Lagged bean temperature | Lagged bean-surface temperature | Same as v1 |
| Where parameters come from | Published research | Published research | Published research, plus drum values fit to logs from a real roaster |

**Why ET is set rather than simulated in v0 and v1.** Simulating the drum and PID loop takes only a few more equations (Block 1 sketches them). The problem is the numbers: drum heat capacity, heater power and drum-to-air heat transfer have no published values for a small drum roaster. So v0 and v1 assume a perfect PID: ET equals the setpoint at every moment.

**What that assumption misses.** Right after charge, cold beans pull ET below the setpoint for a minute or two while the PID recovers. That slows the early roast, so a real roaster will need a higher charge temperature than the simulator solves for. Later in the roast, a tuned PID follows a slow ramp closely, so the error is concentrated at the start. v2 adds the drum back once we can fit its few parameters to logged roasts from a real machine.

**Not modeled in any version:** CO2 release, bean swelling, second crack, flavor, bean-to-bean differences within a batch, and beans tumbling in the drum.

> **[Figure: simulator blocks · data flow per time step]** Interactive diagram in the web doc (node/d398b779-8102); not copied.

Each time step runs the six blocks in order: air temperature sets the heat flowing into the bean surface, heat conducts inward, each shell dries, releases reaction heat and darkens at its own temperature, and a virtual probe reports what Artisan would log. Only the probe curves ever become model inputs.

**What one simulated roast produces**

- **Logged curves at 1 Hz:** probe bean temperature (BT), ET, rate of rise. These match what a real Artisan log contains.
- **Hidden truth:** true mean, surface and center bean temperature, moisture and color. Used for analysis, never as model inputs.
- **Events:** turning point, dry end, first crack, drop.
- **Final quality:** ground color L*, whole-bean color L*, the difference between them, final moisture, roast loss.

**State variables the solver integrates**

- **v0:** bean temperature, moisture, reaction heat released so far, color L*, probe temperature (5 states).
- **v1:** per shell, temperature, moisture, reaction heat and color; plus probe temperature (4N + 1 states, 41 at N = 10).
- **v2:** v1 plus drum temperature and the PID integral term.

## Block 1: Air temperature and heat into the bean

In v0 and v1, air temperature equals the ET setpoint. Heat enters the bean through a heat-transfer coefficient that was measured in a drum roaster at those same air temperatures.

**Air temperature (v0, v1)**

```latex
T_a(t) = ET_{set}(t)
```

**Heat flux into the bean surface.** [Bustos-Vanegas et al. 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full) roasted single beans in a gas-fired rotating drum at 45 rpm. They fitted one coefficient h that combines convection and radiation:

```latex
q_s = h(T_a)\,(T_a - T_s)
```

| Air temperature (°C) | Fitted overall h, W/(m²·K) | Convective part (Ranz–Marshall), W/(m²·K) | Fit R² |
| --- | --- | --- | --- |
| 200 | 60.20 | 15.91 | 0.994 |
| 220 | 72.36 | 16.27 | 0.993 |
| 240 | 68.00 | 16.65 | 0.986 |
| 260 | 81.62 | 17.04 | 0.985 |
| 280 | 102.55 | 17.43 | 0.973 |

- **Use linear interpolation** between rows and never extrapolate. This is why ET must stay within **200–280 °C**.
- **For v1 (radial shells)**, the same author's shell-model fits span 70–160 W/(m²·K) ([Bustos Vanegas 2015](https://locus.ufv.br/items/7cdb83b6-0d0b-476d-a8bb-af212f448761)), but we couldn't read a per-temperature table. Scale the table above by a factor c between 1.16 and 1.56, which keeps every value inside 70–160 (70/60.2 and 160/102.55).
- **T_s** is the bean surface temperature (in v0, the single bean temperature).

**Fan.** Assume the fan changes only the convective part of h:

```latex
h = h_{table}(T_a) - h_c(0.02\ \mathrm{m/s}) + h_c(v), \qquad Nu = \frac{h_c d_p}{k_a} = 2 + 0.6\,Re^{0.5} Pr^{0.33}
```

The 0.02 m/s baseline is the air speed in the Bustos-Vanegas experiments (taken from Fabbri et al.). Air properties come from standard tables. **This is the simulator's one guess:** no source gives the air speed at the beans for a given fan setting on a drum roaster. Keep the range of v modest until it can be measured.

**Single-bean data.** In those experiments each bean hung alone, touching neither the drum nor other beans. Bean-to-bean contact and air cooling as it passes through the bean pile are therefore not modeled.

### v2: drum and PID loop (stretch goal)

v2 makes ET a result instead of an input. The bean side stays the same; three relations replace the T_a = ET_set line:

```latex
m_d c_d \frac{dT_d}{dt} = P(t) - U_{da}(T_d - T_a) - U_{loss}(T_d - T_{amb})
```

```latex
G c_a (T_a - T_{amb}) = U_{da}(T_d - T_a) - n_b A_b\, h\,(T_a - T_s)
```

```latex
P(t) = \mathrm{clip}\!\left(K_p e + K_i\!\int e\,dt + K_d \dot e,\; 0,\; P_{max}\right), \qquad e = ET_{set} - T_{ET}
```

- The first line is the drum's heat balance; the second solves air temperature each step, since air stores almost no heat. The third is the PID loop.
- c_a ≈ 1.12 kJ/(kg·K) for hot roaster gas ([Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf)). n_b is the number of beans and A_b one bean's surface area.
- **Unknowns:** drum heat capacity m_d c_d, conductances U_da and U_loss, heater power P_max, and airflow G for each fan setting. Fit them by least squares to a handful of logged roasts (ET, BT and heater power from Artisan). [Al-Shemmeri et al. 2025](https://www.mdpi.com/2306-5710/11/6/162) fitted their roaster model to thermocouple data the same way. Take PID gains from the real controller's settings.

## Block 2: Bean heat transfer

The literature says one bean temperature is not enough: fitted Biot numbers for a bean in a drum are 0.48–0.82 ([Bustos-Vanegas et al. 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full)), and treating a body as one temperature only works below about 0.1. So v0 is a stand-in to get the pipeline running, and v1 (radial shells) is the model the report's conclusions rest on.

One representative bean stands for the whole batch. Every equation is written per kilogram of dry matter, because dry mass stays nearly constant while water leaves.

### v0: one-temperature bean

This is Schwartzberg's bean balance as implemented by [Bustos-Vanegas et al. 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full) (their Eq. 6), rewritten per kilogram of dry matter:

```latex
m_{dm}\, C_B(T_b, X)\, \frac{dT_b}{dt} = A_b\, q_s \; - \; m_{dm}\, \lambda \left(-\frac{dX}{dt}\right) \; + \; m_{dm}\, Q_r
```

- m_dm is one bean's dry mass, A_b its surface area, q_s the surface heat flux from Block 1.
- The evaporation term (Block 3) cools the bean, and the reaction term (Block 4) heats it.
- C_B, λ and the other properties are in the Properties section.

**Correction for internal gradients.** [Al-Shemmeri et al. 2025](https://www.mdpi.com/2306-5710/11/6/162) keep the bean lumped but shrink the heat-transfer coefficient to account for a cooler center:

```latex
h_{eff} = \frac{h}{1 + \eta_A\, Bi}, \qquad Bi = \frac{h\, L_c}{k}
```

η_A is fitted between 0.01 and 1. Use this in v0 only; v1 resolves the gradient directly.

### v1: radial shells

Treat the bean as a sphere with the same volume, R = (3V/4π)^(1/3), split into N shells (start with N = 10). Heat conducts inward, and each shell dries, reacts and darkens at its own temperature:

```latex
\rho_{dm}\, C_B(T, X)\, \frac{\partial T}{\partial t} = \frac{1}{r^2}\frac{\partial}{\partial r}\left(k\, r^2 \frac{\partial T}{\partial r}\right) - \rho_{dm}\, \lambda \left(-\frac{\partial X}{\partial t}\right) + \rho_{dm}\, Q_r
```

Boundary conditions: the center is symmetric, and the surface takes the heat flux from Block 1.

```latex
\left.\frac{\partial T}{\partial r}\right|_{r=0} = 0, \qquad \left. k \frac{\partial T}{\partial r}\right|_{r=R} = q_s(T_s)
```

**Discretized** (finite volume, shell i from center to surface, face areas A = 4πr² at shell boundaries):

```latex
m_i C_{B,i} \frac{dT_i}{dt} = \frac{k A_{i-\frac12}}{\Delta r}(T_{i-1} - T_i) - \frac{k A_{i+\frac12}}{\Delta r}(T_i - T_{i+1}) - m_i \lambda\left(-\frac{dX_i}{dt}\right) + m_i Q_{r,i}
```

The innermost shell drops the inward term. The outer shell replaces its outward term with A_R q_s. Estimate surface temperature by extrapolating half a shell outward, T_s ≈ T_N + q_s Δr / (2k), so radiation and convection see the true surface rather than the outer shell's average.

**What changes between v0 and v1**

| Quantity | v0 (one temperature) | v1 (shells) | Source |
| --- | --- | --- | --- |
| Fitted overall h, single bean in drum | 60–110 W/(m²·K) | 70–160 W/(m²·K) | [Bustos Vanegas 2015, MSc thesis](https://locus.ufv.br/items/7cdb83b6-0d0b-476d-a8bb-af212f448761) |
| Internal gradient | Approximated by h_eff | Resolved | [Al-Shemmeri et al. 2025](https://www.mdpi.com/2306-5710/11/6/162) |
| Drying front | Cannot appear | Should appear: dry outer region, moist core | [Fadai et al. 2016](https://ora.ox.ac.uk/objects/uuid:c2433f0b-fc40-4d7c-a207-5453349f6f91) |

The fitted h is larger for v1 because the lumped model has to absorb the slow interior into a smaller coefficient. Sample h from the column that matches the model version.

## Blocks 3 and 4: Moisture loss and reaction heat

Evaporation is the main heat sink before first crack, and the literature disagrees on how much heat the roasting reactions give back. Both blocks use Schwartzberg's kinetics as published in [Bustos-Vanegas et al. 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full) (their Eqs. 4–5, from Schwartzberg 2002). Treat the reaction heat as an ensemble knob rather than a fixed value.

### Block 3: Drying

```latex
-\frac{dX}{dt} = 4.32 \times 10^{9}\; \frac{X^2}{d_p^{\,2}}\; \exp\!\left(\frac{-9889}{T + 273.2}\right)
```

- X is moisture in kg water per kg dry matter, d_p the equivalent bean diameter in **mm**, d_p = (6V/π)^(1/3), T in °C, t in seconds.
- Starting moisture in the literature: 0.10–0.13 kg/kg dry basis.
- **Sanity check:** at T = 200 °C, X = 0.13 and d_p = 6.5 mm, the rate is about 1.4 × 10⁻³ per second. If your code gives a very different number, check units first.

**Heat of evaporation, λ:** sample from 2300 kJ/kg (pure water, [Fadai et al. 2016](https://ora.ox.ac.uk/objects/uuid:c2433f0b-fc40-4d7c-a207-5453349f6f91)) to 2760 kJ/kg (about 1.2 times water's, since the bean holds its water more tightly, [Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf)).

**In v1** apply the same rate in each shell using that shell's own T_i and X_i. This is our assumption, not a published method: Schwartzberg fit the equation to whole beans. Check that v1's volume-averaged moisture tracks v0 under the same heating. If the group wants real moisture transport later, [Fabbri et al. 2011](https://cris.unibo.it/handle/11585/102581) solve a diffusion equation with an Arrhenius diffusivity. Be aware that [Fadai et al. 2016](https://ora.ox.ac.uk/objects/uuid:c2433f0b-fc40-4d7c-a207-5453349f6f91) found Fabbri's surface condition can become numerically unstable.

### Block 4: Exothermic reaction heat

```latex
Q_r = A\, \exp\!\left(\frac{-H_a/R}{T + 273.2}\right) \frac{H_{et} - H_e}{H_{et}}, \qquad \frac{dH_e}{dt} = Q_r
```

| Constant | Value | Meaning |
| --- | --- | --- |
| A | 116,200 kW per kg dry matter | Rate prefactor |
| H_a/R | 5500 K | Activation temperature |
| H_et | 232 kJ per kg dry matter | Total heat the reactions can release |
| H_e | State variable, starts at 0 | Heat released so far; the reaction slows as it nears H_et |

Bustos-Vanegas switch the term on above 150 °C. Our rough check: about 0.26 kW/kg at 150 °C and 1.0 kW/kg at 200 °C. That compares with about 0.3 kW/kg needed to heat dry beans at 10 °C/min, so this term can reshape the curve near first crack.

**The sources disagree, so make it a knob.** Multiply Q_r by a scale factor s_r sampled from 0 to 1:

- [Bustos-Vanegas et al. 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full) include it, but find evaporation affects bean temperature more than the reactions do.
- [Schwartzberg's](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf) DSC work saw onset near 135 °C and a marked exotherm near 190 °C, yet concluded the reaction heat is negligibly small for energy accounting.
- [Al-Shemmeri et al. 2025](https://www.mdpi.com/2306-5710/11/6/162) set it to zero before first crack.

If a ReLU conclusion flips between s_r = 0 and s_r = 1, the report should say so.

**Optional: roast loss.** Dry-matter loss (excluding chaff) runs from 0.022 kg/kg for a very light roast to 0.068 for medium and 0.160 for very dark ([Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf), Table 1). Total roast loss is that plus the water evaporated. Tying dry-matter loss to H_e/H_et is our assumption, if the group wants roast loss as an output.

## Bean properties

These are the values every block shares. Where two sources disagree, sample across both. The specific heat formula is the one most likely to cause unit bugs, so check its units first.

| Property | Value or formula | Units | Source |
| --- | --- | --- | --- |
| Specific heat (primary) | C_B = 1.099 + 0.0070 T + 5.0 X | kJ per kg dry matter per K; T in °C, X dry basis | [Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf), from DSC |
| Specific heat (alternative) | c_p = 2.59 × 10⁴ · ρ^(−0.45) | J/(kg·K), ρ in kg/m³ | [Al-Shemmeri et al. 2025](https://www.mdpi.com/2306-5710/11/6/162) |
| Thermal conductivity | 0.08–0.14; or k = 7.31 × 10⁻⁵ ρ + 0.045 | W/(m·K) | 0.11 from Fabbri via [Bustos-Vanegas 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full); 0.08 in [Fadai 2016](https://ora.ox.ac.uk/objects/uuid:c2433f0b-fc40-4d7c-a207-5453349f6f91); formula from [Al-Shemmeri 2025](https://www.mdpi.com/2306-5710/11/6/162) |
| Intrinsic density, green → roasted | 1279 ± 87 → 806 ± 111 (part-roasted) → 563 ± 51 | kg/m³ | [Al-Shemmeri et al. 2023](https://research.birmingham.ac.uk/files/185158647/1_s2.0_S0963996922013114_main.pdf) |
| Density vs moisture | ρ = 8721 X + 422 (stated valid for 530–1047 kg/m³) | kg/m³, X in kg/kg | [Al-Shemmeri et al. 2025](https://www.mdpi.com/2306-5710/11/6/162) |
| Bulk density, green → roasted | 705 → 301 | kg/m³ | [Al-Shemmeri et al. 2023](https://research.birmingham.ac.uk/files/185158647/1_s2.0_S0963996922013114_main.pdf) |
| Bean volume, green → roasted | 106 ± 20 → 193 ± 38 | mm³ | Same |
| Single-bean geometry | V = 143.6 mm³, A = 163 mm², characteristic length 0.88 mm | — | [Bustos-Vanegas 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full), Table 1 |
| Bean dimensions | 6.18 × 3.84 × 8.54 mm, equivalent diameter 5.87 mm; large Arabica about 10.3 × 7.3 × 4 mm | mm | [Al-Shemmeri 2025](https://www.mdpi.com/2306-5710/11/6/162); [Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf) |
| Initial moisture | 0.10–0.13 | kg water per kg dry matter | 0.1006 in [Al-Shemmeri 2025](https://www.mdpi.com/2306-5710/11/6/162); 0.1296 in [Bustos-Vanegas 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full) |
| Roaster gas specific heat | 1.12 | kJ/(kg·K) | [Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf) |
| Bean emissivity | — | — | **Not used: radiation is inside the fitted h (Block 1)** |

**Two consistency notes**

- The density formula gives about 1294 kg/m³ at X = 0.10, which matches the measured green density of 1279. Outside its stated range it is an extrapolation.
- For v1, convert to dry-matter density, ρ_dm = ρ / (1 + X), and keep bean geometry fixed at the green volume. Beans nearly double in volume by the end of a roast, so a later version could interpolate volume between the green and roasted values above. That is listed under weaknesses.

## Block 5: Color and first crack

Each shell darkens by its own Arrhenius clock. Ground color is the mix of all shells, and whole-bean color is the outer shell. We calibrate one rate constant against a measured fact (L* at first crack), and a second measured fact becomes a free validation test.

**Color kinetics, per shell** (L* = CIELAB lightness, 0 black to 100 white):

```latex
\frac{dL_i}{dt} = -k(T_i)\,L_i^{\,n}, \qquad k(T) = k_{ref}\, \exp\!\left[-\frac{E_a}{R}\left(\frac{1}{T} - \frac{1}{T_{ref}}\right)\right]
```

| Parameter | Value | Source |
| --- | --- | --- |
| Default: order n and E_a | n = 2, E_a = 145.9 kJ/mol (n = 1 gives 128.7). Second order matched whole-bean drum roasts better | [Azeredo 2011, UF dissertation](https://ufdcimages.uflib.ufl.edu/UF/E0/04/31/68/00001/azeredo_a.pdf), isothermal 170–200 °C, ground coffee |
| Sensitivity: two-stage first order | E_a = 59.7 kJ/mol before a light-medium roast degree, 170.2 kJ/mol after | [Wang & Lim 2014](https://link.springer.com/doi/10.1007/s11947-013-1159-8), isothermal 220–250 °C |
| Starting L* | 60–64 (green, ground) | Azeredo (64.08 ± 1.36); [Anokye-Bempah et al. 2025](https://www.nature.com/articles/s41598-025-06601-w.pdf) |
| k_ref at T_ref | Not published in a form we could read | **Calibrated** to a published target (below) |

This is the general nth-order rate law Azeredo tested; it needs no parameters beyond those in the table.

With E_a near 129 kJ/mol, color changes about 48 times faster at 200 °C than at 150 °C. Published activation energies span 60–170 kJ/mol, so sample the model choice in the ensemble. Darkening is therefore concentrated late in the roast, which is why development time matters.

**Calibrating k_ref.** Specialty arabica reaches ground L* = 29.7 ± 1.9 at first crack, across roast profiles and origins ([Anokye-Bempah et al. 2025](https://www.nature.com/articles/s41598-025-06601-w.pdf), 39 roasts on a 5 kg Probat drum plus a 20-paper meta-analysis). Pick k_ref so one reference roast hits 29.7 at first crack. Then check every other roast: if the simulator is sound, L* at first crack should stay near 29.7 regardless of profile. That second check is free validation against real data.

**Full color from L* alone.** The same paper found a single curve for a* and b* (ground arabica):

```latex
a^* = -14.498 + 1.341 L^* - 0.015 (L^*)^2, \qquad b^* = -30.221 + 2.244 L^* - 0.020 (L^*)^2
```

This lets the presentation show real color swatches for any simulated roast. Their reference points: first crack L* 29.7, second crack 20.0, end of their roasts 17.2.

**Whole bean vs ground**

- **Whole-bean color** = the outer shell's L*.
- **Ground color** = all shells mixed. Grinding mixes reflected light, not L* values. So convert each shell to relative luminance, Y = ((L* + 16)/116)³, take the mass-weighted average, and convert back. This is a standard color-science step and our assumption for coffee.
- **Development gap** ΔL = L*_ground − L*_whole. It is positive when the inside is lighter than the outside. [Anokye-Bempah et al.](https://www.nature.com/articles/s41598-025-06601-w.pdf) confirm whole-bean color differs significantly from ground, but give no numbers. Treat ΔL as a relative uniformity index, not a prediction of a meter reading: real whole-bean readings also depend on surface texture and oils, which we don't model.

**First crack event.** First crack fires when bean temperature reaches T_FC. Use volume-averaged temperature by default, and rerun with center temperature as a sensitivity check. Sample T_FC from 175–200 °C (true bean temperature, not probe reading). The literature anchors are loose: the marked exotherm near 190 °C and a minimum acceptable final bean temperature of 190 °C ([Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf)); roasting onset at 186 °C in a spouted bed ([Guatemala Morales et al.](https://ciatej.repositorioinstitucional.mx/jspui/bitstream/1023/288/3/Modelo%20empirico.pdf)); exothermic reactions starting around 180–190 °C ([Faella & Zuliani](https://www.politesi.polimi.it/retrieve/1f839306-264f-4464-b23f-28df36e8fd40/Executive%20Summary.pdf)).

The low end comes from a [North-West University thesis](https://repository.nwu.ac.za/handle/10394/26094) that compared three heat and mass transfer models against real roasts and put first crack at about 175–180 °C.

## Block 6: Virtual probes

A real bean probe does not read bean temperature. It sits in the bean bed, touches both beans and hot air, and lags behind both. Modeling that is what makes simulated curves look like Artisan logs, including the turning-point dip right after charge. Every dataset curve that a model sees as input must come from this block, never from the true bean temperature.

**Bean temperature probe (BT)**:

```latex
\frac{dT_{BT}}{dt} = K\,(T_s - T_{BT})
```

- This is the published form: a first-order lag on bean temperature, with K fitted between 0.01 and 1 s⁻¹ ([Al-Shemmeri et al. 2025](https://www.mdpi.com/2306-5710/11/6/162), Eq. 20). [Faella & Zuliani](https://www.politesi.polimi.it/retrieve/1f839306-264f-4464-b23f-28df36e8fd40/Executive%20Summary.pdf) use the same form.
- Al-Shemmeri et al. note the probe also sees hot air, but they don't model that mix, so we don't either.
- T_s is the bean surface temperature (in v0, the bean temperature).
- The probe starts at ET_0, the hot drum's temperature. It falls toward the cold beans, then rises with them: that is the turning point.

**Environment probe (ET):** in v0 and v1, with perfect PID tracking, ET reads the setpoint, so log ET = ET_set(t). No extra parameters.

**Logging.** Record T_BT and T_ET at 1 Hz. Compute rate of rise in °C/min with the same smoothing window you'll use on real Artisan logs, so simulated and real curves are processed identically. Optionally add Gaussian noise of a few tenths of a degree, so the generative model doesn't learn to rely on perfectly smooth curves.

## Events and the dataset

Four milestones structure every roast. Two of them (dry end and drop) are triggered by the probe reading, just as a roaster at the machine would trigger them.

**Event definitions**

1. **Charge:** t = 0. Beans enter at room temperature, the ET setpoint holds at ET_0, and the probe starts at ET_0 (it sat in the hot drum).
2. **Turning point:** the minimum of probe BT after charge.
3. **Dry end:** probe BT crosses T_DE (default 150 °C, a common roasting convention; keep it a config value). The ET setpoint starts falling at this moment, and this is the event the charge-temperature solve aims at t_DE*.
4. **First crack:** hidden bean temperature reaches T_FC (Block 5). Also log the probe BT at that moment, since that is what a roaster would see.
5. **Drop:** probe BT reaches T_drop. The run ends here; cooling is out of scope.
6. **Fail-safes:** no drop within 20 minutes (a stalled roast, where ET fell too fast) or bean temperature above 260 °C marks the roast unreachable or invalid.

**One dataset record**

| Field group | Contents |
| --- | --- |
| Bean | Starting moisture, green density, bean volume, batch mass |
| Physics member | Ensemble ID plus its sampled parameters (h scale c, conductivity, reaction-heat scale, color model, T_FC, probe lag, t_DE*, …) |
| Settings | Fan air speed v, ET drop rate r, drop temperature T_drop; solved ET_0 and how many simulator calls the solve took |
| Logged curves | BT, ET and rate of rise at 1 Hz, from Block 6 only |
| Events | Time and probe BT at turning point, dry end, first crack, drop |
| Outcomes (these become the model's targets) | Ground L*, development time, whole-bean L*, the gap between them, a* and b*, final moisture, roast loss |
| Hidden truth | Mean, surface and center temperature; moisture and L* per shell (analysis only) |
| Flags | Valid, unreachable, failed |

**A comparison set.** Also generate roasts where ET_0 is free and the setpoint has three or four straight segments instead of one. Comparing the colors and development times each set can reach answers "does the ReLU simplification give up any reachable roasts?"

**Counting real-world cost.** In the experiment where the model adapts to a new roaster, every simulated roast stands for a real batch of beans. Count both the roasts spent solving for charge temperature and the roasts spent tuning r, T_drop and fan. A small model that predicts ET_0 from bean properties, trained on the solved values in the dataset, could cut the first number to zero or one roast per new bean.

## Numerical implementation and validation

This is a small, mildly stiff ODE system that a laptop can solve thousands of times. Correctness comes from the checklist at the end, which should pass before anyone generates training data.

**Solver**

- **Reference solver:** `scipy.integrate.solve_ivp` with `method="LSODA"` (or `"BDF"`), `max_step=1.0`, output at 1 Hz via `t_eval`. Use three events on the probe BT and bean state: dry end (switches the setpoint from flat to its ramp), first crack (logged), and drop (terminal, when probe BT reaches T_drop).
- **Why it's stiff:** with k ≈ 0.11 W/(m·K), ρ ≈ 1279 kg/m³ and c_p ≈ 1.8 kJ/(kg·K), heat diffuses across one of 10 shells in about 2 s. Meanwhile the setpoint changes over minutes. An explicit method needs steps well under a second.
- **Fast solver for dataset generation:** a fixed-step RK4 at 0.1 s, written in NumPy over a batch dimension so hundreds of roasts advance together. Check it against the reference solver on a few roasts before trusting it.
- **Air temperature** is the ET setpoint from Block 1, evaluated inside every right-hand-side call.
- **Bookkeeping:** keep every term of every energy balance as a named output, which makes the energy check below a one-liner.

**Ensemble and plausibility filter**

1. Draw a member: every parameter that has a published range (h scale c for v1, k, λ, s_r, color model and E_a, T_FC, probe K). Nothing is drawn from a guessed range except fan air speed.
2. Run one fixed reference roast on a fixed reference bean. Calibrate that member's k_ref so ground L* = 29.7 at first crack.
3. Accept the member only if the reference roast looks like a real roast: drop within 480–720 s ([Schwartzberg](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf)), a visible turning point, a declining rate of rise into first crack, and final moisture near 2% ([Faella & Zuliani](https://www.politesi.polimi.it/retrieve/1f839306-264f-4464-b23f-28df36e8fd40/Executive%20Summary.pdf)).
4. Keep 10–20 accepted members. Hold one or two out as the "new roaster" for the adaptation experiment. In v1, members differ only through h, air speed, probe lag and bean physics, so the adaptation test is milder than switching real machines. v2 adds drum differences; until then, say so in the report.

**Validation checklist (all must pass before data generation)**

- [ ] Energy closes: heater energy in equals the change in stored heat plus evaporation, reactions, losses and exhaust air, within 1%
- [ ] v1 with N = 1 reproduces v0
- [ ] Grid convergence: first-crack time barely moves from N = 10 to N = 20
- [ ] Single-bean mode (fixed air temperature 200–280 °C, no drum) matches the shape of [Bustos-Vanegas et al. 2025](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full) curves
- [ ] v1 shows a drying front: dry outer shells, moist core ([Fadai et al. 2016](https://ora.ox.ac.uk/objects/uuid:c2433f0b-fc40-4d7c-a207-5453349f6f91))
- [ ] Probe BT shows a turning point and a declining rate of rise
- [ ] L* at first crack stays near 29.7 ± 1.9 across different profiles, not just the calibration roast ([Anokye-Bempah et al. 2025](https://www.nature.com/articles/s41598-025-06601-w.pdf))
- [ ] Unit test: Block 3's drying rate gives about 1.4 × 10⁻³ s⁻¹ at the sanity-check point

**Runtime.** Time one roast early, including the dry-end root-finding, and size the dataset from that. Vectorized RK4 is the lever if it's too slow.

## Where the numbers come from

Only one physical quantity in v0 and v1 has no published source: how a fan setting maps to air speed at the beans. Every other number falls into one of the categories below, which tell the report how much weight each result can bear.

| Category | What falls here | Used in |
| --- | --- | --- |
| **Published value or equation** | Bean energy balance; h versus air temperature; Ranz–Marshall convection; drying and reaction-heat constants; specific heat; density, volume and bean size; starting moisture; a* and b* from L*; probe-lag form; drop-temperature range 190–236 °C; valid ET range 200–280 °C; plausibility targets (480–720 s roast, about 2% final moisture, L* 29.7 at first crack) | Blocks 1–6, ReLU ranges, ensemble filter |
| **Published range, sampled because sources disagree** | Conductivity 0.08–0.14 W/(m·K); heat of evaporation 2300–2760 kJ/kg; reaction-heat scale 0–1; color activation energy 60–170 kJ/mol; first-crack temperature 175–200 °C; shell-model h 70–160 W/(m²·K); probe K 0.01–1 s⁻¹ | Ensemble members |
| **Calibrated to a published result** | Color rate k_ref, set so L* = 29.7 at first crack | Block 5 |
| **Derived from published bounds** | Upper limit on ET drop rate (keeps ET ≥ 200 °C until drop); shell-model h scale factor 1.16–1.56 | ReLU ranges, Block 1 |
| **ReLU method settings** (definitions, not physics) | Charge temperature solved to pin dry end; target dry-end time; dry end = probe BT crossing 150 °C | ReLU profile, Events |
| **Modeling assumptions** (state them in the report) | Perfect PID tracking (v0, v1); one representative bean, no batch effects; bean as a sphere of equal volume; drying rate applied per shell; no swelling; fan changes only convective h; ground color mixes in luminance | Throughout |
| **Guess** | Fan setting to air speed at the beans | Block 1, ReLU outputs |
| **Fit to a real roaster** (v2 only) | Drum heat capacity, drum-to-air and loss conductances, heater power, airflow per fan setting | Block 1, v2 |

## Limitations, open questions and sources

The largest limitation of v0 and v1 is what they leave out to stay on published numbers: drum dynamics and bean-pile effects. v2 restores the drum; the ensemble and plausibility filter keep the published ranges honest. Say this plainly in the report.

**Known limitations**

| Limitation | Effect | Mitigation |
| --- | --- | --- |
| v0 and v1: no drum or batch dynamics (perfect ET tracking, single bean) | Misses the ET dip after charge and bean-bed effects; roasters differ only through h, air speed and probe lag | v2 adds the drum and PID; until then, report only conclusions that hold across ensemble members |
| Reaction heat disputed | Curve shape near first crack | Scale factor s_r from 0 to 1 |
| Drying kinetics applied per shell | Moisture inside the bean may be wrong in v1 | Check against v0's bulk moisture; diffusion model as a later upgrade |
| No swelling | Surface area and heat transfer late in the roast are underestimated | Fixed green geometry; volume interpolation as a later upgrade |
| Color kinetics fitted on ground coffee, isothermal | Shell-by-shell color is an extrapolation | Calibrate at first crack; validate across profiles |
| One representative bean | No bean-to-bean spread in a batch | Out of scope |
| First crack temperature uncertain | Event timing shifts | Sample T_FC; run the center-temperature sensitivity check |

**Open questions for the group**

- [ ] Confirm the ReLU control set and ranges (see the ReLU section)
- [ ] How does a fan setting map to air speed at the beans? This is the one remaining guess; can we measure it on a real roaster later?
- [ ] Dry-end definition (a probe temperature threshold or a moisture threshold?) and the fixed target time t_DE*
- [ ] How many ensemble members, and how many roasts per member, fit the compute budget?
- [ ] Who owns which block, and what's the deadline for v0?

**Related work.** A browser-based, data-driven twin of a sample roaster, trained on about a dozen real roasts ([autoroaster.com](https://autoroaster.com/), discussed on [Hacker News](https://hn.svelte.dev/item/45493128)). Earlier work used neural networks to predict bean brightness from bean temperature and time ([Hernández-Pérez, Heyd & Trystram 2008](https://www.researchgate.net/publication/223235028_Prediction_of_brightness_and_surface_area_kinetics_during_coffee_roasting)). Neither is open physics, which is our angle.

**Sources**

- Schwartzberg, H. [*Batch coffee roasting; roasting energy use; reducing that use*](https://library.sweetmarias.com/wp-content/uploads/2020/08/Coffee-Roasting-Schwartzenberg.pdf). Undated; Sweet Maria's library.
- Bustos-Vanegas, J. D. et al. (2025). [Modeling and simulation of coffee bean heating during roasting: effect of heat generation](https://www.frontiersin.org/articles/10.3389/frfst.2025.1603783/full). *Frontiers in Food Science and Technology* 5. ([PDF](https://www.frontiersin.org/journals/food-science-and-technology/articles/10.3389/frfst.2025.1603783/pdf))
- Bustos Vanegas, J. D. (2015). [Modelagem das propriedades físicas e da transferência de calor e massa dos grãos de café durante a torrefação](https://locus.ufv.br/items/7cdb83b6-0d0b-476d-a8bb-af212f448761). MSc thesis, UFV.
- Al-Shemmeri, M., Fryer, P. J., Farr, R., Lopez-Quiroga, E. (2025). [Batch-scale simulation of heat and mass transfer of coffee roasting in spouted bed roasters](https://www.mdpi.com/2306-5710/11/6/162). *Beverages* 11(6), 162.
- Al-Shemmeri, M. et al. (2023). [Coffee bean particle motion in a rotating drum measured using PEPT](https://research.birmingham.ac.uk/files/185158647/1_s2.0_S0963996922013114_main.pdf). *Food Research International* 163, 112253.
- Al-Shemmeri, M. (2024). [A data driven approach to process & product simulations of coffee roasting](https://etheses.bham.ac.uk/id/eprint/15209/). EngD thesis, University of Birmingham.
- Fadai, N. et al. (2016). [A heat and mass transfer study of coffee bean roasting](https://ora.ox.ac.uk/objects/uuid:c2433f0b-fc40-4d7c-a207-5453349f6f91). *Int. J. Heat and Mass Transfer* 104.
- Fabbri, A. et al. (2011). [Numerical modeling of heat and mass transfer during coffee roasting process](https://cris.unibo.it/handle/11585/102581). *J. Food Engineering* 105.
- Bottazzi, D. et al. (2012). [A numerical approach for the analysis of the coffee roasting process](https://iris.unimore.it/handle/11380/735451). *J. Food Engineering* 112. Abstract only; whole-roaster model.
- Tsotsas, E., Kwapinska, M., Saage, G. (2007). [Modeling of contact dryers](https://www.tvt.ovgu.de/tvt_media/Downloads/Publikationen/Selected+Papers/B141_Tsotsas_Kwapinska_Saage_Drying+Technol_2007.pdf). *Drying Technology* 25(7).
- Anokye-Bempah, L. et al. (2025). [A universal color curve for roasted arabica coffee](https://www.nature.com/articles/s41598-025-06601-w.pdf). *Scientific Reports* 15, 24192.
- Azeredo, A. M. C. (2011). [Coffee roasting: color and aroma-active sulfur compounds](https://ufdcimages.uflib.ufl.edu/UF/E0/04/31/68/00001/azeredo_a.pdf). PhD dissertation, University of Florida.
- Guatemala Morales, G. M. et al. [Empirical model for color changes during coffee roasting in a multi-stage spouted bed system](https://ciatej.repositorioinstitucional.mx/jspui/bitstream/1023/288/3/Modelo%20empirico.pdf). CIATEJ.
- Faella, P., Zuliani, C. (2022). [Sustainable solar roasting of coffee beans](https://www.politesi.polimi.it/retrieve/1f839306-264f-4464-b23f-28df36e8fd40/Executive%20Summary.pdf). MSc executive summary, Politecnico di Milano.
- Alonso-Torres, B. et al. (2013). [Modeling and validation of heat and mass transfer in individual coffee beans using CFD](https://www.chimia.ch/chimia/article/view/2013_291). *CHIMIA* 67(4). Background on 3D models.

- Wang, X., Lim, L.-T. (2014). [A kinetics and modeling study of coffee roasting under isothermal conditions](https://link.springer.com/doi/10.1007/s11947-013-1159-8). *Food and Bioprocess Technology* 7, 621–632.
- [Heat and mass transfer model for a coffee roasting process](https://repository.nwu.ac.za/handle/10394/26094). North-West University thesis.

