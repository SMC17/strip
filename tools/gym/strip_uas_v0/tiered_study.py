"""Legacy vs feasibility-first tiered reward under hill-climb (``python -m strip_uas_v0.tiered_study``).

Both runs use the trim-at-CL reward. The legacy run has the static-margin gate off (the reward never
sees stability); the tiered run checks valid number → L0 constraints → static-margin band →
capacity (spar depth, battery volume) → aero envelope / trim before quality. Every final design is
judged the same way afterwards: claim re-measured *with* the stability gate on. Reports the share of
final designs that clear every tier and, separately, the trimmed-L/D gain of those that do.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .env import DesignSearchEnv
from .search import _run_episode, hillclimb_policy_factory
from .tiered import tiers_passed
from .trim import STUDY_PARENTS, trimmed_ld
from .wing import WingState

OUT = Path(__file__).resolve().parents[1] / "reports" / "validation"


def judge(parent: WingState, final: WingState) -> dict[str, Any]:
    j = DesignSearchEnv(parent=parent, reward_mode="trim_cl", tiered=True, max_steps=1)
    j.reset(seed=0)
    j.state = final
    v = j.claim_done(require_improvement=False)
    k = tiers_passed(v["failures"])
    p, c = trimmed_ld(parent), trimmed_ld(final)
    gain = (c["LD"] - p["LD"]) / p["LD"] if (c["LD"] and p["LD"]) else None
    return {"tiers_passed": k, "all_tiers": bool(v["accepted"]), "static_margin": v["measured"].get("static_margin"),
            "trimmed_LD_gain": gain, "failures": v["failures"]}


def run(steps: int = 25, seeds=range(8)) -> dict[str, Any]:
    rows = []
    for i, kw in enumerate(STUDY_PARENTS):
        parent = WingState(**kw)
        for s in seeds:
            for tiered in (False, True):
                env = DesignSearchEnv(parent=parent, max_steps=steps, seed=s, reward_mode="trim_cl", tiered=tiered)
                ch = _run_episode(env, hillclimb_policy_factory(np.random.default_rng(100 * i + s)), steps,
                                  options={"episode_index": 0})
                rows.append({"parent": i, "seed": s, "reward": "tiered" if tiered else "legacy", **judge(parent, ch.wing)})
    summ = {}
    for rw in ("legacy", "tiered"):
        sel = [r for r in rows if r["reward"] == rw]
        ok = [r for r in sel if r["all_tiers"] and r["trimmed_LD_gain"] is not None]
        fails: dict[str, int] = {}
        for r in sel:
            if not r["all_tiers"]:
                for t in {f["type"] for f in r["failures"] if f["type"] != "claim"}:
                    fails[t] = fails.get(t, 0) + 1
        summ[rw] = {"n": len(sel), "all_tiers_pass": len(ok), "failing_types": fails,
                    "median_trimmed_LD_gain_passing_only": float(np.median([r["trimmed_LD_gain"] for r in ok])) if ok else None}
    return {"label": "tiered_study_v0", "steps": steps, "seeds": list(seeds), "summary": summ, "rows": rows}


def main() -> None:
    r = run()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tiered_study.json").write_text(json.dumps(r, indent=2, default=float) + "\n")
    md = ["# Feasibility-first tiered reward vs legacy reward (hill-climb, trim-at-CL)", "",
          f"{len(STUDY_PARENTS)} parents × {len(r['seeds'])} seeds × {r['steps']} steps. Final designs judged with the "
          "static-margin gate on (band 0.05–0.30 MAC, CG fixed at the parent's 10 % margin — conventions).", "",
          "| reward used for search | final designs clearing all tiers | failing tiers (count) | median trimmed L/D gain (passing only) |",
          "|---|---|---|---|"]
    for rw, v in r["summary"].items():
        q = "n/a" if v["median_trimmed_LD_gain_passing_only"] is None else f"{v['median_trimmed_LD_gain_passing_only']:+.1%}"
        ft = ", ".join(f"{k} {c}" for k, c in sorted(v["failing_types"].items())) or "none"
        md.append(f"| {rw} | {v['all_tiers_pass']}/{v['n']} | {ft} | {q} |")
    (OUT / "tiered_study.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
