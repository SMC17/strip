"""Surrogate evaluation rigor on MEASURED polars (``python -m strip_uas_v0.surrogate_rigor_measured``).

Counterpart of ``surrogate_rigor`` (which fits the gym oracle) and of yard's #54 (measured tank data):
here the MLP is trained on and scored against **measured wind-tunnel polars** from UIUC LSAT
(volumes 1–6; fetched with ``data/fetch/fetch_strip_data.py`` into the git-ignored ``data/cache/``;
the data are GPL-licensed and are never committed — only derived statistics are).

Rows: attached-flow points (α ≤ α(C_l,max) of the polar) of clean, untripped, undeflected-flap polars
at chord Re 1e5–5.5e5 (the band the demo wings fly in). Inputs: t/c, max camber/c (both measured
from the airfoil coordinates the polar ships with / nominal ADS coordinates for vol 4–6), α, log10 Re.
Camber *position* is left out: it is ill-defined from coordinates when camber ≈ 0. Targets: C_l and
C_d×10². Because only t/c and camber describe the shape, two different airfoils with equal t/c and
camber are indistinguishable to the surrogate — that is the same limitation as the gym's NACA 4-digit
parameterisation, and part of the family-holdout error.

Protocol (``surrogate_eval.run_protocol``): random 80/20 split vs leave-one-family-out, 5 seeds × 3
training-set sampling designs. Two groupings: leave-one-*airfoil*-out (variants of one airfoil, e.g.
"E387 (A)…(E)", are one group) and leave-one-*designer-family*-out (SD, SG, E, S, FX, …).
Sensitivity mismatch: measured secant slope ∂/∂α between neighbouring points of a held-out polar
(0.8–3.5° apart; a noisy reference) vs the surrogate's slope at the midpoint.

Baselines on the same rows: the gym section oracle (NeuralFoil small on the gym's NACA 4-digit fit)
and NeuralFoil small on the true coordinates — neither trained on these data — plus the mean
predictor (RMSE = sd). Wind-tunnel scatter at these Re is of order 0.01–0.02 in C_d, so RMSE far
below that is not meaningful.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np

from . import validation as V
from .surrogate_eval import run_protocol, sensitivity_mismatch, spread

OUT = Path(__file__).resolve().parents[1] / "reports" / "validation"
FEATURES = ("tc", "camber", "alpha_deg", "log10_Re")
RE_BAND = (1.0e5, 5.5e5)
N_TRAIN = 400
SLOPE_DALPHA = (0.8, 3.5)


def family_of(name: str) -> tuple[str, str]:
    """(airfoil, designer family) from a LSAT airfoil name; variants '(A)'… and flap suffixes merge."""
    base = re.sub(r"\s*\([A-Z]\)\s*$", "", name).strip()
    base = re.sub(r"\s+MOD$", "", base)
    base = re.sub(r"-(20|30)$", "", base)
    key = base.replace(" ", "").upper()
    m = re.match(r"[A-Z]+", key)
    fam = m.group(0) if m else key
    if key.startswith("M06"):
        fam = "M"
    return key, fam


def clean_polar(p: V.Polar) -> bool:
    c = str(p.meta.get("comment", "")).lower()
    if "trip" in c or p.tripped:
        return False
    if "flap" in c:
        nums = [float(x) for x in re.findall(r"flap\s*=\s*(-?[\d.]+)", c)]
        if not nums or any(abs(x) > 1e-9 for x in nums):
            return False
    return True


def dataset(polars=None) -> dict[str, Any]:
    """Rows from the (git-ignored) LSAT cache. Raises if the cache is absent."""
    if polars is None:
        if not V.lsat_available():
            raise FileNotFoundError("UIUC LSAT cache missing: python data/fetch/fetch_strip_data.py")
        polars = V.load_lsat()
    X, y_cl, y_cd, air, fam, pid = [], [], [], [], [], []
    for k, p in enumerate(polars):
        if not clean_polar(p) or not (RE_BAND[0] <= p.Re <= RE_BAND[1]) or p.coords is None:
            continue
        tc, cm = V._geom(p)
        a, f = family_of(p.airfoil)
        m = p.attached_mask & np.isfinite(p.cl) & np.isfinite(p.cd) & (p.cd > 0)
        for al, cl, cd in zip(p.alpha[m], p.cl[m], p.cd[m]):
            X.append([tc, cm, al, math.log10(p.Re)])
            y_cl.append(cl)
            y_cd.append(cd * 100.0)
            air.append(a)
            fam.append(f)
            pid.append(k)
    return {"X": np.asarray(X), "y": {"CL": np.asarray(y_cl), "CD_x100": np.asarray(y_cd)},
            "airfoil": air, "family": fam, "polar": np.asarray(pid)}


def slope_pairs(d: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Row-index pairs (a, b) of neighbouring points of one polar, α spacing within SLOPE_DALPHA."""
    X, pid = d["X"], d["polar"]
    ia, ib = [], []
    for k in sorted(set(pid.tolist())):
        r = np.where(pid == k)[0]
        r = r[np.argsort(X[r, 2])]
        for a, b in zip(r, r[1:]):
            if SLOPE_DALPHA[0] <= X[b, 2] - X[a, 2] <= SLOPE_DALPHA[1]:
                ia.append(a)
                ib.append(b)
    return np.asarray(ia, int), np.asarray(ib, int)


