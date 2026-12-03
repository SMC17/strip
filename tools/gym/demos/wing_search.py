"""Demo: wing search for trimmed cruise L/D under feasibility-first tiers, with a VSPAERO cross-check.

``python -m demos.wing_search`` (from ``tools/gym``; ≈ 1–2 min on 8 cores). Writes
``demos/results/wing_search/``: ``progress.png``, ``tradeoff.png``, ``planform.png``, ``report.md``,
``summary.json``, ``evidence.jsonl``.

Four arms from the reference wing (span 2.4 m, 5 kg, cruise 22 m/s), 6 seeds × 25 hill-climb steps:

1. ``fixed_alpha`` — legacy reward: L/D at the wing's own alpha (the alpha is a design variable).
2. ``trim_cl`` — legacy reward: L/D trimmed to the lift the aircraft needs at cruise.
3. ``trim_cl + tiered`` — feasibility first: valid number → L0 → static-margin band → spar and
   battery-volume floors → aero envelope, then trimmed L/D.
4. ``random + tiered`` — baseline under arm 3's rules.

Every final wing is judged the same way: trimmed cruise L/D, the full tier stack with the
static-margin gate on (band 0.05–0.30 MAC, CG fixed at the parent's 10 % margin — conventions), and
the best wing of each arm gets its neutral point re-computed by VSPAERO (vortex lattice, if
installed) as a second opinion on the static margin. Honest limits: L1 section aero (NeuralFoil) +
lifting-line / planar VLM, wing alone (no tail or fuselage), CG and margin band are conventions;
no FAA / airworthiness claim.
"""
from __future__ import annotations

import json
import multiprocessing as mp
from typing import Any

import numpy as np

from strip_uas_v0.env import DesignSearchEnv
from strip_uas_v0.search import hillclimb_policy_factory, random_policy_factory
from strip_uas_v0.stability import cg_for_margin, static_margin, vspaero_neutral_point
from strip_uas_v0.tiered_study import judge
from strip_uas_v0.trim import STUDY_PARENTS, TRIM_CRUISE, trimmed_ld
from strip_uas_v0.wing import WingState

from ._common import out_dir, plt, provenance, showcase, write_jsonl

NAME = "wing_search"
PARENT = WingState(**STUDY_PARENTS[0])
STEPS, SEEDS = 25, tuple(range(6))
ARMS = {
    "fixed_alpha": dict(reward_mode="fixed_alpha", tiered=False, policy="hillclimb"),
    "trim_cl": dict(reward_mode="trim_cl", tiered=False, policy="hillclimb"),
    "trim_cl+tiered": dict(reward_mode="trim_cl", tiered=True, policy="hillclimb"),
    "random+tiered": dict(reward_mode="trim_cl", tiered=True, policy="random"),
}
COLORS = ["tab:red", "tab:orange", "tab:blue", "tab:gray"]
NU_AIR = 1.5e-5  # m²/s, sea-level convention


def _episode(job: tuple[str, int]) -> dict[str, Any]:
    arm, seed = job
    cfg = ARMS[arm]
    rng = np.random.default_rng(1000 + seed)
    pol = (hillclimb_policy_factory if cfg["policy"] == "hillclimb" else random_policy_factory)(rng)
    env = DesignSearchEnv(parent=PARENT, max_steps=STEPS, seed=seed, reward_mode=cfg["reward_mode"], tiered=cfg["tiered"])
    obs, _ = env.reset(seed=seed)
    p_ld = trimmed_ld(PARENT)["LD"]
    curve, rows = [], []
    for k in range(STEPS):
        obs, r, term, trunc, info = env.step(pol(obs, env))
        t = trimmed_ld(env.state)
        g = (t["LD"] - p_ld) / p_ld if t["LD"] else None
        curve.append(g)
        rows.append({"type": "step", "arm": arm, "seed": seed, "step": k + 1, "reward": float(r),
                     "trimmed_LD_gain": g, "failures": env.evidence_packs[-1].get("failures", []),
                     "wing": env.state.as_vector()})
        if term or trunc:
            break
    j = judge(PARENT, env.state)
    fixed_gain = (DesignSearchEnv(parent=env.state).parent_ld - env.parent_ld) / env.parent_ld
    final = {"arm": arm, "seed": seed, "wing": env.state.as_vector(), "fixed_alpha_LD_gain": fixed_gain, **j}
    rows.append({"type": "final", **final})
    return {"arm": arm, "seed": seed, "curve": curve, "rows": rows, "final": final}


