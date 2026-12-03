"""Battery-in-wing internal-volume floor (structure.volume_check) and its L0 hook."""
from __future__ import annotations

import math

import pytest

from strip_uas_v0 import structure as st
from strip_uas_v0.wing import WingState, evaluate_l0


def test_published_cell_constants():
    # Panasonic NCR18650B datasheet maxima (mass 48.5 g, D 18.5 mm, H 65.3 mm)
    assert st.CELL["mass_kg"] == pytest.approx(0.0485)
    assert st.CELL["d_m"] == pytest.approx(0.0185)
    assert st.CELL["h_m"] == pytest.approx(0.0653)


def test_naca_thickness_form_peaks_near_030c():
    xs = [i / 200 for i in range(1, 200)]
    peak = max(xs, key=st.naca4_thickness_ratio)
    assert 0.28 <= peak <= 0.32
    assert st.naca4_thickness_ratio(0.30) == pytest.approx(1.0, abs=2e-3)


def test_required_cells_from_mass_convention():
    n, v = st.battery_volume_required(5.0)
    assert n == math.ceil(0.30 * 5.0 / 0.0485)
    assert v == pytest.approx(n * 0.0185**2 * 0.0653)


def test_bay_volume_monotone_in_tc_and_zero_when_cells_do_not_fit():
    w = WingState()
    vols = [st.bay_volume(w, t) for t in (0.06, 0.09, 0.12, 0.15, 0.18)]
    assert all(b >= a for a, b in zip(vols, vols[1:]))
    tiny = WingState(span_m=1.0, chord_root_m=0.1, tc=0.12)  # bay height < one cell diameter
    assert st.bay_volume(tiny) == 0.0


def test_default_wing_feasible_and_tc_required_consistent():
    vc = st.volume_check(WingState())
    assert vc.feasible and vc.tc_required < 0.12
    assert st.bay_volume(WingState(), vc.tc_required) >= vc.volume_required_m3
    assert st.bay_volume(WingState(), vc.tc_required * 0.98) < vc.volume_required_m3


def test_l0_rejects_small_thin_wing_for_volume():
    w = WingState(span_m=1.6, chord_root_m=0.2, tc=0.09, taper=0.6)
    rep = evaluate_l0(w)
    assert any(v.startswith("wing_volume_below_battery_floor") for v in rep.violations)
    assert math.isfinite(rep.metrics["tc_required_volume"]) or rep.metrics["tc_required_volume"] == math.inf


def test_impact_report_committed_and_reproducible():
    import json
    from pathlib import Path

    from strip_uas_v0.volume_floor_impact import run

    rep = json.loads((Path(__file__).resolve().parents[1] / "reports" / "validation" / "volume_floor_impact.json").read_text())
    fresh = run(n=rep["n_sampled"], seed=rep["sobol_seed"])
    assert fresh["n_spar_and_volume_ok"] == rep["n_spar_and_volume_ok"]
    assert 0.0 < rep["share_removed_by_volume_floor"] < 1.0