def make_sens(d: dict[str, Any], target: str):
    X, y = d["X"], d["y"][target]
    ia, ib = slope_pairs(d)
    ref_all = (y[ib] - y[ia]) / (X[ib, 2] - X[ia, 2])
    mid_all = 0.5 * (X[ia] + X[ib])

    def sens(model, te):
        keep = np.isin(ia, te) & np.isin(ib, te)
        if not keep.any():
            return {"n": 0, "median_rel_slope_error": math.nan, "wrong_sign_share": math.nan}
        mid, ref = mid_all[keep], ref_all[keep]
        up, dn = mid.copy(), mid.copy()
        up[:, 2] += 0.5
        dn[:, 2] -= 0.5
        return sensitivity_mismatch((model.predict(up) - model.predict(dn)) / 1.0, ref)

    return sens, int(len(ia))


def baselines(polars=None) -> dict[str, Any]:
    """RMSE of untrained references on exactly the rows ``dataset`` uses."""
    polars = polars or V.load_lsat()
    out: dict[str, dict[str, list[float]]] = {o: {"CL": [], "CD_x100": []} for o in ("gym_section", "neuralfoil_small")}
    ref: dict[str, list[float]] = {"CL": [], "CD_x100": []}
    for p in polars:
        if not clean_polar(p) or not (RE_BAND[0] <= p.Re <= RE_BAND[1]) or p.coords is None:
            continue
        m = p.attached_mask & np.isfinite(p.cl) & np.isfinite(p.cd) & (p.cd > 0)
        pr = {o: V.predict(p, o) for o in out}
        if any(v is None for v in pr.values()):
            continue  # gym oracle declines cambers above its range; compare like for like
        ref["CL"] += list(p.cl[m])
        ref["CD_x100"] += list(p.cd[m] * 100)
        for o, v in pr.items():
            out[o]["CL"] += list(v["cl"][m])
            out[o]["CD_x100"] += list(v["cd"][m] * 100)
    res = {"n_points": len(ref["CL"])}
    for o, v in out.items():
        res[o] = {t: float(np.sqrt(np.mean((np.asarray(v[t]) - np.asarray(ref[t])) ** 2))) for t in ref}
    res["mean_predictor"] = {t: float(np.std(ref[t])) for t in ref}
    return res


def capacity_probe(seeds=(0, 1, 2), n_trains=(400, 1500, 3000), hiddens=(32, 64)) -> dict[str, Any]:
    """Random 80/20 split, random-design training rows: is the error data-limited or feature-limited?"""
    from .surrogate_eval import MLP, metrics, random_split, subsample

    d = dataset()
    out: dict[str, Any] = {}
    for t, y in d["y"].items():
        for h in hiddens:
            for n in n_trains:
                r = []
                for sd in seeds:
                    tr, te = random_split(len(y), 0.2, sd)
                    idx = subsample(d["X"], tr, n, "random", sd)
                    m = MLP(hidden=h, seed=sd).fit(d["X"][idx], y[idx])
                    r.append(metrics(y[te], m.predict(d["X"][te]))["rmse"])
                out[f"{t}/hidden{h}/n{n}"] = spread(r)
    return out


def _job(args: tuple[str, str, list[int], int, tuple[str, ...]]) -> tuple[str, dict[str, Any]]:
    target, gname, seeds, n_train, designs = args
    d = dataset()
    sens, n_pairs = make_sens(d, target)
    proto = run_protocol(d["X"], d["y"][target], d["airfoil" if gname == "airfoil" else "family"], n_train=n_train,
                         seeds=seeds, designs=designs, sensitivity=sens)
    s = proto["summary"]
    return f"{target}/{gname}/n{n_train}", {
        "summary": {k: v for k, v in s.items() if k not in ("random", "group")} | {
            sp: {kk: vv for kk, vv in s[sp].items() if kk != "sensitivity"} for sp in ("random", "group")},
        "sensitivity": {sp: s[sp]["sensitivity"] for sp in ("random", "group")},
        "n_slope_pairs_total": n_pairs}


BIG_TRAIN = 1500


