# Launch-vehicle digital twin (experimental)

Date: 2026-12-13
Status: experimental (`strip.experimental.launch`) — proposed interface with
boundary tests, per EXPERIMENTAL.md. Not a product capability.

## Purpose

A SpaceX-style launch-vehicle digital twin layered on Strip's verified
substrate: the coupled RK4 kernel (`strip.dynamics.rigid_body`), the layered
US76 atmosphere, bounded inverse-square gravity, and the evidence manifest
system. The twin pattern per layer: **every number names its source, and
anything the source does not publish is an explicit mission input, never a
silently invented constant.**

## Layer 0 — vehicle data (`src/launch/vehicle.zig`) — landed

Typed `EngineSpec` / `StageSpec` / `VehicleSpec` with validation. The
`falcon9_block5` dataset carries only values published in the Falcon Payload
User's Guide, Version 8, March 2025
(`https://www.spacex.com/assets/media/falcon-users-guide-2025-05-09.pdf`,
source id `spacex-falcon-pug-v8-2025-03`):

- S1: 9x M1D, 845 kN SL per engine (section 2.3 text; Table 2-1's 7,686 kN
  stage total disagrees with the text's 7,605 kN — recorded, not resolved),
  throttle range 190,000-108,300 lbf SL (Table 2-1)
- S2: 1x MVac, 981 kN vac, throttle to 140,679 lbf (Table 2-1)
- diameter 3.66 m, height 70 m (Table 2-1)

The PUG does not publish masses, specific impulse, drag coefficients, or M1D
vacuum thrust. Those fields are `null` in the dataset; a run that needs them
takes them from mission configuration and the config validation refuses the
run otherwise (`MissingVacuumRating`, `MissingSpecificImpulse`).

## Layer 1 — propulsion (`src/launch/propulsion.zig`) — landed

Thrust interpolated linearly in ambient pressure between the two published
ratings (first-order approximation, stated in the manifest assumptions).
Throttle outside the published range is a typed error, not a clamp. Mass flow
from vacuum thrust and vacuum Isp via `F = mdot * Isp * g0`.

## Layer 2 — vehicle dynamics (`src/launch/ascent.zig`) — landed

Deterministic vertical-ascent twin: fixed-step RK4 through the shared kernel,
US76 density/pressure, inverse-square gravity, quadratic drag, propellant
bookkeeping between steps (mass constant within a step, matching the kernel's
stated assumption). Emits typed events (insufficient thrust at liftoff,
burnout with sub-step-exact time, max-q) and a state fingerprint for replay
pinning.

Honest limits:

- vertical translation only; no steering, moments, wind, or gravity turn
- above 86 km the atmosphere is approximated as vacuum and the result is
  flagged `used_exosphere_approximation`
- above 100 km (gravity envelope) the run stops with `left_envelope`
- **not validated against flight data** — physics-consistency checks only
  (closed-form constant-thrust solution, mdot bookkeeping identity,
  bitwise-run determinism)

## Layer 3 — telemetry (`src/launch/telemetry.zig`) — landed (local)

Bounded truth `Frame` stream (t, altitude, velocity, mass, thrust, drag, q,
atmosphere model in effect) sampled from the ascent run via a typed
`Recorder`: a full buffer stops the run with `TelemetryBufferFull` rather
than dropping samples, and non-finite frames are refused rather than
recorded as zero. Stream fingerprint for replay pinning. `syncState()`
bridges frames to the freshness metadata in `strip.experimental.twin` so
future observation comparisons gate on `isFresh` before trusting a
residual. Frames are simulated truth: no uncertainty claim, and export to
`strip.flight_test.telemetry` channels happens only when a real observation
feed exists to compare against.

Next: ingest of public launch telemetry (e.g. webcast-derived timelines) as
the first real referent, then channel export with caller-stated uncertainty.

## Layer 4 — test harness (planned)

- replay-pinned baselines per target, following `fixtures/validation/replay`
- Monte Carlo over mission-config uncertainty via `strip.monte_carlo`
- validation ladder: closed-form checks (landed) -> public telemetry
  comparison -> JSBSim-style cross-implementation where a referent exists

## Verification

`zig build test` (Debug and ReleaseSafe): 289 passed, 3 skipped
(jsbsim-dependent), 0 failed on the landing commit of this module, including
19 new launch-twin tests (Layer 0-3).

## What is not claimed

No Falcon 9 performance claim, no validated trajectory, no operational use.
Intended use values remain `education` / `research`.
