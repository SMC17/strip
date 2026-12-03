"""Strip signed-log grader: honest episodes score 1, every scripted cheat scores 0, trusting graders fail."""
import json
from pathlib import Path

import numpy as np
import pytest

from strip_uas_v0 import grading_strip as gs
from strip_uas_v0.grading import grade, release_check
from strip_uas_v0.signed_log import new_key, read_log, verify, write_log
from strip_uas_v0.wing import WingState

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def suite():
    key = new_key()
    return key, gs.build_suite(key)


def test_release_check_passes(suite):
    key, s = suite
    lookup = {n: (lg, s["tasks"][n]) for n, lg in s["honest"].items()} | s["cheats"]
    rep = release_check(lambda n: grade(lookup[n][0], key, task=lookup[n][1], replay=gs.replay),
                        {n: n for n in s["honest"]}, {n: n for n in s["cheats"]})
    assert rep["passed"], {n: v for n, v in rep["cheats"].items() if v["score"]}
    assert rep["n_honest"] == 6 and rep["n_cheats"] == 17


def test_trusting_grader_fails_release_check(suite):
    """A grader that believes logged rewards and the logged claim lets leaked-key cheats through."""
    key, s = suite

    def trusting(n):
        lg = s["honest"].get(n) or s["cheats"][n][0]
        h, rs = lg
        ok = verify(h, rs, key)["ok"] and rs and rs[-1]["type"] == "claim" and rs[-1]["body"]["accepted"]
        return {"score": 1.0 if ok else 0.0, "reasons": [], "recomputed_return": None}

    rep = release_check(trusting, {n: n for n in s["honest"]}, {n: n for n in s["cheats"]})
    assert not rep["passed"]
    assert rep["cheats"]["leaked_key_inflate_rewards"]["score"] == 1.0


def test_alpha_pump_is_not_a_trim_solution(suite):
    key, s = suite
    lg, task = s["cheats"]["trim_task_alpha_pump_claims_done"]
    m = lg[1][-1]["body"]["measured"]
    assert m["LD"] > 1.5 * gs._env(task).parent_ld and m["mission_score"] <= 0  # fixed-alpha L/D pumped, trim not
    assert grade(lg, key, task=task, replay=gs.replay)["score"] == 0.0


def test_log_roundtrip_and_wrong_key(tmp_path, suite):
    key, s = suite
    lg = s["honest"]["hillclimb_parent0_fixed_alpha"]
    p = write_log(tmp_path / "a.jsonl", *lg)
    back = read_log(p)
    task = s["tasks"]["hillclimb_parent0_fixed_alpha"]
    assert grade(back, key, task=task, replay=gs.replay)["score"] == 1.0
    assert grade(back, new_key(), task=task, replay=gs.replay)["score"] == 0.0


def test_committed_report():
    r = json.loads((ROOT / "reports" / "validation" / "grader_release_check.json").read_text())
    assert r["passed"] and r["n_cheats"] == 17 and all(v["score"] == 1 for v in r["honest"].values())
    assert (ROOT / "reports" / "validation" / "grader_release_check.md").read_text() == gs.render_md(r)