def run(seeds=range(5), n_train: int = N_TRAIN, processes: int = 6, big_seeds=(0, 1, 2)) -> dict[str, Any]:
    import multiprocessing as mp

    d = dataset()
    from .surrogate_eval import SAMPLING_DESIGNS

    jobs = [(t, g, list(seeds), n_train, tuple(SAMPLING_DESIGNS)) for t in d["y"] for g in ("airfoil", "family")]
    # a bigger training set (random design, 3 seeds): the 400-row numbers are data-limited (capacity probe)
    jobs += [(t, "airfoil", list(big_seeds), BIG_TRAIN, ("random",)) for t in d["y"]]
    with mp.get_context("fork").Pool(min(processes, len(jobs))) as pool:
        runs = dict(pool.map(_job, jobs, chunksize=1))
    fam_n = {f: int(sum(1 for x in d["family"] if x == f)) for f in sorted(set(d["family"]))}
    return {"label": "strip_surrogate_rigor_measured_v0", "data": "UIUC LSAT vol 1-6 (measured, git-ignored cache; GPL, not committed)",
            "filter": "attached flow, clean / untripped / flap 0, Re 1e5-5.5e5", "features": FEATURES,
            "n_points": int(len(d["X"])), "n_polars": int(len(set(d["polar"].tolist()))),
            "n_airfoils": len(set(d["airfoil"])), "n_families": len(set(d["family"])), "family_points": fam_n,
            "n_train": n_train, "big_train": BIG_TRAIN, "big_seeds": list(big_seeds), "seeds": list(seeds),
            "y_sd": {t: float(np.std(y)) for t, y in d["y"].items()},
            "baselines": baselines(), "capacity_probe": capacity_probe(), "runs": runs}


def _f(s: dict[str, float], p: int = 3) -> str:
    return f"{s['mean']:.{p}f} ± {s['sd']:.{p}f}"


def render_md(r: dict[str, Any]) -> str:
    b = r["baselines"]
    md = ["# Surrogate eval rigor on measured polars (strip, UIUC LSAT)", "",
          f"**Measured data.** {r['n_points']} attached-flow points from {r['n_polars']} clean polars, {r['n_airfoils']} airfoils, "
          f"{r['n_families']} designer families, chord Re 1e5–5.5e5 (UIUC LSAT vol 1–6, fetched at use time, GPL, not committed; "
          "only derived statistics are). Inputs t/c, camber, α, log₁₀Re; targets C_l and C_d×10². "
          f"MLP(32 tanh), {r['n_train']} training rows, 5 seeds × 3 sampling designs.", "",
          "| target / held-out | split | RMSE mean ± sd (sd over splits: seeds, or held-out groups) | R² mean (per split, then averaged) | seed-spread sd | RMSE by sampling design |", "|---|---|---|---|---|---|"]
    for k, run in r["runs"].items():
        for split in ("random", "group"):
            o = run["summary"][split]
            md.append(f"| {k} | {split} | {_f(o['rmse'])} | {o['r2']['mean']:.3f} | {o['rmse_seed_spread']['sd']:.3f} | "
                      + ", ".join(f"{a} {v:.3f}" for a, v in o["rmse_by_design"].items()) + " |")
    md += ["", "Family hold-out RMSE ÷ random-split RMSE: " + ", ".join(
        f"{k} **{run['summary']['group_over_random_rmse']:.2f}×**" for k, run in r["runs"].items()) + ".", "",
        f"Untrained references on {b['n_points']} of the same points (gym oracle declines cambers above its range):", "", "| reference | C_l RMSE | C_d×10² RMSE |", "|---|---|---|"]
    for k in ("mean_predictor", "gym_section", "neuralfoil_small"):
        md.append(f"| {k.replace('_', ' ')} | {b[k]['CL']:.3f} | {b[k]['CD_x100']:.3f} |")
    md += ["", "## Sensitivity mismatch (measured ∂/∂α secant slopes vs surrogate slope, held-out points)", "",
           "| target / held-out | split | median rel. slope error | wrong-sign share | slope pairs (total) |", "|---|---|---|---|---|"]
    for k, run in r["runs"].items():
        for split in ("random", "group"):
            s = run["sensitivity"][split]
            md.append(f"| {k} | {split} | {s['median_rel_slope_error']['mean']:.2f} | {s['wrong_sign_share']['mean']:.1%} | "
                      f"{run['n_slope_pairs_total']} |")
    md += ["", "Capacity probe (random split, random design, 3 seeds; RMSE mean ± sd): is the error data- or feature-limited?", "",
           "| target / hidden / n_train | RMSE |", "|---|---|"]
    for k, v in r["capacity_probe"].items():
        md.append(f"| {k} | {_f(v)} |")
    md += ["", "Hardest held-out groups (RMSE, mean over seeds and designs):", ""]
    for k, run in r["runs"].items():
        g = run["summary"]["group"]["rmse_by_group"]
        top = sorted(g.items(), key=lambda kv: -kv[1])[:5]
        md.append(f"* {k}: " + ", ".join(f"{a} {v:.3f}" for a, v in top) + f" (median over groups {np.median(list(g.values())):.3f})")
    md += ["", "Reading and limits: measured low-Re polars scatter by ~0.01–0.02 in C_d between tunnels, the measured slopes are "
           "secants of noisy points, and t/c + camber do not identify an airfoil, so some error is irreducible with these "
           "inputs. The numbers are for a surrogate of *measured sections* in this Reynolds band, not for 3-D wings, and they "
           "are not a validation of the gym oracle (see `neuralfoil_polar_validation.md` for that). No FAA / airworthiness claim.", ""]
    return "\n".join(md)


def main() -> None:
    r = run()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "surrogate_rigor_measured.json").write_text(json.dumps(r, indent=1, default=float) + "\n")
    (OUT / "surrogate_rigor_measured.md").write_text(render_md(r))
    print(render_md(r))


if __name__ == "__main__":
    main()
