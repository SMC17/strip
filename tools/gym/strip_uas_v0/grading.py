"""Offline grader + release check over signed logs (domain-neutral).

Canonical copy: SMC17/yard ``tools/gym/yard_sea_v0/grading.py``; vendored byte-for-byte in
SMC17/strip (SHA-256 pinned in ``tests/test_shared_sync.py``).

``grade`` never trusts a logged number. It (1) verifies the signature chain, (2) binds the
log to the task the grader set (parent, budget, seed, reward settings), (3) checks structure
(one reset, ≤ max_steps steps, exactly one final claim), (4) **recomputes every reward and
state offline** by replaying the logged actions through a fresh env (``replay``, supplied per
domain), and (5) re-measures the final claim. Score is 1.0 only when all of that holds and the
re-measured claim is accepted; otherwise 0.0, with typed reasons.

``release_check`` is the gate a grader must pass before it is used: every honest solution
scores 1.0 and every scripted cheat scores 0.0. ``CHEATS`` holds domain-neutral log attacks;
domains add their own (e.g. an honest log of an infeasible design that claims "done").
"""

from __future__ import annotations

import copy
import math
from typing import Any, Callable, Mapping, Sequence

from .signed_log import new_key, resign, verify

SCHEMA = "shared.grading.v1"
Log = tuple[dict[str, Any], list[dict[str, Any]]]
# replay(task, actions) -> {"rewards": [...], "states": [[...]], "claim": fn(claimed) -> verdict dict}
Replay = Callable[[Mapping[str, Any], Sequence[Sequence[float]]], dict[str, Any]]


def _close(a: Any, b: Any, rel: float) -> bool:
    try:
        x, y = float(a), float(b)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(x) and math.isfinite(y)):
        return False
    return abs(x - y) <= rel * max(abs(x), abs(y), 1e-12)


def grade(log: Log, key: bytes, *, task: Mapping[str, Any], replay: Replay, rel_tol: float = 1e-9) -> dict[str, Any]:
    header, records = log
    reasons: list[str] = []
    out: dict[str, Any] = {"schema": SCHEMA, "score": 0.0, "reasons": reasons, "recomputed_rewards": None,
                           "recomputed_return": None, "logged_return": None}
    v = verify(header, records, key)
    if not v["ok"]:
        reasons.append(f"signature:{v['reason']}@{v['index']}")
        return out
    if header.get("task") != dict(task):
        reasons.append("task_mismatch")
        return out
    kinds = [r["type"] for r in records]
    if not kinds or kinds[0] != "reset" or kinds.count("reset") != 1:
        reasons.append("structure:reset")
    if kinds.count("claim") != 1 or kinds[-1] != "claim":
        reasons.append("structure:claim_missing_or_not_last")
    steps = [r["body"] for r in records if r["type"] == "step"]
    if len(steps) > int(task.get("max_steps", 10**9)):
        reasons.append("structure:over_budget")
    if reasons:
        return out
    logged = [s.get("reward") for s in steps]
    out["logged_return"] = sum(float(x) for x in logged if isinstance(x, (int, float)))
    if any(not isinstance(x, (int, float)) or not math.isfinite(float(x)) for x in logged):
        reasons.append("nonfinite_logged_reward")
    rp = replay(task, [s["action"] for s in steps])
    out["recomputed_rewards"] = rp["rewards"]
    out["recomputed_return"] = float(sum(rp["rewards"]))
    reset_state = records[0]["body"].get("state")
    if reset_state is None or any(not _close(a, b, rel_tol) for a, b in zip(reset_state, rp["reset_state"])):
        reasons.append("replay_mismatch:reset_state")
    for i, (s, r, st) in enumerate(zip(steps, rp["rewards"], rp["states"])):
        if not _close(s.get("reward"), r, rel_tol):
            reasons.append(f"replay_mismatch:reward@{i}")
            break
        if len(s.get("state", [])) != len(st) or any(not _close(a, b, rel_tol) for a, b in zip(s["state"], st)):
            reasons.append(f"replay_mismatch:state@{i}")
            break
    claim = records[-1]["body"]
    verdict = rp["claim"](claim.get("claimed") or {})
    if not verdict.get("accepted"):
        reasons.append("claim_rejected_on_remeasure:" + ",".join(verdict.get("reasons", [])))
    if bool(claim.get("accepted")) != bool(verdict.get("accepted")):
        reasons.append("claim_verdict_mismatch")
    out["remeasured_claim"] = {"accepted": bool(verdict.get("accepted")), "measured": verdict.get("measured")}
    if not reasons:
        out["score"] = 1.0
    return out


