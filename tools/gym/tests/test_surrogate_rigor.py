"""Strip surrogate-of-oracle rigor study: grid, oracle slopes, protocol smoke, committed report."""
import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("neuralfoil")

from strip_uas_v0 import surrogate_rigor as sr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def data():
    return sr.dataset()


def test_grid_shape_and_families(data):
    X = data["X"]
    assert X.shape == (4446, 5)
    assert sorted(set(X[:, 1])) == list(sr.CAMBERS)
    assert set(X[X[:, 1] == 0.0][:, 2]) == {0.4}  # camber position is meaningless at m = 0
    assert np.isfinite(data["y"]["CL"]).all() and np.isfinite(data["y"]["CD_x100"]).all()


def test_oracle_slopes_are_physical_for_lift(data):
    sl = sr.oracle_slopes(data["X"])
    assert 0.08 < np.median(sl["alpha_deg"]["CL"]) < 0.13  # ≈ 2π per rad ≈ 0.11 per degree
    assert np.median(sl["camber"]["CL"]) > 5  # camber raises C_l at fixed alpha
    # stencil is clipped to the design-space box, never outside it
    lo, hi = sr._stencil(data["X"], "camber")
    assert lo[:, 1].min() >= 0.0 and hi[:, 1].max() <= 0.06 + 1e-12 and (hi[:, 1] > lo[:, 1]).all()


def test_protocol_smoke_small(data):
    sub = {"X": data["X"][::6], "y": {"CL": data["y"]["CL"][::6]}}
    r = sr.run(seeds=range(1), n_train=120, d=sub)
    run = r["runs"]["CL/camber"]
    assert set(run["summary"]) >= {"random", "group", "group_over_random_rmse"}
    assert len(run["summary"]["group"]["rmse_by_group"]) == 7
    assert run["sensitivity"]["camber"]["group"]["wrong_sign_share"]["n"] >= 1


def test_committed_report_is_consistent_and_honest():
    r = json.loads((ROOT / "reports" / "validation" / "surrogate_rigor.json").read_text())
    assert (ROOT / "reports" / "validation" / "surrogate_rigor.md").read_text() == sr.render_md(r)
    assert r["n_points"] == 4446 and len(r["seeds"]) == 5 and set(r["runs"]) == {
        f"{t}/{g}" for t in ("CL", "CD_x100") for g in ("camber", "thickness")}
    for k, run in r["runs"].items():
        g = run["summary"]["group"]["rmse_by_group"]
        # the report's headline caveat: the worst held-out family (an edge) is clearly worse than a random split says
        assert max(g.values()) > 1.5 * run["summary"]["random"]["rmse"]["mean"], k
    cd = r["runs"]["CD_x100/camber"]["sensitivity"]["camber"]["group"]
    assert cd["wrong_sign_share"]["mean"] > 0.1  # drag sensitivity w.r.t. camber is NOT reproduced; keep that visible
    assert r["runs"]["CL/camber"]["sensitivity"]["camber"]["group"]["wrong_sign_share"]["mean"] < 0.02
