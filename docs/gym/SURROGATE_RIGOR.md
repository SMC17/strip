# Surrogate evaluation rigor on the gym section oracle (strip)

Shared module `strip_uas_v0/surrogate_eval.py` (canonical in SMC17/yard, vendored byte-for-byte,
SHA-256 pinned) + `strip_uas_v0/surrogate_rigor.py`. `python -m strip_uas_v0.surrogate_rigor`
(≈ 3 min) → `reports/validation/surrogate_rigor.{json,md}`.

**This is a surrogate-of-oracle study, not a validation.** It measures how well a small MLP reproduces
the gym's section oracle (NeuralFoil small on the NACA 4-digit Kulfan fit) on a 4446-point grid
(t/c × camber × camber position × α × Re). The oracle's own agreement with measured polars is a
separate matter (`neuralfoil_polar_validation.md`; not validated in the 1e5–6e5 bands). Yard's #54 is
the measured-data counterpart.

Protocol: random 80/20 vs leave-one-family-out (7 camber families; 6 thickness families), 5 seeds ×
3 sampling designs, 300 training rows; sensitivity mismatch of ∂/∂α and ∂/∂camber against the
oracle's own finite differences on held-out points.

| target / family | random RMSE | family hold-out RMSE (mean) | worst family | ∂/∂m wrong sign (hold-out) |
|---|---|---|---|---|
| C_l / camber | 0.017 ± 0.002 | 0.021 ± 0.008 | m = 0: 1.9× random | 0.0 % |
| C_l / thickness | 0.017 | 0.019 | t/c = 0.08: 1.7× | 0.0 % |
| C_d×10² / camber | 0.186 ± 0.053 | 0.192 ± 0.128 | m = 0: 2.4× | 23.3 % |
| C_d×10² / thickness | 0.186 | 0.186 ± 0.154 | t/c = 0.08: 2.6× | 20.7 % |

Honest reading: on this smooth grid the *average* family hold-out penalty is small (1.0–1.2×), so the
yard result (2.8×) does not transfer; the edge families are 1.7–2.6× worse, and that is where a
search drifting to the range boundary lives. Drag sensitivity is not reproduced (median relative
slope error 0.7–1.1 for ∂C_d/∂m, wrong sign ≈ 1 in 5), partly because the oracle's own camber
derivative is rough (it refits a Kulfan section per camber). Sampling design moves C_d RMSE by up to
0.07 (maximin 0.150 vs random 0.219, random split).

## Measured-polar version (UIUC LSAT)

The study above fits the gym's own oracle. `strip_uas_v0/surrogate_rigor_measured.py` runs the same
protocol against **measured wind-tunnel polars** (UIUC LSAT vol 1–6, fetched with
`python data/fetch/fetch_strip_data.py` into the git-ignored `data/cache/`; GPL data are never
committed, only derived statistics in `reports/validation/surrogate_rigor_measured.{md,json}`).

    python data/fetch/fetch_strip_data.py
    cd tools/gym && python -m strip_uas_v0.surrogate_rigor_measured     # ≈ 12 min on 6 cores

Rows: 4225 attached-flow points, 320 clean/untripped/flap-0 polars, 64 airfoils, 28 designer families,
chord Re 1e5–5.5e5. Inputs t/c, camber, α, log₁₀Re (measured from the shipped / nominal ADS
coordinates; camber position dropped — ill-defined at camber ≈ 0). Held-out unit: one airfoil
(variants "E387 (A)…(E)" are one group) or one designer family (SD, SG, E, S, FX, …). Sensitivity
reference: measured ∂/∂α secants between neighbouring points of a held-out polar (3721 pairs).

| target | random split | leave-one-airfoil-out | leave-one-family-out | untrained references |
|---|---|---|---|---|
| C_l RMSE (400 rows) | 0.069 | 0.083 (1.20×) | 0.104 (1.50×) | mean 0.54; gym oracle 0.094; NeuralFoil-small on true coords 0.070 |
| C_d×10² RMSE (400 rows) | 1.12 | 1.27 (1.13×) | 1.52 (1.36×) | mean 1.41; gym oracle 0.90; NeuralFoil-small 0.75 |
| C_d×10² RMSE (1500 rows, 3 seeds) | 0.70 | 0.90 (1.30×) | — | same |

Honest reading:

* C_l: a 32-unit MLP on four geometry/flow inputs reproduces measured lift to ≈ 0.08 on an unseen
  airfoil — comparable to the untrained gym oracle (0.094) — and the held-out penalty is modest
  (1.2×). Designer-family hold-out is 1.5×, and the worst groups (FX 63-137, M06-13-128, ESA: high-camber
  or aft-loaded sections, RMSE 0.2–0.4) are where a search drifting to the range edge lives.
  Lift-curve slope is right (0 % wrong sign, median relative error 0.12–0.15).
* C_d: at the gym's 300–400-row scale the surrogate is **barely better than predicting the mean**
  (1.27 vs sd 1.41; R² < 0 on held-out airfoils). More data helps a lot (random split 1.05 → 0.63 from
  400 → 3000 rows; hold-out 1.27 → 0.90 at 1500), so it is data-limited, but even then the untrained
  NeuralFoil (0.75) beats it on unseen airfoils. Drag slopes are wrong-signed for 20–31 % of
  held-out pairs (the measured reference is a secant of noisy points, so some of that is noise).
* Seed spread is small (C_l 0.002–0.005, C_d 0.05–0.10) next to the hold-out penalty, so the
  random-vs-hold-out gap is not a seed artifact. Sampling design matters for C_d (400 rows:
  maximin 0.94, random 1.05, sobol_nearest 1.36 on the random split).
* Limits: only t/c and camber describe shape, so distinct airfoils with equal t/c and camber are
  indistinguishable (irreducible error); tunnels scatter in C_d by 0.01–0.02; section data, not 3-D
  wings; not a validation of the gym oracle (see `neuralfoil_polar_validation.md`). Group RMSE is the
  unweighted mean over held-out groups; "± sd" is over splits.
