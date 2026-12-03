# Typed failures and validity vs quality (`failures.py`, `failures_strip.py`)

Every step and claim evidence pack carries `failures`: typed failures (`mesh`, `divergence`,
`nonfinite`, `timeout`, `oracle_unavailable`, `constraint`, `stability`, `capacity`, `envelope`,
`fidelity_mismatch`, `claim`). Monitor rejections are typed by their L0 violation (spar-depth and
battery-volume floors → `capacity`, band violations → `constraint`), acceptance-gate failures by
check name (`stability:*` → `stability`, attached-band / Re / CD plausibility → `envelope`), trim
failures in `trim_cl` / `mission` modes → `envelope`, and teacher skips by reason
(`failures_strip.classify_teacher` for VSPAERO / OpenVSP / JSBSim results).

`python -m strip_uas_v0.validity_report` → `reports/validation/validity_quality.md`
(4 parents × 2 seeds × 20 steps):

| policy / reward | evaluations | validity rate (95 % CI) | failures by type | quality median | quality best |
|---|---|---|---|---|---|
| random / fixed_alpha | 160 | 97.5 % (93.7–99.0 %) | capacity 4 | +1.7 % | +109.6 % |
| hillclimb / fixed_alpha | 160 | 100 % (97.7–100 %) | none | +49.0 % | +181.4 % |
| random / trim_cl | 160 | 97.5 % (93.7–99.0 %) | capacity 4 | −1.5 % | +12.8 % |
| hillclimb / trim_cl | 160 | 100 % (97.7–100 %) | none | +15.9 % | +22.1 % |

Quality is relative fixed-alpha L/D (fixed_alpha) or relative trimmed cruise L/D (trim_cl); the two
are different figures of merit (the fixed-alpha numbers are inflated by flying at a chosen alpha;
see MISSION_REWARD.md). `failures.py` is vendored byte-for-byte from SMC17/yard (`tests/test_shared_sync.py`).
