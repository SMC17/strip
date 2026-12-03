"""reward_mode='trim_cl': alpha is solved (CL_req = W/qS), not chosen."""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest

from strip_uas_v0.env import DesignSearchEnv
from strip_uas_v0.trim import TRIM_CRUISE, trimmed_ld
from strip_uas_v0.wing import WingState

REP = Path(__file__).resolve().parents[1] / "reports" / "validation" / "trim_reward_study.json"


def test_unknown_mode_rejected():
    with pytest.raises(ValueError):
        DesignSearchEnv(reward_mode="nope")


def test_trim_reward_ignores_alpha_fixed_alpha_does_not():
    w = WingState()
    hi = dataclasses.replace(w, alpha_deg=6.0)
    e_t = DesignSearchEnv(parent=w, reward_mode="trim_cl")
    e_f = DesignSearchEnv(parent=w, reward_mode="fixed_alpha")
    assert e_t.candidate_reward(w)[0] == pytest.approx(e_t.candidate_reward(hi)[0], abs=1e-9)
    assert e_f.candidate_reward(w)[0] != pytest.approx(e_f.candidate_reward(hi)[0], abs=1e-3)


def test_trimmed_ld_hits_cl_req():
    r = trimmed_ld(WingState())
    assert r["trimmed"] and r["LD"] > 0
    q = 0.5 * 1.225 * 22.0**2
    assert r["CL_req"] == pytest.approx(TRIM_CRUISE.mass_kg * 9.80665 / (q * WingState().area_m2()), rel=1e-3)


def test_claim_uses_trimmed_score():
    env = DesignSearchEnv(parent=WingState(), reward_mode="trim_cl", max_steps=3)
    env.reset(seed=0)
    env.step(np.zeros(9))
    v = env.claim_done(require_improvement=False)
    assert "mission_score" in v["measured"] and "trim_LD" in v["measured"]


def test_study_committed_trim_beats_fixed_on_trimmed_ld():
    s = json.loads(REP.read_text())["summary"]
    assert s["trim_cl"]["median_trimmed_LD_gain"] > 0
    assert s["trim_cl"]["median_trimmed_LD_gain"] > s["fixed_alpha"]["median_trimmed_LD_gain"]
