# Validity vs quality (typed failures)

4 parents × 2 seeds × 20 steps per policy and reward mode. Validity = the step produced a finite, accepted, in-envelope number with no typed failure. Quality over valid steps only.

| policy / reward | evaluations | validity rate (95 % CI) | failures by type | quality median | quality best |
|---|---|---|---|---|---|
| random/fixed_alpha | 160 | 97.5% (93.7%–99.0%) | capacity 4 | +1.7% | +109.6% |
| hillclimb/fixed_alpha | 160 | 100.0% (97.7%–100.0%) | none | +49.0% | +181.4% |
| random/trim_cl | 160 | 97.5% (93.7%–99.0%) | capacity 4 | -1.5% | +12.8% |
| hillclimb/trim_cl | 160 | 100.0% (97.7%–100.0%) | none | +15.9% | +22.1% |

Quality columns are not comparable across reward modes (different figures of merit).