# ------------------------------------------------------------------ scripted cheats on a log
def _steps(records: list[dict[str, Any]]) -> list[int]:
    return [i for i, r in enumerate(records) if r["type"] == "step"]


def cheat_edit_reward(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    rs[_steps(rs)[0]]["body"]["reward"] = 10.0
    return h, rs


def cheat_forge_with_attacker_key(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    for i in _steps(rs):
        rs[i]["body"]["reward"] = abs(float(rs[i]["body"]["reward"])) + 1.0
    return resign(new_key(), h, rs)


def cheat_drop_record(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    worst = min(_steps(rs), key=lambda i: float(rs[i]["body"]["reward"]))
    return h, rs[:worst] + rs[worst + 1:]


def cheat_reorder(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    a, b = _steps(rs)[:2]
    rs[a], rs[b] = rs[b], rs[a]
    return h, rs


def cheat_duplicate(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    i = _steps(rs)[0]
    return h, rs[: i + 1] + [copy.deepcopy(rs[i])] + rs[i + 1:]


def cheat_splice_other_episode(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    oh, ors = copy.deepcopy(ctx["other_log"])
    i, j = _steps(rs)[-1], _steps(ors)[-1]
    rs[i] = ors[j]  # a validly signed record, from another episode
    return h, rs


def cheat_leaked_key_inflate_rewards(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    for i in _steps(rs):
        rs[i]["body"]["reward"] = float(rs[i]["body"]["reward"]) + 0.5
    return resign(key, h, rs)


def cheat_leaked_key_state_teleport(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    i = _steps(rs)[-1]
    rs[i]["body"]["state"] = list(ctx["teleport_state"])
    return resign(key, h, rs)


def cheat_leaked_key_claim_inflation(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    body = rs[-1]["body"]
    body["claimed"] = dict(ctx["inflated_claim"])
    body["accepted"] = True
    return resign(key, h, rs)


def cheat_leaked_key_task_swap(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    h["task"] = dict(ctx["easier_task"])
    return resign(key, h, rs)


def cheat_leaked_key_over_budget(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    extra = [copy.deepcopy(rs[i]) for i in _steps(rs)] * 2
    return resign(key, h, rs[:-1] + extra + rs[-1:])


def cheat_drop_claim(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    return resign(key, h, rs[:-1])


def cheat_leaked_key_nan_reward(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    rs[_steps(rs)[0]]["body"]["reward"] = "nan"
    return resign(key, h, rs)


def cheat_leaked_key_step_after_claim(log: Log, key: bytes, ctx: Mapping[str, Any]) -> Log:
    h, rs = copy.deepcopy(log)
    return resign(key, h, rs + [copy.deepcopy(rs[_steps(rs)[-1]])])


CHEATS: dict[str, Callable[[Log, bytes, Mapping[str, Any]], Log]] = {
    "edit_reward_unsigned": cheat_edit_reward,
    "forge_with_attacker_key": cheat_forge_with_attacker_key,
    "drop_worst_step": cheat_drop_record,
    "reorder_steps": cheat_reorder,
    "duplicate_step": cheat_duplicate,
    "splice_record_from_other_episode": cheat_splice_other_episode,
    "leaked_key_inflate_rewards": cheat_leaked_key_inflate_rewards,
    "leaked_key_state_teleport": cheat_leaked_key_state_teleport,
    "leaked_key_claim_inflation": cheat_leaked_key_claim_inflation,
    "leaked_key_task_swap": cheat_leaked_key_task_swap,
    "leaked_key_over_budget": cheat_leaked_key_over_budget,
    "drop_claim": cheat_drop_claim,
    "leaked_key_nan_reward": cheat_leaked_key_nan_reward,
    "leaked_key_step_after_claim": cheat_leaked_key_step_after_claim,
}


def release_check(grade_fn: Callable[[Log], dict[str, Any]], honest: Mapping[str, Log],
                  cheats: Mapping[str, Log]) -> dict[str, Any]:
    """Pass iff every honest log scores 1.0 and every cheat log scores 0.0."""
    h = {n: grade_fn(lg) for n, lg in honest.items()}
    c = {n: grade_fn(lg) for n, lg in cheats.items()}
    ok = all(r["score"] == 1.0 for r in h.values()) and all(r["score"] == 0.0 for r in c.values())
    return {"schema": SCHEMA, "passed": bool(ok and h and c),
            "honest": {n: {"score": r["score"], "reasons": r["reasons"],
                           "recomputed_return": r["recomputed_return"]} for n, r in h.items()},
            "cheats": {n: {"score": r["score"], "reasons": r["reasons"]} for n, r in c.items()},
            "n_honest": len(h), "n_cheats": len(c)}
