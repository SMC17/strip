"""Impact of the battery-volume floor on the L0-feasible design space (Sobol sample).

Run: ``python -m strip_uas_v0.volume_floor_impact`` -> reports/validation/volume_floor_impact.{json,md}
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.stats import qmc

from . import wing as W
from .structure import spar_check, volume_check
from .wing import WingState

OUT = Path(__file__).resolve().parents[1] / "reports" / "validation"


def sample(n: int = 4096, seed: int = 0) -> list[WingState]:
    lo = [W.SPAN_MIN_M, W.CROOT_MIN_M, W.TAPER_MIN, W.SWEEP_MIN, W.TC_MIN]
    hi = [W.SPAN_MAX_M, W.CROOT_MAX_M, W.TAPER_MAX, W.SWEEP_MAX, W.TC_MAX]
    u = qmc.scale(qmc.Sobol(5, seed=seed).random(n), lo, hi)
    return [WingState(span_m=a, chord_root_m=b, taper=c, sweep_deg=d, tc=e) for a, b, c, d, e in u]


def run(n: int = 4096, seed: int = 0) -> dict:
    ws = sample(n, seed)
    geo = [w for w in ws if W.AR_MIN <= w.aspect_ratio() <= W.AR_MAX]
    spar = [w for w in geo if spar_check(w).feasible]
    both = [w for w in spar if volume_check(w).feasible]
    vol_only_fail = [w for w in spar if not volume_check(w).feasible]
    out = {
        "label": "volume_floor_impact_v0", "n_sampled": n, "sobol_seed": seed,
        "n_aspect_ratio_ok": len(geo), "n_spar_ok": len(spar), "n_spar_and_volume_ok": len(both),
        "share_removed_by_volume_floor": (len(vol_only_fail) / len(spar)) if spar else None,
        "median_span_removed_m": float(np.median([w.span_m for w in vol_only_fail])) if vol_only_fail else None,
        "median_area_removed_m2": float(np.median([w.area_m2() for w in vol_only_fail])) if vol_only_fail else None,
        "median_area_kept_m2": float(np.median([w.area_m2() for w in both])) if both else None,
        "notes": "Convention-based floor (30% battery mass fraction, 0.15-0.60c bay, 80% span); "
                 "removes small/thin wings that cannot house the pack. Not a structural or certification check.",
    }
    return out


def main() -> None:
    r = run()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "volume_floor_impact.json").write_text(json.dumps(r, indent=2) + "\n")
    md = ["# Battery-volume floor: design-space impact", "",
          f"Sobol sample of {r['n_sampled']} wings over span/root chord/taper/sweep/t/c (seed {r['sobol_seed']}).", "",
          "| stage | wings |", "|---|---|",
          f"| aspect ratio in band | {r['n_aspect_ratio_ok']} |",
          f"| + spar-depth floor | {r['n_spar_ok']} |",
          f"| + battery-volume floor | {r['n_spar_and_volume_ok']} |", "",
          f"Share of spar-feasible wings removed by the volume floor: **{r['share_removed_by_volume_floor']:.1%}** "
          f"(median area removed {r['median_area_removed_m2']:.3f} m², kept {r['median_area_kept_m2']:.3f} m²).", "",
          r["notes"], ""]
    (OUT / "volume_floor_impact.md").write_text("\n".join(md))
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
