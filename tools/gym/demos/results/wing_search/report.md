# Demo: wing search for trimmed cruise L/D (wing_search)

Command: `python -m demos.wing_search` (from `tools/gym`), or `make demo-wing`.

Parent: span 2.4 m, root chord 0.3 m, taper 0.7, sweep 5.0°, t/c 0.12; mission 5 kg at 22 m/s (MAC Reynolds ≈ 3.8e+05). 6 seeds × 25 steps.

| arm | finals clearing all tiers | failing tiers | trimmed L/D gain, median (all) | … (passing only) | fixed-alpha L/D gain, median |
|---|---|---|---|---|---|
| fixed_alpha | 2/6 | stability 4 | -42.7% | -45.8% | +196.1% |
| trim_cl | 1/6 | stability 5 | +16.9% | +17.3% | +36.1% |
| trim_cl+tiered | 6/6 | none | +17.2% | +17.2% | +98.4% |
| random+tiered | 3/6 | stability 3 | -1.8% | -3.8% | -24.4% |

Static margin of each arm's best wing, VLM (the gym's gate) vs VSPAERO (second opinion), CG fixed at the parent's 10 % margin:

| wing | VLM static margin | VSPAERO static margin |
|---|---|---|
| parent | 0.100 | 0.087 |
| fixed_alpha | 0.194 | 0.178 |
| trim_cl | 0.056 | 0.048 |
| trim_cl+tiered | 0.201 | 0.235 |
| random+tiered | 0.083 | 0.071 |

What the numbers say:

* Searching on fixed-alpha L/D raises it +196% but trimmed cruise L/D moves -43%: much of that gain is the alpha itself, which the aircraft does not get to choose at cruise. Searching on trimmed L/D fixes the objective.
* Without the stability tier 5/6 trim-searched finals fail a hard tier (stability 5); tiered: 6/6 clear all tiers at +17.2% median trimmed L/D.
* VSPAERO (independent vortex-lattice model) and the gym's planar VLM agree on the static margin within 0.034 MAC on these 5 wings (band width 0.25). In-band verdict flips under VSPAERO: trim_cl — a wing that sits within a few hundredths of the band edge is not robustly stable under model change; the tiered winner sits mid-band. Both models are inviscid and wing-only.

![progress](progress.png)

![tradeoff](tradeoff.png)

![planform](planform.png)

Honest limits: L1 section aero (NeuralFoil) on NACA 4-digit sections, wing alone (no tail, fuselage or propulsion), CG and margin band are conventions, battery / spar floors are sizing conventions; see `validation_ladson` for where the section oracle was checked against measured polars. No FAA / airworthiness claim.
