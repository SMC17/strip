# Strip-UAS-v0 demos

Three runnable end-to-end demonstrations, from `tools/gym` with the gym requirements installed
(numpy, gymnasium, matplotlib, neuralfoil; VSPAERO optional):

```bash
cd tools/gym
python -m demos.wing_search        # or: make demo-wing        (~50 s on 8 cores)
python -m demos.validation_ladson  # or: make demo-validation  (~2 s)
python -m demos.grader_release     # or: make demo-grader      (~20 s)
python -m demos                    # all three;  make test-demos checks they reproduce
```

Each writes `demos/results/<demo>/`: PNG plots, `report.md` (numbers + reading + limits),
`summary.json` (what `tests/test_demos.py` re-derives) and `evidence.jsonl` (one JSON record per
step / final / point / grade, with a provenance header). Seeds are fixed; the grader demo signs with a
**public, fixed demo key** (`demos/_common.py`) for reproducibility — never for real grading
(`signed_log.new_key()`). Key PNGs are copied to `$DEMOS_SHOWCASE_DIR/strip/` (default
`/workspace/demos-out/strip/`; set it empty to skip).

## 1. `wing_search` — trimmed cruise L/D under feasibility-first tiers

Reference wing (span 2.4 m), 5 kg at 22 m/s, 6 seeds × 25 hill-climb steps; every final judged on
trimmed cruise L/D and the full tier stack with the static-margin gate on (0.05–0.30 MAC, CG fixed at
the parent's 10 % — conventions):

| search arm | finals clearing all tiers | trimmed L/D gain (median, all) | fixed-alpha L/D gain |
|---|---|---|---|
| `fixed_alpha` (legacy) | 2/6 (stability 4) | **−42.7 %** | +196 % |
| `trim_cl` (legacy) | 1/6 (stability 5) | +16.9 % | +36 % |
| `trim_cl` + tiered | **6/6** | **+17.2 %** | +98 % |
| random + tiered | 3/6 (stability 3) | −1.8 % | −24 % |

Reading: optimising L/D at the wing's own alpha triples it while the L/D the aircraft actually gets at
cruise drops 43 % — the alpha is not the designer's to pick. Trimmed-L/D search fixes the objective;
the stability tier keeps every final wing inside the margin band at no median cost. VSPAERO
re-computes each best wing's neutral point: margins agree with the gym's planar VLM within 0.034
MAC, and the one wing that sits at the band edge (legacy `trim_cl`, 0.056 → 0.048) flips out under
VSPAERO while the tiered winner (0.20 / 0.235) stays mid-band. Limits: NeuralFoil sections on NACA
4-digit geometry, wing alone (no tail / fuselage), conventions for CG, band and sizing floors.

## 2. `validation_ladson` — where the section oracle was checked

Live: NACA 0012, Re 6×10⁶, tripped (Ladson NASA TM-4074, vendored). NeuralFoil xlarge: median
|ΔC_l| 0.011, |E_Cd| 4.1 %; the gym's section oracle: 0.051 / 2.6 % (just outside the 0.05 lift
criterion); analytic fallback: 0.030 / 29 %. Committed (453 UIUC LSAT + Ladson polars, attached flow):
at the chord Reynolds numbers the demo wings fly (1.4–4.5×10⁵), NeuralFoil on true geometry meets
the criterion in the 2–6×10⁵ band (0.045 / 6.4 %) but the gym's NACA 4-digit oracle does not (0.061 /
9.8 %), and no band is validated for it. Reading: wing-search gains are rankings inside a NACA
4-digit design space by an oracle ≈ 0.06 off in C_l on real low-Re sections — quote them with that
envelope. Limits: 2-D only; LSAT numbers are read from the committed report (the LSAT cache is not
in git); the criterion is a convention. No FAA / EASA / ARP6983 claim.

## 3. `grader_release` — why the grader replays instead of trusting the log

6 honest hill-climb solutions and 17 scripted cheats: trusting the claim record catches 5/17 (FAIL),
verifying the HMAC chain 11/17 (FAIL), the shipped replay + re-measure grader 17/17 with all honest
logs at 1 (PASS). The six that survive signature checking are re-signed with a leaked key.
