"""Validity vs quality report for random and hill-climb search (``python -m strip_uas_v0.validity_report``).

Writes ``reports/validation/validity_quality.{json,md}``: per policy and reward mode, the validity
rate of every step evaluation (typed-failure histogram, Wilson 95 % interval) and, separately,
the quality of valid evaluations only (fixed_alpha: relative L/D change vs parent; trim_cl:
relative trimmed cruise L/D change vs parent).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .env import DesignSearchEnv
from .failures import validity_quality_report
from .search import hillclimb_policy_factory, random_policy_factory
from .trim import STUDY_PARENTS
from .wing import WingState

OUT = Path(__file__).resolve().parents[1] / "reports" / "validation"


def rows_for(policy_name: str, mode: str, *, steps: int = 20, seeds=range(2)) -> list[dict[str, Any]]:
    rows = []
    for i, kw in enumerate(STUDY_PARENTS):
        for s in seeds:
            pol = (random_policy_factory if policy_name == "random" else hillclimb_policy_factory)(
                np.random.default_rng(1000 * i + s))
            env = DesignSearchEnv(parent=WingState(**kw), max_steps=steps, seed=s, reward_mode=mode)
            obs, _ = env.reset(seed=s)
            for _ in range(steps):
                obs, _r, term, trunc, info = env.step(pol(obs, env))
                pack = env.evidence_packs[-1]
                if mode == "trim_cl":
                    q = (pack.get("mission") or {}).get("score")
                else:
                    ld = (pack.get("aero") or {}).get("LD")
                    q = None if ld is None else (ld - env.parent_ld) / abs(env.parent_ld)
                rows.append({"parent": i, "seed": s, "failures": pack["failures"], "quality": q})
                if term or trunc:
                    break
    return rows


def run(steps: int = 20) -> dict[str, Any]:
    out: dict[str, Any] = {"label": "validity_quality_v0", "steps": steps, "n_parents": len(STUDY_PARENTS), "runs": {}}
    for mode in ("fixed_alpha", "trim_cl"):
        for name in ("random", "hillclimb"):
            out["runs"][f"{name}/{mode}"] = validity_quality_report(rows_for(name, mode, steps=steps))
    return out


def main() -> None:
    r = run()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "validity_quality.json").write_text(json.dumps(r, indent=2) + "\n")
    md = ["# Validity vs quality (typed failures)", "",
          f"{r['n_parents']} parents × 2 seeds × {r['steps']} steps per policy and reward mode. Validity = the step "
          "produced a finite, accepted, in-envelope number with no typed failure. Quality over valid steps only.", "",
          "| policy / reward | evaluations | validity rate (95 % CI) | failures by type | quality median | quality best |",
          "|---|---|---|---|---|---|"]
    for name, rep in r["runs"].items():
        v, q = rep["validity"], rep["quality_valid_only"]
        ft = ", ".join(f"{k} {c}" for k, c in sorted(v["rows_with_failure_type"].items())) or "none"
        med = "n/a" if q["median"] is None else f"{q['median']:+.1%}"
        best = "n/a" if q["best"] is None else f"{q['best']:+.1%}"
        md.append(f"| {name} | {v['n']} | {v['rate']:.1%} ({v['wilson95'][0]:.1%}–{v['wilson95'][1]:.1%}) | {ft} | {med} | {best} |")
    md += ["", "Quality columns are not comparable across reward modes (different figures of merit).", ""]
    (OUT / "validity_quality.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