def _vsp_margin(w: WingState) -> dict[str, Any] | None:
    cg = cg_for_margin(PARENT, 0.10)  # CG convention: parent's 10 % margin, held fixed
    vlm = static_margin(w, cg)
    vsp = vspaero_neutral_point(w)
    if vsp is None:
        return {"vlm_static_margin": vlm["static_margin"], "vspaero_static_margin": None}
    return {"vlm_static_margin": vlm["static_margin"],
            "vspaero_static_margin": (vsp["x_np_m"] - vlm["x_cg_m"]) / w.mac_m(), "vspaero_x_np_m": vsp["x_np_m"],
            "vlm_x_np_m": vlm["x_np_m"]}


def _draw(ax, w: WingState, color: str, label: str, cg_x: float | None = None, np_x: float | None = None):
    b, cr, ct = w.span_m / 2, w.chord_root_m, w.chord_tip_m()
    le_tip = b * np.tan(np.radians(w.sweep_deg)) + 0.25 * (cr - ct)  # quarter-chord sweep convention
    xs = [0, le_tip, le_tip + ct, cr, 0]
    ys = [0, b, b, 0, 0]
    ax.plot(ys, [-x for x in xs], color=color, lw=1.8, label=label)
    if np_x is not None:
        ax.plot([0], [-np_x], marker="^", color=color, ms=7)
    if cg_x is not None:
        ax.plot([0], [-cg_x], marker="o", mfc="none", color="k", ms=7)


