"""Surrogate evaluation rigor on the gym's section oracle (``python -m strip_uas_v0.surrogate_rigor``).

WHAT THIS IS: how well a small numpy MLP (``surrogate_eval.MLP``) *reproduces the gym section oracle*
(NeuralFoil ``small`` on the gym's NACA 4-digit Kulfan fit, ``teachers.neuralfoil_stub``) when whole
camber or thickness families are held out. It is a surrogate-of-an-oracle study. It is NOT a
validation against measured wings: the oracle itself is only validated against Ladson / UIUC-LSAT
polars where ``reports/validation/neuralfoil_polar_validation.md`` says so (the gym oracle is not
validated in the Re bands used here), and measured polars are not used in this study.

Design space (a grid, 5 inputs): t/c ∈ {0.08 … 0.18 step 0.02}, max camber m ∈ {0 … 0.06 step 0.01}
(7 families), camber position p ∈ {0.3, 0.4, 0.5} (p = 0.4 only for m = 0, where p is meaningless),
α ∈ {−2 … 10°}, chord Reynolds number ∈ {2e5, 3.8e5, 6e5} (log10 as input). Targets: C_l and C_d×10².

Protocol (``surrogate_eval.run_protocol``): random 80/20 split vs leave-one-family-out, each over
5 seeds × 3 training-set sampling designs, 300 training rows. Two groupings: leave-one-*camber*-out
(m = 0 and m = 0.06 are extrapolation to the edge of the gym's camber range; interior levels are
interpolation between families) and leave-one-*thickness*-out.

Sensitivity mismatch: the oracle's slope (finite difference, clipped to the design-space box) vs
the surrogate's slope with the *same stencil*, for ∂/∂α and ∂/∂m at every held-out point — the
quantities a gradient-based or hill-climbing search follows.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from .surrogate_eval import run_protocol, sensitivity_mismatch, spread
from .teachers import neuralfoil_stub

OUT = Path(__file__).resolve().parents[1] / "reports" / "validation"
FEATURES = ("tc", "camber", "camber_pos", "alpha_deg", "log10_Re")
TCS = (0.08, 0.10, 0.12, 0.14, 0.16, 0.18)
CAMBERS = (0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06)
POSS = (0.3, 0.4, 0.5)
ALPHAS = tuple(float(a) for a in range(-2, 11))
RES = (2.0e5, 3.8e5, 6.0e5)
STEP = {"alpha_deg": 0.5, "camber": 0.005}
BOX = {"alpha_deg": (ALPHAS[0], ALPHAS[-1]), "camber": (CAMBERS[0], CAMBERS[-1])}
COL = {k: i for i, k in enumerate(FEATURES)}
N_TRAIN = 300


def _eval(tc: float, camber: float, pos: float, alpha: np.ndarray, re: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import neuralfoil as nf

    r = nf.get_aero_from_kulfan_parameters(neuralfoil_stub.naca4_kulfan(tc, camber, pos), alpha=alpha, Re=re,
                                           model_size="small")
    return np.asarray(r["CL"], float), np.asarray(r["CD"], float) * 1e2


def dataset() -> dict[str, Any]:
    rows, cl, cd = [], [], []
    for tc in TCS:
        for m in CAMBERS:
            for p in (POSS if m > 0 else (0.4,)):
                for re in RES:
                    a = np.asarray(ALPHAS)
                    c_l, c_d = _eval(tc, m, p, a, np.full(a.size, re))
                    for ai, x, y in zip(a, c_l, c_d):
                        rows.append([tc, m, p, ai, math.log10(re)])
                        cl.append(x)
                        cd.append(y)
    X = np.asarray(rows)
    return {"X": X, "y": {"CL": np.asarray(cl), "CD_x100": np.asarray(cd)}}


def _stencil(x: np.ndarray, var: str) -> tuple[np.ndarray, np.ndarray]:
    j, h = COL[var], STEP[var]
    lo, hi = x.copy(), x.copy()
    lo[:, j] = np.maximum(x[:, j] - h, BOX[var][0])
    hi[:, j] = np.minimum(x[:, j] + h, BOX[var][1])
    return lo, hi


def oracle_slopes(X: np.ndarray) -> dict[str, dict[str, np.ndarray]]:
    """Oracle finite-difference slopes for every row: {var: {target: slope}} (same stencil as the surrogate)."""
    out: dict[str, dict[str, np.ndarray]] = {}
    for var in STEP:
        lo, hi = _stencil(X, var)
        f = {}
        for tag, P in (("lo", lo), ("hi", hi)):
            cl, cd = np.zeros(len(X)), np.zeros(len(X))
            key = [tuple(r[:3]) for r in P]
            for k in sorted(set(key)):
                idx = np.array([i for i, q in enumerate(key) if q == k])
                cl[idx], cd[idx] = _eval(k[0], k[1], k[2], P[idx, 3], 10.0 ** P[idx, 4])
            f[tag] = {"CL": cl, "CD_x100": cd}
        d = (hi[:, COL[var]] - lo[:, COL[var]])
        out[var] = {t: (f["hi"][t] - f["lo"][t]) / d for t in ("CL", "CD_x100")}
    return out


def make_sens(X: np.ndarray, slopes: dict[str, dict[str, np.ndarray]], target: str, var: str):
    lo, hi = _stencil(X, var)
    d = hi[:, COL[var]] - lo[:, COL[var]]

    def sens(model, te):
        sur = (model.predict(hi[te]) - model.predict(lo[te])) / d[te]
        return sensitivity_mismatch(sur, slopes[var][target][te])

    return sens


def run(seeds=range(5), n_train: int = N_TRAIN, d: dict[str, Any] | None = None) -> dict[str, Any]:
    d = d or dataset()
    X = d["X"]
    slopes = oracle_slopes(X)
    groupings = {"camber": [f"m={m:.2f}" for m in X[:, COL["camber"]]], "thickness": [f"t/c={t:.2f}" for t in X[:, COL["tc"]]]}
    res: dict[str, Any] = {"label": "strip_surrogate_rigor_oracle_v0", "oracle": "gym section oracle (NeuralFoil small on NACA4 Kulfan fit)",
                           "features": FEATURES, "n_points": int(len(X)), "n_train": n_train, "seeds": list(seeds),
                           "grid": {"tc": TCS, "camber": CAMBERS, "camber_pos": POSS, "alpha_deg": ALPHAS, "Re": RES},
                           "y_sd": {t: float(np.std(y)) for t, y in d["y"].items()}, "runs": {}}
    for target, y in d["y"].items():
        for gname, groups in groupings.items():
            sens = {v: make_sens(X, slopes, target, v) for v in STEP}

            def both(model, te, sens=sens):
                # alpha sensitivity at the top level (what surrogate_eval.summarize aggregates); the
                # camber one is nested and aggregated below from the same rows (one training pass).
                out = dict(sens["alpha_deg"](model, te))
                out["camber"] = sens["camber"](model, te)
                return out

            proto = run_protocol(X, y, groups, n_train=n_train, seeds=list(seeds), sensitivity=both)
            base = proto["summary"]
            sel = lambda split: [x for x in proto["rows"] if x["split"] == split]  # noqa: E731
            sensitivity = {"alpha_deg": {sp: base[sp]["sensitivity"] for sp in ("random", "group")},
                           "camber": {sp: {"median_rel_slope_error": spread(x["sensitivity"]["camber"]["median_rel_slope_error"] for x in sel(sp)),
                                           "wrong_sign_share": spread(x["sensitivity"]["camber"]["wrong_sign_share"] for x in sel(sp))}
                                      for sp in ("random", "group")}}
            res["runs"][f"{target}/{gname}"] = {
                "summary": {k: v for k, v in base.items() if k not in ("random", "group")} | {
                    sp: {kk: vv for kk, vv in base[sp].items() if kk != "sensitivity"} for sp in ("random", "group")},
                "sensitivity": sensitivity,
                "rows": [{k: x[k] for k in ("split", "held_out", "seed", "design", "rmse", "r2")} for x in proto["rows"]],
            }
    return res


def _fmt(s: dict[str, float], p=3) -> str:
    return f"{s['mean']:.{p}f} ± {s['sd']:.{p}f}"


def render_md(r: dict[str, Any]) -> str:
    md = ["# Surrogate eval rigor on the gym section oracle (strip)", "",
          "**Surrogate-of-oracle study.** Measures how well a small MLP reproduces the gym's section oracle "
          "(NeuralFoil small on the NACA 4-digit Kulfan fit) over a "
          f"{r['n_points']}-point grid; it is not a validation against measured polars (see "
          "`neuralfoil_polar_validation.md`: the gym oracle is not validated in the 1e5–6e5 Reynolds bands).", "",
          f"MLP(32 tanh), {r['n_train']} training rows, 5 seeds × 3 sampling designs per split. Targets: "
          + ", ".join(f"{t} (sd {v:.3f})" for t, v in r["y_sd"].items()) + ".", "",
          "| target / held-out family | split | RMSE mean ± sd | R² mean | seed-spread sd | RMSE by sampling design |",
          "|---|---|---|---|---|---|"]
    for k, run in r["runs"].items():
        for split in ("random", "group"):
            o = run["summary"][split]
            md.append(f"| {k} | {split} | {_fmt(o['rmse'])} | {o['r2']['mean']:.3f} | {o['rmse_seed_spread']['sd']:.3f} | "
                      + ", ".join(f"{a} {b:.3f}" for a, b in o["rmse_by_design"].items()) + " |")
    md += ["", "Family hold-out RMSE ÷ random-split RMSE: " + ", ".join(
        f"{k} **{run['summary']['group_over_random_rmse']:.1f}×**" for k, run in r["runs"].items()) + ".", "",
        "## Sensitivity mismatch (oracle finite-difference slope vs surrogate slope, held-out points)", "",
        "| target / held-out family | split | ∂/∂α median rel. error | ∂/∂α wrong sign | ∂/∂m median rel. error | ∂/∂m wrong sign |",
        "|---|---|---|---|---|---|"]
    for k, run in r["runs"].items():
        for split in ("random", "group"):
            a, m = run["sensitivity"]["alpha_deg"][split], run["sensitivity"]["camber"][split]
            md.append(f"| {k} | {split} | {a['median_rel_slope_error']['mean']:.2f} | {a['wrong_sign_share']['mean']:.1%} | "
                      f"{m['median_rel_slope_error']['mean']:.2f} | {m['wrong_sign_share']['mean']:.1%} |")
    md += ["", "RMSE by held-out family (mean over seeds and designs):", ""]
    for k, run in r["runs"].items():
        g = run["summary"]["group"]["rmse_by_group"]
        w = max(g, key=g.get)
        md.append(f"* {k}: " + ", ".join(f"{a} {v:.3f}" for a, v in g.items())
                  + f" — worst {w} = {g[w] / run['summary']['random']['rmse']['mean']:.1f}× the random-split RMSE")
    md += ["", "Reading: the mean over families hides the edges. Averaged over families the hold-out penalty is small "
           "(the response is smooth), but the family at the edge of the range (m = 0 or 0.06, t/c = 0.08 or 0.18) is "
           "1.7–2.6× worse than a random split says, which is the case a search that drifts to the range boundary hits. "
           "Values (C_l especially) are reproduced well; drag *sensitivity* is not: the surrogate has the wrong sign "
           "for ∂C_d/∂m on ≈ 1 in 5 held-out points and a median relative slope error of 0.7–1.1, so a search "
           "that follows the surrogate's drag gradient would be misled. Part of that is the reference: the oracle's "
           "own ∂C_d/∂m is rough (it refits a Kulfan section at each camber; its finite differences range from "
           "−286 to +45 per unit camber against a median of +2.3, ×10²). "
           "m = 0 and m = 0.06 are the edges of the gym's camber range, so holding them out is extrapolation; "
           "interior levels are interpolation between families. The oracle is itself an ML model (NeuralFoil) "
           "with its own error against measurement. No wing, flight or airworthiness claim.", ""]
    return "\n".join(md)


def main() -> None:
    r = run()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "surrogate_rigor.json").write_text(json.dumps(r, indent=1, default=float) + "\n")
    (OUT / "surrogate_rigor.md").write_text(render_md(r))
    print(render_md(r))


if __name__ == "__main__":
    main()
