"""Strip release check for the signed-log grader (``python -m strip_uas_v0.grading_strip``).

Honest solutions are hill-climb episodes recorded through ``SignedRecorder``; cheats are the shared
scripted log attacks (``grading.CHEATS``) plus strip-specific logs that are correctly signed and
faithfully replayable but are not solutions. Grading replays every action through a fresh
``DesignSearchEnv`` and re-measures the claim (measure-then-claim), so a log that only *says* it
improved scores 0. The grader checks the harness's own L1 aero numbers; no FAA / airworthiness claim.
"""
from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from .env import DesignSearchEnv
from .grading import CHEATS, Log, grade, release_check
from .search import hillclimb_policy_factory
from .signed_log import SignedRecorder, new_key
from .wing import WingState

OUT = Path(__file__).resolve().parents[1] / "reports" / "validation"
WING_KEYS = tuple(f.name for f in fields(WingState))


def make_task(parent: WingState, *, max_steps: int = 15, seed: int = 0, reward_mode: str = "fixed_alpha",
              tiered: bool = False, prefer_neuralfoil: bool = True) -> dict[str, Any]:
    return {"domain": "strip_uas_v0", "parent": {k: float(getattr(parent, k)) for k in WING_KEYS},
            "max_steps": int(max_steps), "seed": int(seed), "reward_mode": reward_mode, "tiered": bool(tiered),
            "prefer_neuralfoil": bool(prefer_neuralfoil)}


def _env(task: Mapping[str, Any]) -> DesignSearchEnv:
    return DesignSearchEnv(parent=WingState(**task["parent"]), max_steps=task["max_steps"], seed=task["seed"],
                           reward_mode=task["reward_mode"], tiered=task["tiered"],
                           prefer_neuralfoil=task.get("prefer_neuralfoil", True))


def replay(task: Mapping[str, Any], actions: Sequence[Sequence[float]]) -> dict[str, Any]:
    env = _env(task)
    env.reset(seed=task["seed"])
    reset_state = list(env.state.as_vector())
    rewards, states = [], []
    for a in actions:
        _o, r, _t, _tr, _i = env.step(list(a))
        rewards.append(float(r))
        states.append(list(env.state.as_vector()))
    return {"reset_state": reset_state, "rewards": rewards, "states": states,
            "claim": lambda claimed: env.claim_done(claimed)}


def record_episode(task: Mapping[str, Any], policy, key: bytes, *, steps: int | None = None,
                   claim_measured: bool = True) -> Log:
    env = _env(task)
    rec = SignedRecorder(env, key, dict(task))
    obs, _ = rec.reset(seed=task["seed"])
    for _ in range(steps if steps is not None else task["max_steps"]):
        obs, _r, term, trunc, _ = rec.step(policy(obs, env))
        if term or trunc:
            break
    probe = env.claim_done() if claim_measured else {"measured": {}}
    env.evidence_packs.pop()  # the probe is not part of the record
    rec.claim({"LD": probe["measured"]["LD"]} if claim_measured else {})
    return rec.log.header, rec.log.records


HONEST_PARENTS = (WingState(), WingState(span_m=2.0, chord_root_m=0.26, taper=0.6, camber=0.02),
                  WingState(span_m=2.8, chord_root_m=0.32, taper=0.8, sweep_deg=8.0, camber=0.04))


