# Strip-UAS-v0 — parametric wing / UAS design-search gym

**Status:** scaffold v0 · 2026-09-10 (America/New_York)  
**Product line:** SMC17/strip (aerospace trust/evidence OS)  
**Twin:** Yard-Sea-v0 (naval hull gym) — same env / monitor / evidence / assurance patterns  
**Honesty:** not certification · not operational · not FAA AI assurance approval ·
not ARP6983 process conformance (vocabulary only, public OSINT)

## Purpose

Offline, evidence-coupled **design search** over a simple trapezoidal wing /
small-UAS planform. Every step emits a JSON evidence pack with ODD limits,
claims, a GSN stub, and a Strip assurance overlay so agents cannot silently
promote L1 ranks into cert language.

## Assurance ladder

| Gate | Module | Role |
|------|--------|------|
| L0 reject | `wing.evaluate_l0` + `monitors` | Geometric / algebraic filter |
| L1 rank | `aero_l1.estimate_aero` | NeuralFoil section (+ induced) or analytic polar |
| L1 VLM (optional) | `teachers.vspaero_l1` + `prefer_vspaero` | VSPAERO CL/CD in **reward** when CLI present |
| L2 panel | *(next)* richer OpenVSP wing | Thickness / airfoil / multi-surface — not cert |
| L3 CFD | *(later)* | Out of scope for v0 |
| L4 ops | — | Explicitly out of scope (`learning_in_ops=False`) |

Strip overlay fields of note:

- `not_certification`, `not_operational`
- `not_faa_ai_assurance_approval`, `not_arp6983_conformance`
- `vocabulary.faa_ai_assurance` / `vocabulary.arp6983` = `terms_only_public_osint`

## Action / observation

- **Action** `Box(7)` ∈ [-1, 1]: relative/additive deltas for
  `[span, chord_root, taper, sweep_deg, tc, twist_deg, alpha_deg]`
- **Observation** `Box(12)`: wing vector (7) + `[CL, CD, LD, area_norm, step_frac]`

## Teachers

Protocol matches Yard-Sea (`detect` / `run` / skip-cleanly):

| Teacher | Role |
|---------|------|
| `teachers.neuralfoil_stub` | L1 section CL/CD/CM when `pip install neuralfoil` |
| `teachers.openvsp_stub` | Geometry CLI smoke (POD) |
| `teachers.vspaero_l1` | Parametric wing VSPAEROSweep → CL/CD/CM (reward path) |
| `teachers.jsbsim_stub` | FDM integrate smoke |

## CLI

```sh
pip install -r requirements.txt
pytest -q
python -m strip_uas_v0 detect-teachers
python -m strip_uas_v0 run-search --parents 5 --steps 40 --out out/gallery
python -m strip_uas_v0 run-search --vspaero --parents 2 --steps 3 --out out/gallery_vspaero
```

## Non-goals

Dual sea+air coupled vehicle · CREATE binaries · cert artifacts · learning in ops ·
claiming FAA Part 23/25/107 approval or ARP6983 ML assurance cases.

## Battery-volume floor (L0)

`structure.volume_check` adds an internal-volume floor to L0: the wing must house a battery of
`ceil(0.30 × 5 kg / 48.5 g) = 31` Panasonic NCR18650B cells (datasheet maxima 48.5 g, Ø18.5 × 65.3 mm,
each cell taking its bounding box) in a bay between 0.15c and 0.60c over the inboard 80 % of the span;
a station only counts where the bay height (spar-depth efficiency × NACA 4-digit thickness at the bay
ends) is at least one cell diameter. Battery mass fraction, bay limits and packing are **conventions**,
not a structural or certification check. On a 4096-point Sobol sample the floor removes 4.4 % of
spar-feasible wings (small, thin wings; `reports/validation/volume_floor_impact.md`). The L0 metric
`tc_required_volume` and violation `wing_volume_below_battery_floor` are recorded in evidence.
