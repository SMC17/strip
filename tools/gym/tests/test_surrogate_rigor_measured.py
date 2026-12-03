"""Measured-polar (UIUC LSAT) surrogate rigor: filters, grouping, slope pairs, protocol smoke, committed report.

The LSAT cache is git-ignored GPL data; tests that need it skip when it is absent. The committed-report
consistency test and the synthetic tests always run.
"""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from strip_uas_v0 import surrogate_rigor_measured as sm
from strip_uas_v0 import validation as V

ROOT = Path(__file__).resolve().parents[1]
needs_cache = pytest.mark.skipif(not V.lsat_available(), reason="UIUC LSAT cache absent (data/fetch/fetch_strip_data.py)")


def _polar(name="X", comment="clean", Re=2e5, tripped=False):
    a = np.array([0.0, 2.0, 4.0, 6.0, 8.0, 10.0])
    return V.Polar(airfoil=name, source="synthetic", Re=Re, alpha=a, cl=0.1 * a + 0.2 - 0.002 * a**2, cd=0.01 + 0.0005 * a,
                   coords=np.zeros((3, 2)), tripped=tripped, meta={"comment": comment})


def test_family_of_merges_variants_and_flap_suffixes():
    assert sm.family_of("E387 (A)") == ("E387", "E") == sm.family_of("E387 (E)")
    assert sm.family_of("W1011-20") == ("W1011", "W") == sm.family_of("W1011-30")
    assert sm.family_of("SG6042") == ("SG6042", "SG")
    assert sm.family_of("M06-13-128 (B)")[1] == "M"
    assert sm.family_of("FX 63-137 (C)")[0] == sm.family_of("FX 63-137 (B)")[0]


@pytest.mark.parametrize("comment,ok", [
    ("clean", True), ("Clean, Flap = 0°", True), ("flap = 0 degs: clean", True),
    ("clean, LE flap = 0 degs, TE flap = 0 degs", True),
    ("clean, flap = 2.5 degs", False), ("clean, LE flap = -3 degs, TE flap = -2.5 degs", False),
    ("Re = 300,000: clean & plain trip (h = 0.006\") @ x/c = 5%", False), ("clean & zigzag trip Type C", False)])
def test_clean_polar_filter(comment, ok):
    assert sm.clean_polar(_polar(comment=comment)) is ok
    assert not sm.clean_polar(_polar(tripped=True))


def test_dataset_applies_band_attached_mask_and_units(monkeypatch):
    monkeypatch.setattr(V, "_geom", lambda p: (0.1, 0.03))
    ps = [_polar("A (B)"), _polar("A (C)", Re=2.5e5), _polar("B", Re=5e4), _polar("C", comment="clean, flap = 5")]
    d = sm.dataset(ps)
    assert set(d["airfoil"]) == {"A"}  # variants merge; out-of-band Re and deflected-flap polars are dropped
    assert d["X"].shape[1] == len(sm.FEATURES)
    assert np.allclose(d["X"][:, 3], np.log10(np.where(d["polar"] == 0, 2e5, 2.5e5)))
    p = ps[0]
    keep = p.attached_mask  # C_l peaks at alpha = 25 deg here, so all points are attached
    assert len(d["y"]["CL"]) == 2 * keep.sum() and np.allclose(d["y"]["CD_x100"][:keep.sum()], p.cd[keep] * 100)


def test_slope_pairs_and_sensitivity_on_synthetic_linear_data():
    a = np.arange(0, 10, 1.5)
    X = np.c_[np.full_like(a, .1), np.full_like(a, .02), a, np.full_like(a, 5.3)]
    d = {"X": X, "y": {"CL": 0.11 * a}, "polar": np.zeros(len(a), int)}
    ia, ib = sm.slope_pairs(d)
    assert len(ia) == len(a) - 1 and np.allclose(X[ib, 2] - X[ia, 2], 1.5)
    sens, n = sm.make_sens(d, "CL")

    class Lin:
        def __init__(self, k): self.k = k
        def predict(self, Z): return self.k * Z[:, 2]

    good = sens(Lin(0.11), np.arange(len(a)))
    bad = sens(Lin(-0.11), np.arange(len(a)))
    assert n == len(a) - 1 and good["median_rel_slope_error"] < 1e-9 and good["wrong_sign_share"] == 0
    assert bad["wrong_sign_share"] == 1.0
    assert math.isnan(sens(Lin(0.11), np.array([0]))["median_rel_slope_error"])  # no neighbour pair in the test set


@needs_cache
def test_cache_dataset_has_enough_coverage():
    d = sm.dataset()
    assert d["X"].shape[1] == 4 and len(d["X"]) > 3000
    assert len(set(d["airfoil"])) >= 50 and len(set(d["family"])) >= 20
    assert np.isfinite(d["X"]).all() and (d["y"]["CD_x100"] > 0).all()
    assert 1e5 <= 10 ** d["X"][:, 3].min() and 10 ** d["X"][:, 3].max() <= 5.5e5 * 1.0001
    assert sm.slope_pairs(d)[0].size > 3000


def test_protocol_smoke_small_on_synthetic():
    from strip_uas_v0.surrogate_eval import run_protocol

    rng = np.random.default_rng(0)
    X = rng.uniform(0, 1, (240, 4))
    y = np.sin(3 * X[:, 0]) + X[:, 2]
    g = np.repeat(np.arange(6), 40)
    r = run_protocol(X, y, g, n_train=60, seeds=[0], designs=("random",))
    assert len(r["summary"]["group"]["rmse_by_group"]) == 6


def test_committed_report_is_consistent_and_honest():
    rep = ROOT / "reports" / "validation"
    r = json.loads((rep / "surrogate_rigor_measured.json").read_text())
    assert (rep / "surrogate_rigor_measured.md").read_text() == sm.render_md(r)
    assert set(r["runs"]) == {f"{t}/{g}/n{n}" for t in ("CL", "CD_x100") for g, n in
                              (("airfoil", 400), ("family", 400), ("airfoil", 1500))}
    assert r["n_points"] > 3000 and r["n_airfoils"] >= 50 and len(r["seeds"]) == 5
    assert "GPL" in r["data"]
    # the report must carry the untrained references and must not hide that the oracle can beat the 400-row C_d surrogate
    assert {"mean_predictor", "gym_section", "neuralfoil_small"} <= set(r["baselines"])
    # no row-level measured data in the committed artifact
    assert "alpha" not in json.dumps(r["runs"]) and len(json.dumps(r)) < 200_000