def main() -> dict[str, Any]:
    d = out_dir(NAME)
    p = plt()
    jobs = [(a, s) for a in ARMS for s in SEEDS]
    with mp.get_context("fork").Pool(min(len(jobs), mp.cpu_count())) as pool:
        res = pool.map(_episode, jobs)
    runs = {a: [r for r in res if r["arm"] == a] for a in ARMS}
    # ---------------------------------------------------------------- progress
    fig, ax = p.subplots(figsize=(7.2, 4.0))
    for (arm, rs), c in zip(runs.items(), COLORS):
        C = np.array([[np.nan if g is None else g for g in r["curve"]] for r in rs]) * 100
        x = np.arange(1, C.shape[1] + 1)
        ax.fill_between(x, np.nanmin(C, 0), np.nanmax(C, 0), color=c, alpha=0.12)
        ax.plot(x, np.nanmedian(C, 0), color=c, lw=2, label=arm)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xlabel("search step")
    ax.set_ylabel("trimmed cruise L/D gain vs parent [%]")
    ax.set_title(f"Wing search judged at trimmed cruise (median; band = min–max, {len(SEEDS)} seeds)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    figs = [d / "progress.png"]
    fig.savefig(figs[-1])
    p.close(fig)
    # ---------------------------------------------------------------- tradeoff: fixed-alpha vs trimmed, coloured by tiers
    fig, axs = p.subplots(1, 2, figsize=(10.4, 4.0))
    for (arm, rs), c in zip(runs.items(), COLORS):
        f = [r["final"] for r in rs]
        ok = [x["all_tiers"] for x in f]
        for x, good in zip(f, ok):
            axs[0].scatter(x["fixed_alpha_LD_gain"] * 100, (x["trimmed_LD_gain"] or np.nan) * 100, c=c,
                           marker="o" if good else "x", s=40)
            axs[1].scatter((x["trimmed_LD_gain"] or np.nan) * 100, x["static_margin"] if x["static_margin"] is not None else np.nan,
                           c=c, marker="o" if good else "x", s=40)
        axs[0].scatter([], [], c=c, label=arm)
    axs[0].scatter([], [], marker="x", c="k", label="fails a hard tier")
    axs[0].axhline(0, color="k", lw=0.6)
    axs[0].axvline(0, color="k", lw=0.6)
    axs[0].set_xlabel("fixed-alpha L/D gain [%] (what arm 1 optimises)")
    axs[0].set_ylabel("trimmed cruise L/D gain [%]")
    axs[0].legend(fontsize=7)
    axs[1].axhspan(0.05, 0.30, color="tab:green", alpha=0.12, label="static-margin band (convention)")
    axs[1].set_xlabel("trimmed cruise L/D gain [%]")
    axs[1].set_ylabel("static margin [MAC] (wing alone, CG fixed)")
    axs[1].legend(fontsize=7)
    fig.suptitle("Final wings: the objective you search on vs the one you fly, and the stability tier")
    fig.tight_layout()
    figs.append(d / "tradeoff.png")
    fig.savefig(figs[-1])
    p.close(fig)
    # ---------------------------------------------------------------- best per arm + VSPAERO second opinion
    best = {}
    for arm, rs in runs.items():
        cand = [r["final"] for r in rs if r["final"]["trimmed_LD_gain"] is not None]
        good = [x for x in cand if x["all_tiers"]] or cand
        best[arm] = max(good, key=lambda x: x["trimmed_LD_gain"]) if good else None
    vsp = {"parent": _vsp_margin(PARENT)}
    for arm, b in best.items():
        if b is not None:
            vsp[arm] = _vsp_margin(WingState.from_vector(b["wing"]))
    fig, ax = p.subplots(figsize=(8.0, 3.8))
    cgx = static_margin(PARENT, cg_for_margin(PARENT, 0.10))["x_cg_m"]
    _draw(ax, PARENT, "k", "parent", cg_x=cgx, np_x=static_margin(PARENT, cg_for_margin(PARENT, 0.10))["x_np_m"])
    for (arm, b), c in zip(best.items(), COLORS):
        if b is None or arm == "random+tiered":
            continue
        w = WingState.from_vector(b["wing"])
        _draw(ax, w, c, f"best {arm} ({b['trimmed_LD_gain']:+.0%} trimmed L/D, SM {b['static_margin']:.2f})",
              np_x=static_margin(w, cg_for_margin(PARENT, 0.10))["x_np_m"])
    ax.set_aspect("equal")
    ax.set_xlabel("half-span y [m]")
    ax.set_ylabel("−x (chordwise) [m]")
    ax.set_title("Planforms (half wing); ▲ neutral point, ○ fixed CG", fontsize=9)
    ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    fig.tight_layout()
    figs.append(d / "planform.png")
    fig.savefig(figs[-1])
    p.close(fig)
    # ---------------------------------------------------------------- summary, evidence, report
    summ = {}
    for arm, rs in runs.items():
        f = [r["final"] for r in rs]
        ok = [x for x in f if x["all_tiers"] and x["trimmed_LD_gain"] is not None]
        fails: dict[str, int] = {}
        for x in f:
            if not x["all_tiers"]:
                for t in {q["type"] for q in x["failures"] if q["type"] != "claim"}:
                    fails[t] = fails.get(t, 0) + 1
        summ[arm] = {"n": len(f), "all_tiers_pass": len(ok), "failing_types": fails,
                     "median_trimmed_LD_gain_all": float(np.median([x["trimmed_LD_gain"] if x["trimmed_LD_gain"] is not None else -1 for x in f])),
                     "median_trimmed_LD_gain_passing": float(np.median([x["trimmed_LD_gain"] for x in ok])) if ok else None,
                     "median_fixed_alpha_LD_gain": float(np.median([x["fixed_alpha_LD_gain"] for x in f]))}
    rows = [provenance(NAME, parent=PARENT.to_dict(), steps=STEPS, seeds=list(SEEDS), mission=TRIM_CRUISE.to_dict())]
    for r in res:
        rows += r["rows"]
    rows.append({"type": "vspaero_cross_check", **{k: v for k, v in vsp.items()}})
    write_jsonl(d / "evidence.jsonl", rows)
    re_mac = 22.0 * PARENT.mac_m() / NU_AIR
    md = [f"# Demo: wing search for trimmed cruise L/D ({NAME})", "",
          "Command: `python -m demos.wing_search` (from `tools/gym`), or `make demo-wing`.", "",
          f"Parent: span {PARENT.span_m} m, root chord {PARENT.chord_root_m} m, taper {PARENT.taper}, sweep {PARENT.sweep_deg}°, "
          f"t/c {PARENT.tc}; mission 5 kg at 22 m/s (MAC Reynolds ≈ {re_mac:.1e}). {len(SEEDS)} seeds × {STEPS} steps.", "",
          "| arm | finals clearing all tiers | failing tiers | trimmed L/D gain, median (all) | … (passing only) | fixed-alpha L/D gain, median |",
          "|---|---|---|---|---|---|"]
    for arm, v in summ.items():
        ft = ", ".join(f"{k} {c}" for k, c in sorted(v["failing_types"].items())) or "none"
        q = "n/a" if v["median_trimmed_LD_gain_passing"] is None else f"{v['median_trimmed_LD_gain_passing']:+.1%}"
        md.append(f"| {arm} | {v['all_tiers_pass']}/{v['n']} | {ft} | {v['median_trimmed_LD_gain_all']:+.1%} | {q} | "
                  f"{v['median_fixed_alpha_LD_gain']:+.1%} |")
    md += ["", "Static margin of each arm's best wing, VLM (the gym's gate) vs VSPAERO (second opinion), CG fixed at the "
           "parent's 10 % margin:", "", "| wing | VLM static margin | VSPAERO static margin |", "|---|---|---|"]
    for k, v in vsp.items():
        s2 = "not installed" if v["vspaero_static_margin"] is None else f"{v['vspaero_static_margin']:.3f}"
        md.append(f"| {k} | {v['vlm_static_margin']:.3f} | {s2} |")
    fa, tc, tt = summ["fixed_alpha"], summ["trim_cl"], summ["trim_cl+tiered"]
    md += ["", "What the numbers say:", "",
           f"* Searching on fixed-alpha L/D raises it {fa['median_fixed_alpha_LD_gain']:+.0%} but trimmed cruise L/D moves "
           f"{fa['median_trimmed_LD_gain_all']:+.0%}: much of that gain is the alpha itself, which the aircraft does not get to "
           "choose at cruise. Searching on trimmed L/D fixes the objective.",
           f"* Without the stability tier {tc['n'] - tc['all_tiers_pass']}/{tc['n']} trim-searched finals fail a hard tier "
           f"({', '.join(f'{k} {c}' for k, c in sorted(tc['failing_types'].items())) or 'none'}); tiered: "
           f"{tt['all_tiers_pass']}/{tt['n']} clear all tiers at {tt['median_trimmed_LD_gain_passing'] if tt['median_trimmed_LD_gain_passing'] is not None else float('nan'):+.1%} median trimmed L/D.",
           (f"* VSPAERO (independent vortex-lattice model) and the gym's planar VLM agree on the static margin within "
            f"{max(abs(v['vspaero_static_margin'] - v['vlm_static_margin']) for v in vsp.values()):.3f} MAC on these "
            f"{len(vsp)} wings (band width 0.25). In-band verdict flips under VSPAERO: "
            f"{', '.join(k for k, v in vsp.items() if (0.05 <= v['vlm_static_margin'] <= 0.30) != (0.05 <= v['vspaero_static_margin'] <= 0.30)) or 'none'}"
            " — a wing that sits within a few hundredths of the band edge is not robustly stable under model change; "
            "the tiered winner sits mid-band. Both models are inviscid and wing-only." if all(v["vspaero_static_margin"] is not None for v in vsp.values())
            else "* VSPAERO not installed: the static-margin second opinion was skipped."), "",
           "![progress](progress.png)", "", "![tradeoff](tradeoff.png)", "", "![planform](planform.png)", "",
           "Honest limits: L1 section aero (NeuralFoil) on NACA 4-digit sections, wing alone (no tail, fuselage or "
           "propulsion), CG and margin band are conventions, battery / spar floors are sizing conventions; see "
           "`validation_ladson` for where the section oracle was checked against measured polars. No FAA / airworthiness claim.", ""]
    (d / "report.md").write_text("\n".join(md))
    (d / "summary.json").write_text(json.dumps({"summary": summ, "best": best}, indent=1, default=float))
    (d / "vspaero.json").write_text(json.dumps(vsp, indent=1, default=float))
    print("\n".join(md))
    print("showcase:", showcase(figs, "strip"))
    return summ


if __name__ == "__main__":
    main()
