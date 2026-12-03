# Demo: section-oracle validation vs measured polars (validation_ladson)

Command: `python -m demos.validation_ladson` (from `tools/gym`), or `make demo-validation`.

## Live: NACA 0012, Re 6×10⁶, tripped (Ladson NASA TM-4074, 3 grit sizes, attached flow)

| oracle | points | median abs ΔC_l | median abs E_Cd | within criterion (≤ 0.05, ≤ 15 %) |
|---|---|---|---|---|
| neuralfoil_xlarge | 47 | 0.011 | 4.1 % | yes |
| gym_section | 47 | 0.051 | 2.6 % | no |
| analytic | 47 | 0.030 | 29.4 % | no |

## Committed: 453 polars by Reynolds band (attached flow)

| oracle | Re band | n | median abs ΔC_l | median abs E_Cd | validated |
|---|---|---|---|---|---|
| neuralfoil_small | 0e+00-1e+05 | 1174 | 0.080 | 16.0 % | no |
| neuralfoil_small | 1e+05-2e+05 | 1606 | 0.061 | 9.2 % | no |
| neuralfoil_small | 2e+05-6e+05 | 2947 | 0.045 | 6.4 % | yes |
| neuralfoil_small | 1e+06-2e+07 | 47 | 0.006 | 4.4 % | yes |
| neuralfoil_xlarge | 0e+00-1e+05 | 1174 | 0.078 | 13.8 % | no |
| neuralfoil_xlarge | 1e+05-2e+05 | 1606 | 0.062 | 8.5 % | no |
| neuralfoil_xlarge | 2e+05-6e+05 | 2947 | 0.047 | 7.0 % | yes |
| neuralfoil_xlarge | 1e+06-2e+07 | 47 | 0.011 | 4.1 % | yes |
| gym_section | 0e+00-1e+05 | 1156 | 0.086 | 17.6 % | no |
| gym_section | 1e+05-2e+05 | 1524 | 0.066 | 12.4 % | no |
| gym_section | 2e+05-6e+05 | 2847 | 0.061 | 9.8 % | no |
| gym_section | 1e+06-2e+07 | 47 | 0.051 | 2.6 % | no |

Operating chord Reynolds numbers at 22 m/s (ν = 1.5×10⁻⁵ m²/s convention):

| wing | tip | MAC | root |
|---|---|---|---|
| parent | 3.08e+05 | 3.78e+05 | 4.40e+05 |
| best fixed_alpha | 4.37e+05 | 4.43e+05 | 4.49e+05 |
| best trim_cl | 2.32e+05 | 3.05e+05 | 3.68e+05 |
| best trim_cl+tiered | 1.39e+05 | 2.83e+05 | 3.88e+05 |
| best random+tiered | 2.80e+05 | 3.44e+05 | 4.01e+05 |

What the numbers say:

* NACA 0012, tripped, Re 6×10⁶: NeuralFoil xlarge on the measured geometry is well inside the criterion (|ΔC_l| 0.011); the gym's section oracle is just outside on lift (|ΔC_l| 0.051 vs 0.05) with drag at 2.6 %. Same small network as `neuralfoil_small` (|ΔC_l| 0.006 on the true coordinates), so the gap is the gym's shape parameterisation (its own Kulfan fit of the NACA 4-digit section), not the network.
* The `wing_search` wings fly at chord Re ≈ 1.4e+05–4.5e+05. In the 2–6×10⁵ band NeuralFoil on true geometry meets the criterion (|ΔC_l| 0.045, |E_Cd| 6.4 %); the gym's oracle does not (|ΔC_l| 0.061, |E_Cd| 9.8 %), and no band is validated for it. Tapered tips (lowest tip here 1.4e+05) reach the 1–2×10⁵ band, which is not validated for any oracle.
* So the wing-search gains are rankings inside a NACA 4-digit design space by an oracle that is about 0.06 off in C_l on real low-Re sections. That is the envelope to quote with them; a NeuralFoil-on-true-geometry or XFOIL re-check of the final section is the next fidelity step.

![Ladson polars](ladson_polars.png)

![Re bands](re_bands.png)

Honest limits: 2-D sections only; tunnel corrections as published; low-Re drag scatter ~0.01–0.02 between tunnels; the validation criterion is a convention. Not FAA / EASA, not ARP6983 / ED-324.
