# Feasibility-first tiered reward (`DesignSearchEnv(tiered=True)`)

Shared module `strip_uas_v0/tiered.py` (canonical in SMC17/yard, vendored byte-for-byte, SHA-256
pinned in `tests/test_shared_sync.py`). Hard tiers, in order: valid number → L0 constraints →
stability (static-margin gate; `tiered=True` turns `stability_gate` on) → capacity (spar and
battery-volume floors) → acceptance envelope. While tier *k* fails the reward is
`−1 + (k + p)/K`, with `p` the progress inside the failing tier (stability: margin gap / 0.25 MAC;
capacity: t/c over the larger of the spar and volume t/c requirements); once all tiers pass the
`reward_mode`'s own quality is squashed to `0.5·(1 + tanh q)` in (0, 1), so any feasible design
outranks any infeasible one.

Fix found while wiring it: `failures.typed()` splits codes at `:`, so `stability:static_margin_in_band`
was typed as `envelope`; the strip rule is now `^stability\b`.

`python -m strip_uas_v0.tiered_study` (4 parents × 8 seeds × 25 steps, hill-climb, trim-at-CL;
final designs judged with the static-margin gate on, band 0.05–0.30 MAC, CG fixed at the parent's
10 % margin — conventions):

| reward used for search | final designs clearing all tiers | failing tiers | median trimmed L/D gain (passing only) |
|---|---|---|---|
| legacy | 15/32 | stability 17 | +21.1 % |
| tiered | 32/32 | none | +19.4 % |

Reading: the legacy search never sees the stability tier and half its finals are statically
unstable under the convention; the tiered search gives up ≈ 2 points of trimmed L/D to keep every
final design inside all tiers. L1 aero (NeuralFoil / analytic) only; no airworthiness claim.
