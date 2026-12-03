# Surrogate eval rigor on the gym section oracle (strip)

**Surrogate-of-oracle study.** Measures how well a small MLP reproduces the gym's section oracle (NeuralFoil small on the NACA 4-digit Kulfan fit) over a 4446-point grid; it is not a validation against measured polars (see `neuralfoil_polar_validation.md`: the gym oracle is not validated in the 1e5–6e5 Reynolds bands).

MLP(32 tanh), 300 training rows, 5 seeds × 3 sampling designs per split. Targets: CL (sd 0.417), CD_x100 (sd 0.581).

| target / held-out family | split | RMSE mean ± sd | R² mean | seed-spread sd | RMSE by sampling design |
|---|---|---|---|---|---|
| CL/camber | random | 0.017 ± 0.002 | 0.998 | 0.001 | maximin 0.016, random 0.019, sobol_nearest 0.018 |
| CL/camber | group | 0.021 ± 0.008 | 0.997 | 0.001 | maximin 0.019, random 0.022, sobol_nearest 0.022 |
| CL/thickness | random | 0.017 ± 0.002 | 0.998 | 0.001 | maximin 0.016, random 0.019, sobol_nearest 0.018 |
| CL/thickness | group | 0.019 ± 0.006 | 0.998 | 0.001 | maximin 0.017, random 0.020, sobol_nearest 0.020 |
| CD_x100/camber | random | 0.186 ± 0.053 | 0.897 | 0.009 | maximin 0.150, random 0.219, sobol_nearest 0.189 |
| CD_x100/camber | group | 0.192 ± 0.128 | 0.897 | 0.015 | maximin 0.174, random 0.205, sobol_nearest 0.199 |
| CD_x100/thickness | random | 0.186 ± 0.053 | 0.897 | 0.009 | maximin 0.150, random 0.219, sobol_nearest 0.189 |
| CD_x100/thickness | group | 0.186 ± 0.154 | 0.877 | 0.023 | maximin 0.184, random 0.197, sobol_nearest 0.178 |

Family hold-out RMSE ÷ random-split RMSE: CL/camber **1.2×**, CL/thickness **1.1×**, CD_x100/camber **1.0×**, CD_x100/thickness **1.0×**.

## Sensitivity mismatch (oracle finite-difference slope vs surrogate slope, held-out points)

| target / held-out family | split | ∂/∂α median rel. error | ∂/∂α wrong sign | ∂/∂m median rel. error | ∂/∂m wrong sign |
|---|---|---|---|---|---|
| CL/camber | random | 0.06 | 0.4% | 0.10 | 0.0% |
| CL/camber | group | 0.06 | 0.5% | 0.12 | 0.0% |
| CL/thickness | random | 0.06 | 0.4% | 0.10 | 0.0% |
| CL/thickness | group | 0.06 | 0.3% | 0.10 | 0.0% |
| CD_x100/camber | random | 0.30 | 7.1% | 0.71 | 19.2% |
| CD_x100/camber | group | 0.35 | 8.4% | 1.13 | 23.3% |
| CD_x100/thickness | random | 0.30 | 7.1% | 0.71 | 19.2% |
| CD_x100/thickness | group | 0.39 | 9.5% | 0.84 | 20.7% |

RMSE by held-out family (mean over seeds and designs):

* CL/camber: m=0.00 0.034, m=0.01 0.021, m=0.02 0.018, m=0.03 0.014, m=0.04 0.013, m=0.05 0.016, m=0.06 0.028 — worst m=0.00 = 1.9× the random-split RMSE
* CL/thickness: t/c=0.08 0.029, t/c=0.10 0.019, t/c=0.12 0.015, t/c=0.14 0.013, t/c=0.16 0.014, t/c=0.18 0.023 — worst t/c=0.08 = 1.7× the random-split RMSE
* CD_x100/camber: m=0.00 0.449, m=0.01 0.260, m=0.02 0.160, m=0.03 0.102, m=0.04 0.096, m=0.05 0.105, m=0.06 0.174 — worst m=0.00 = 2.4× the random-split RMSE
* CD_x100/thickness: t/c=0.08 0.485, t/c=0.10 0.230, t/c=0.12 0.112, t/c=0.14 0.096, t/c=0.16 0.076, t/c=0.18 0.120 — worst t/c=0.08 = 2.6× the random-split RMSE

Reading: the mean over families hides the edges. Averaged over families the hold-out penalty is small (the response is smooth), but the family at the edge of the range (m = 0 or 0.06, t/c = 0.08 or 0.18) is 1.7–2.6× worse than a random split says, which is the case a search that drifts to the range boundary hits. Values (C_l especially) are reproduced well; drag *sensitivity* is not: the surrogate has the wrong sign for ∂C_d/∂m on ≈ 1 in 5 held-out points and a median relative slope error of 0.7–1.1, so a search that follows the surrogate's drag gradient would be misled. Part of that is the reference: the oracle's own ∂C_d/∂m is rough (it refits a Kulfan section at each camber; its finite differences range from −286 to +45 per unit camber against a median of +2.3, ×10²). m = 0 and m = 0.06 are the edges of the gym's camber range, so holding them out is extrapolation; interior levels are interpolation between families. The oracle is itself an ML model (NeuralFoil) with its own error against measurement. No wing, flight or airworthiness claim.
