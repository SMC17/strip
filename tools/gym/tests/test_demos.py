"""Demos run end to end and reproduce their committed numbers (demos/results/*/summary.json)."""
import json
from pathlib import Path

import pytest

pytest.importorskip("matplotlib")

ROOT = Path(__file__).resolve().parents[1] / "demos" / "results"


@pytest.fixture
def tmp_results(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMOS_RESULTS_DIR", str(tmp_path))
    monkeypatch.setenv("DEMOS_SHOWCASE_DIR", "")
    return tmp_path


def _same(a, b, path=""):
    if isinstance(a, dict):
        assert set(a) == set(b), path
        for k in a:
            _same(a[k], b[k], f"{path}/{k}")
    elif isinstance(a, list):
        assert len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b)):
            _same(x, y, f"{path}[{i}]")
    elif isinstance(a, float):
        assert a == pytest.approx(b, rel=1e-6, abs=1e-9), path  # NeuralFoil floats may differ in the last bits across BLAS builds
    else:
        assert a == b, path


@pytest.mark.parametrize("mod, files", [
    ("wing_search", ["progress.png", "tradeoff.png", "planform.png", "report.md", "evidence.jsonl", "summary.json"]),
    ("validation_ladson", ["ladson_polars.png", "re_bands.png", "report.md", "evidence.jsonl",
                           "summary.json"]),
    ("grader_release", ["grader_matrix.png", "report.md", "evidence.jsonl", "summary.json"]),
])
def test_demo_reproduces(tmp_results, mod, files):
    # Subprocess: wing_search forks a worker pool, which deadlocks inside a pytest process that has
    # already loaded torch / NeuralFoil threads.
    import os
    import subprocess
    import sys

    env = {**os.environ, "DEMOS_RESULTS_DIR": str(tmp_results), "DEMOS_SHOWCASE_DIR": ""}
    subprocess.run([sys.executable, "-m", f"demos.{mod}"], cwd=ROOT.parents[1], env=env, check=True,
                   capture_output=True, timeout=600)
    for f in files:
        assert (tmp_results / mod / f).stat().st_size > 0, f
    _same(json.loads((tmp_results / mod / "summary.json").read_text()), json.loads((ROOT / mod / "summary.json").read_text()))
    for line in (tmp_results / mod / "evidence.jsonl").read_text().splitlines():
        json.loads(line)


def test_committed_headline_numbers():
    w = json.loads((ROOT / "wing_search" / "summary.json").read_text())["summary"]
    assert w["trim_cl+tiered"]["all_tiers_pass"] == w["trim_cl+tiered"]["n"]
    assert w["trim_cl+tiered"]["median_trimmed_LD_gain_passing"] > 0
    assert w["fixed_alpha"]["median_fixed_alpha_LD_gain"] > 0 > w["fixed_alpha"]["median_trimmed_LD_gain_all"]
    assert w["trim_cl"]["all_tiers_pass"] < w["trim_cl+tiered"]["all_tiers_pass"]
    v = json.loads((ROOT / "validation_ladson" / "summary.json").read_text())
    assert v["ladson_live"]["neuralfoil_xlarge"]["within_criterion"]
    assert not v["committed_by_band"]["gym_section"]["2e+05-6e+05"]["validated"]
    gr = json.loads((ROOT / "grader_release" / "summary.json").read_text())
    assert gr["offline_replay"]["passed"] and not gr["signature_only"]["passed"] and not gr["trust_self_report"]["passed"]
