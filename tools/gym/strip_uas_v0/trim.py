"""Trim-at-required-CL reward (``trim_cl_v0``).

The legacy reward scores L/D at the wing's own ``alpha_deg``. Alpha is part of the
action vector, so a search can "improve" L/D just by flying the same wing at a
different angle of attack. Under ``reward_mode="trim_cl"`` the wing is instead
trimmed at cruise to the lift coefficient its weight requires,
``CL_req = m g / (½ ρ V² S)`` (``mission.trim``), and the reward is the relative
change in that trimmed L/D versus the parent trimmed the same way. ``alpha_deg``
in the action no longer moves the reward. Same honest limits as ``mission.py``:
wing-alone L1 aero, sea-level ISA, mass and speed are conventions (5 kg, 22 m/s).

``python -m strip_uas_v0.trim`` writes ``reports/validation/trim_reward_study.{json,md}``:
hill-climb under both rewards from the same parents, and how much of the fixed-alpha
"gain" survives when the final wing is trimmed.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import numpy as np

from .mission import Mission, MissionPoint, evaluate_point

LABEL = "trim_cl_v0"
CRUISE = MissionPoint("cruise", 22.0, "range")
TRIM_CRUISE = Mission(points=(CRUISE,), worst_case_weight=0.0)
OUT = Path(__file__).resolve().parents[1] / "reports" / "validation"


def trimmed_ld(w: Any, mission: Mission = TRIM_CRUISE, *, prefer_neuralfoil: bool = True) -> dict[str, Any]:
    r = evaluate_point(w, mission.points[0], mission.mass_kg, prefer_neuralfoil=prefer_neuralfoil)
    ld = (r["CL"] / r["CD"]) if r.get("trimmed") and r.get("CD") else None
    return {"trimmed": bool(r.get("trimmed")), "accepted": bool(r.get("accepted")), "LD": ld,
            "alpha_deg": r.get("alpha_deg"), "CL_req": r["CL_req"]}


STUDY_PARENTS = (
    dict(span_m=2.4, chord_root_m=0.30, taper=0.7, sweep_deg=5.0, tc=0.12, alpha_deg=2.0),
    dict(span_m=2.0, chord_root_m=0.28, taper=0.8, sweep_deg=8.0, tc=0.13, alpha_deg=3.0),
    dict(span_m=2.8, chord_root_m=0.30, taper=0.6, sweep_deg=3.0, tc=0.12, alpha_deg=3.0),
    dict(span_m=2.2, chord_root_m=0.32, taper=0.75, sweep_deg=6.0, tc=0.14, alpha_deg=2.0, camber=0.02),
)


def study(steps: int = 25, seed: int = 0) -> dict[str, Any]:
    from .env import DesignSearchEnv
    from .search import _run_episode, hillclimb_policy_factory
    from .wing import WingState

    rows = []
    for i, kw in enumerate(STUDY_PARENTS):
        parent = WingState(**kw)
        p_fixed = DesignSearchEnv(parent=parent).parent_ld
        p_trim = trimmed_ld(parent)
        for mode in ("fixed_alpha", "trim_cl"):
            env = DesignSearchEnv(parent=parent, max_steps=steps, seed=seed + i, reward_mode=mode)
            child = _run_episode(env, hillclimb_policy_factory(np.random.default_rng(seed + i)), steps,
                                 options={"episode_index": 0})
            ct = trimmed_ld(child.wing)
            rows.append({
                "parent_index": i, "reward_mode": mode,
                "parent_alpha_deg": parent.alpha_deg, "child_alpha_deg": child.wing.alpha_deg,
                "fixed_alpha_LD_gain": (child.ld - p_fixed) / p_fixed,
                "trimmed_LD_parent": p_trim["LD"], "trimmed_LD_child": ct["LD"],
                "trimmed_LD_gain": ((ct["LD"] - p_trim["LD"]) / p_trim["LD"]) if ct["LD"] and p_trim["LD"] else None,
                "child_trim_alpha_deg": ct["alpha_deg"],
                "wing": dataclasses.asdict(child.wing),
            })

    def agg(mode: str, key: str) -> float | None:
        v = [r[key] for r in rows if r["reward_mode"] == mode and r[key] is not None]
        return float(np.median(v)) if v else None

    return {
        "label": LABEL, "steps": steps, "seed": seed, "mission": TRIM_CRUISE.to_dict(), "rows": rows,
        "summary": {m: {"median_fixed_alpha_LD_gain": agg(m, "fixed_alpha_LD_gain"),
                        "median_trimmed_LD_gain": agg(m, "trimmed_LD_gain"),
                        "median_child_alpha_deg": agg(m, "child_alpha_deg")} for m in ("fixed_alpha", "trim_cl")},
        "notes": "Hill-climb (8 candidates/step) from the same parents and RNG under each reward. "
                 "Trimmed L/D is wing-alone L1 (NeuralFoil section + lifting-line) at 22 m/s, 5 kg (conventions).",
    }


def main() -> None:
    r = study()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "trim_reward_study.json").write_text(json.dumps(r, indent=2, default=float) + "\n")
    s = r["summary"]
    md = ["# Trim-at-required-CL reward vs fixed-alpha reward", "",
          r["notes"], "",
          "| reward used for search | median fixed-alpha L/D gain | median trimmed cruise L/D gain | median final alpha (deg) |",
          "|---|---|---|---|"]
    for m in ("fixed_alpha", "trim_cl"):
        md.append(f"| {m} | {s[m]['median_fixed_alpha_LD_gain']:+.1%} | {s[m]['median_trimmed_LD_gain']:+.1%} | "
                  f"{s[m]['median_child_alpha_deg']:.2f} |")
    md += ["", "Per parent:", "", "| parent | mode | alpha parent→child | fixed-alpha gain | trimmed gain |", "|---|---|---|---|---|"]
    for x in r["rows"]:
        tg = "n/a" if x["trimmed_LD_gain"] is None else f"{x['trimmed_LD_gain']:+.1%}"
        md.append(f"| {x['parent_index']} | {x['reward_mode']} | {x['parent_alpha_deg']:.1f}→{x['child_alpha_deg']:.2f} | "
                  f"{x['fixed_alpha_LD_gain']:+.1%} | {tg} |")
    (OUT / "trim_reward_study.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
