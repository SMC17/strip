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
