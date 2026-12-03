# Feasibility-first tiered reward vs legacy reward (hill-climb, trim-at-CL)

4 parents × 8 seeds × 25 steps. Final designs judged with the static-margin gate on (band 0.05–0.30 MAC, CG fixed at the parent's 10 % margin — conventions).

| reward used for search | final designs clearing all tiers | failing tiers (count) | median trimmed L/D gain (passing only) |
|---|---|---|---|
| legacy | 15/32 | stability 17 | +21.1% |
| tiered | 32/32 | none | +19.4% |
