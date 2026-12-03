"""Typed failures + validity/quality separation (shared module + strip rules)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from strip_uas_v0.env import DesignSearchEnv
from strip_uas_v0.failures import FAILURE_TYPES, classify_code, validity_quality_report
from strip_uas_v0.failures_strip import RULES, classify_pack, classify_teacher
from strip_uas_v0.wing import WingState


@pytest.mark.parametrize("code,typ", [
    ("AR_out_of_band", "constraint"), ("tc_below_spar_depth_floor", "capacity"),
    ("wing_volume_below_battery_floor", "capacity"), ("stability:static_margin_in_band", "stability"),
    ("CD_finite", "nonfinite"), ("alpha_in_attached_band", "envelope"), ("fidelity_matches_parent", "fidelity_mismatch"),
    ("vspaero_not_available", "oracle_unavailable"), ("run_error:CalledProcessError", "divergence"),
    ("degengeom_mesh_failed", "mesh"), ("CL_req_outside_alpha_band", "envelope"),
])
def test_strip_rules(code, typ):
    assert classify_code(code, RULES) == typ


def test_teacher_skip_typed():
    assert classify_teacher({"skipped": True, "skip_reason": "vspaero_not_available"})[0].type == "oracle_unavailable"
    assert classify_teacher({"CL": 0.4, "CD": float("nan")})[0].type == "nonfinite"


def test_env_packs_and_claims_carry_failures():
    env = DesignSearchEnv(max_steps=3, reward_mode="trim_cl")
    env.reset(seed=0)
    _, _, _, _, info = env.step(np.zeros(9))
    assert info["failures"] == []
    v = env.claim_done({"LD": 1e6})
    assert any(f["type"] == "claim" for f in v["failures"])


def test_capacity_failure_from_monitor():
    env = DesignSearchEnv(parent=WingState(span_m=1.7, chord_root_m=0.21, tc=0.095, taper=0.6), max_steps=3)
    env.reset(seed=0)
    _, r, _, _, info = env.step(np.array([0, 0, 0, 0, -1.0, 0, 0, 0, 0]))
    if info["rejected"]:
        assert r == -1.0 and {f["type"] for f in info["failures"]} <= set(FAILURE_TYPES)


def test_committed_report():
    rep = json.loads((Path(__file__).resolve().parents[1] / "reports" / "validation" / "validity_quality.json").read_text())
    for v in rep["runs"].values():
        assert 0 < v["validity"]["rate"] <= 1 and v["validity"]["n"] > 0
    assert validity_quality_report([])["validity"]["rate"] is None