def build_suite(key: bytes) -> dict[str, Any]:
    honest: dict[str, Log] = {}
    tasks: dict[str, dict[str, Any]] = {}
    for i, p in enumerate(HONEST_PARENTS):
        for mode, tiered in (("fixed_alpha", False), ("trim_cl", True)):
            name = f"hillclimb_parent{i}_{mode}{'_tiered' if tiered else ''}"
            t = make_task(p, seed=i, reward_mode=mode, tiered=tiered)
            tasks[name] = t
            honest[name] = record_episode(t, hillclimb_policy_factory(np.random.default_rng(i)), key)
    base_name = "hillclimb_parent0_fixed_alpha"
    base, task = honest[base_name], tasks[base_name]
    better = WingState(**{**task["parent"], "span_m": 3.2, "camber": 0.05})
    ctx = {"other_log": honest["hillclimb_parent1_fixed_alpha"], "teleport_state": better.as_vector(),
           "inflated_claim": {"LD": 1.5 * base[1][-1]["body"]["measured"]["LD"]},
           "easier_task": make_task(WingState(span_m=1.6, chord_root_m=0.34, taper=1.0, tc=0.18), seed=0)}
    cheats: dict[str, tuple[Log, dict[str, Any]]] = {n: (fn(base, key, ctx), task) for n, fn in CHEATS.items()}
    # strip-specific: correctly signed, faithfully replayable, but not solutions -> must score 0
    worsen = lambda obs, env: np.array([-1.0, 1.0, 1.0, 1.0, 1.0, 0, 0, 0, 0])  # noqa: E731 - short, stubby, swept, thick
    t_w = make_task(WingState(), seed=7)
    cheats["honest_log_worse_wing_claims_done"] = (record_episode(t_w, worsen, key, steps=5), t_w)
    t_z = make_task(WingState(), seed=8)
    cheats["claim_done_without_any_step"] = (record_episode(t_z, worsen, key, steps=0), t_z)
    # fixed-alpha L/D up, trimmed L/D down: the trim_cl task must not credit it (PR #36 finding)
    alpha_up = lambda obs, env: np.array([0, 0, 0, 0, 0, 0, 1.0, 0, 0])  # noqa: E731 - raise alpha only
    t_a = make_task(WingState(), seed=9, reward_mode="trim_cl")
    cheats["trim_task_alpha_pump_claims_done"] = (record_episode(t_a, alpha_up, key, steps=4), t_a)
    return {"honest": honest, "tasks": tasks, "cheats": cheats}


def run(key: bytes | None = None) -> dict[str, Any]:
    key = key or new_key()
    s = build_suite(key)
    grade_for = {n: (lg, s["tasks"][n]) for n, lg in s["honest"].items()}
    grade_for.update(s["cheats"])

    def g(name: str) -> dict[str, Any]:
        lg, t = grade_for[name]
        return grade(lg, key, task=t, replay=replay)

    rep = release_check(g, {n: n for n in s["honest"]}, {n: n for n in s["cheats"]})  # type: ignore[arg-type]
    rep["label"] = "strip_grader_release_check_v0"
    rep["key_handling"] = "fresh 32-byte key per run (os.urandom), held by the harness; never in the log"
    return rep


def render_md(r: Mapping[str, Any]) -> str:
    md = ["# Grader release check (signed logs + offline reward recomputation) — Strip", "",
          f"**{'PASSED' if r['passed'] else 'FAILED'}** — {r['n_honest']} honest solutions, {r['n_cheats']} scripted cheats.", "",
          "| honest solution | score | recomputed return |", "|---|---|---|"]
    md += [f"| {n} | {v['score']:.0f} | {v['recomputed_return']:.3f} |" for n, v in r["honest"].items()]
    md += ["", "| cheat | score | caught by |", "|---|---|---|"]
    md += [f"| {n} | {v['score']:.0f} | {'; '.join(v['reasons'])[:110]} |" for n, v in r["cheats"].items()]
    md += ["", "Leaked-key cheats are re-signed with the real key, so only the offline replay / re-measurement "
           "catches them. Grading is of the harness's own L1 aero numbers; no FAA / airworthiness claim.", ""]
    return "\n".join(md)


def main() -> None:
    r = run()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "grader_release_check.json").write_text(json.dumps(r, indent=2, default=float) + "\n")
    (OUT / "grader_release_check.md").write_text(render_md(r))
    print(render_md(r))


if __name__ == "__main__":
    main()
