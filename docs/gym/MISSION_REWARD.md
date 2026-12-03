# Strip-UAS-v0 multi-point mission reward (`mission_multipoint_v0`)

Module: `tools/gym/strip_uas_v0/mission.py`; enable with
`DesignSearchEnv(mission=Mission())` (default `None` keeps the single-alpha L/D reward).

Each wing is trimmed (regula falsi on the L1 oracle's alpha, inside the wing alpha band)
to `CL_req = m·g/(½ρV²S)` at each point, same mass throughout:

| Point (default) | V | Figure of merit |
|---|---|---|
| cruise | 22 m/s | L/D (range proxy, higher better) |
| climb | 16 m/s | D·V power required in level flight (excess-power proxy, lower better) |
| loiter | 13 m/s | CL^1.5/CD (propeller endurance proxy, higher better) |

`score = weighted_mean(d) + worst_case_weight·min(0, min d)`, `d` = relative improvement
vs. parent. A point is credited only when both wings trim inside the band and pass the
aero acceptance gate at the same fidelity; otherwise the env reward is −1.

Example (analytic L1 polar, 5 kg): span 2.4→3.0 m with root chord 0.25 m (higher AR, about
the same area) improves climb +8.5% and loiter +18% but loses cruise L/D −1.2%; the worst-case
term pulls the score from +0.084 (mean) to +0.071. (Numbers changed when the fallback polar
moved to the published-basis C_d0 build-up and Nita & Scholz Oswald factor.)

Limits: wing alone (no fuselage/tail/prop drag), sea-level ISA, quasi-steady, mass and
speeds are conventions, L1 wing CL lacks a finite-span lift-slope correction (trim
alphas optimistic), and the NeuralFoil path models the section as a NACA 4-digit at the
design `tc` and `camber` (camber position fixed at 0.4 c; see reports/validation/section_tc_impact.md). Not a performance prediction; not FAA / ARP6983.

## Trim-at-required-CL reward (`reward_mode="trim_cl"`, recommended)

The legacy `fixed_alpha` reward scores L/D at the wing's own `alpha_deg`, which is an action
dimension. `trim_cl` trims every wing at cruise (22 m/s, 5 kg, conventions) to
`CL_req = m g / (½ ρ V² S)` and scores the relative change in trimmed L/D versus the parent.
`claim_done` then judges improvement on that trimmed score (and records `trim_alpha_deg`,
`trim_LD`) instead of fixed-alpha L/D.

Study (`python -m strip_uas_v0.trim`, `reports/validation/trim_reward_study.md`): hill-climb from 4
parents, 25 steps, same RNG under each reward. Searching on fixed-alpha L/D gave a median **+74.6 %**
fixed-alpha L/D gain, but those wings lost **−33.7 %** trimmed cruise L/D (they grew span to ~4–5 m,
earning the area term and flying far below best-L/D CL at 5 kg). Searching on `trim_cl` gave **+19.1 %**
trimmed cruise L/D. Limits: wing-alone L1, single cruise point; without a low-speed point the
search shrinks the wing (use `mission` with a loiter point to bound stall speed).
