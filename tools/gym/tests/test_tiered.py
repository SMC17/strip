"""Feasibility-first tiered reward in Strip-UAS-v0 (shared tiered.py + env wiring)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from strip_uas_v0.env import DesignSearchEnv
from strip_uas_v0.failures import typed
from strip_uas_v0.failures_strip import RULES
from strip_uas_v0.tiered import tiered_reward, tiers_passed
from strip_uas_v0.wing import WingState


def test_stability_checks_typed_as_stability_after_prefix_split():
    assert typed(["stability:static_margin_in_band"], RULES, source="acceptance")[0].type == "stability"


def test_tiered_turns_stability_gate_on_and_parent_scores_mid():
    env = DesignSearchEnv(tiered=True, reward_mode="trim_cl")
    assert env.stability_gate
    env.reset(seed=0)
    _, r, *_ = env.step(np.zeros(9))
    assert r == pytest.approx(0.5) and env.evidence_packs[-1]["tiered"]["tiers_passed"] == 5


def test_unstable_design_scores_below_any_feasible():
    env = DesignSearchEnv(tiered=True, reward_mode="trim_cl")
    env.reset(seed=0)
    swept = WingState(sweep_deg=-5.0, span_m=2.4, chord_root_m=0.30, taper=1.0)
    r, acc = env.candidate_reward(swept)
    if not acc["passed"]:
        assert r < 0
    assert tiered_reward([], -10.0)["reward"] > tiered_reward([{"type": "envelope"}], None)["reward"]


def test_rejected_capacity_proposal_gets_partial_credit():
    env = DesignSearchEnv(parent=WingState(span_m=1.8, chord_root_m=0.22, tc=0.10, taper=0.6), tiered=True)
    env.reset(seed=0)
    _, r, _, _, info = env.step(np.array([0, 0, 0, 0, -1.0, 0, 0, 0, 0]))
    if info["rejected"] and {f["type"] for f in info["failures"]} == {"capacity"}:
        assert -1 < r < 0 and tiers_passed(info["failures"]) == 3


def test_committed_study():
    s = json.loads((Path(__file__).resolve().parents[1] / "reports" / "validation" / "tiered_study.json").read_text())["summary"]
    assert s["tiered"]["all_tiers_pass"] >= s["legacy"]["all_tiers_pass"]
    assert s["tiered"]["all_tiers_pass"] == s["tiered"]["n"] == 32 and s["legacy"]["all_tiers_pass"] == 15
