"""Spar-depth floor and battery-volume floor: minimum t/c for the root bending moment (published bases + labelled conventions).

Load (published values, applied to a small UAS *by convention*):
* limit load factor n = 3.8 — 14 CFR 23.337(a)(1) normal category (pre-Amendment 64; the formula
  2.1 + 24000/(W+10000) caps at 3.8 for light aircraft);
* factor of safety 1.5 — 14 CFR 23.303, so n_ult = 5.7;
* elliptic span loading: each semi-span carries W/2 at a centroid 4/(3*pi) * b/2 from the root.

Section (conventions, labelled):
* two spar caps of width ``CAP_WIDTH_FRAC`` * c_root at the root, each at most ``CAP_DEPTH_FRAC``
  of the available depth h = ``DEPTH_EFF`` * (t/c) * c_root, cap centroids 0.8 h apart;
  so M <= sigma * (w * 0.2 h) * 0.8 h = 0.16 sigma w h^2.

Material (published): Sitka spruce, compression parallel to grain, 12 % MC: 38.7 MPa
(USDA FPL Wood Handbook, FPL-GTR-190, 2010, Table 5-3a). Wood caps are the conservative
small-UAS case; a carbon spar raises the allowable ~20x and the floor drops ~4.5x.

Mass: 5 kg, the same convention as ``mission.Mission``. Not FAA / ASTM conformance; an
exploratory feasibility floor only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from .wing import WingState

G = 9.80665
N_LIMIT = 3.8  # 14 CFR 23.337(a)(1)
FACTOR_OF_SAFETY = 1.5  # 14 CFR 23.303
MATERIALS = {"sitka_spruce": 38.7e6}  # Pa, Wood Handbook FPL-GTR-190 Table 5-3a
CAP_WIDTH_FRAC = 0.15  # convention
CAP_DEPTH_FRAC = 0.20  # convention
DEPTH_EFF = 0.85  # convention: usable depth / max section thickness at the spar
MASS_KG = 5.0  # convention (mission.Mission default)


@dataclass(frozen=True)
class SparCheck:
    root_moment_nm: float
    depth_required_m: float
    tc_required: float
    tc: float
    feasible: bool

    def to_dict(self) -> dict[str, Any]:
        return {"root_moment_nm": self.root_moment_nm, "depth_required_m": self.depth_required_m,
                "tc_required": self.tc_required, "tc": self.tc, "feasible": self.feasible,
                "basis": "14 CFR 23.337/23.303 loads (convention for UAS); elliptic loading; Wood Handbook spruce; cap geometry convention"}


def root_bending_moment(w: WingState, mass_kg: float = MASS_KG) -> float:
    n_ult = N_LIMIT * FACTOR_OF_SAFETY
    return n_ult * (mass_kg * G / 2.0) * (4.0 / (3.0 * math.pi)) * (w.span_m / 2.0)


def spar_check(w: WingState, mass_kg: float = MASS_KG, material: str = "sitka_spruce") -> SparCheck:
    m = root_bending_moment(w, mass_kg)
    sigma = MATERIALS[material]
    width = CAP_WIDTH_FRAC * w.chord_root_m
    k = CAP_DEPTH_FRAC * (1.0 - CAP_DEPTH_FRAC)  # 0.16
    h_req = math.sqrt(m / (k * sigma * max(width, 1e-6)))
    tc_req = h_req / (DEPTH_EFF * max(w.chord_root_m, 1e-6))
    return SparCheck(m, h_req, tc_req, w.tc, w.tc >= tc_req)


# ---------------------------------------------------------------- internal-volume floor
# Battery-in-wing volume floor (labelled conventions on published geometry):
# * cell (published): Panasonic NCR18650B, max 48.5 g, max D 18.5 mm x H 65.3 mm (Panasonic datasheet
#   ver. 13.11 R1); each cell occupies its bounding box D^2 H (square packing, convention);
# * battery mass = BATTERY_MASS_FRAC x MASS_KG (convention: 30 % of a 5 kg electric UAS);
# * bay (convention): between 0.15 c and 0.60 c (behind the front spar, ahead of the rear spar), over the
#   inboard 80 % of each semi-span, height = DEPTH_EFF x the smaller NACA 4-digit thickness at the bay ends
#   (NACA thickness equation, Abbott & von Doenhoff 1959 eq. 6.2); a station counts only where that height
#   is at least one cell diameter (cells must physically fit).
CELL = {"name": "Panasonic NCR18650B", "mass_kg": 0.0485, "d_m": 0.0185, "h_m": 0.0653}
BATTERY_MASS_FRAC = 0.30  # convention
BAY_X = (0.15, 0.60)  # convention, x/c
BAY_SPAN_FRAC = 0.80  # convention, inboard fraction of each semi-span


def naca4_thickness_ratio(x: float) -> float:
    """Local thickness / max thickness of the NACA 4-digit thickness form at x/c (open TE)."""
    # y_t / t = 5 (0.2969 sqrt(x) - 0.1260 x - 0.3516 x^2 + 0.2843 x^3 - 0.1015 x^4); full thickness = 2 y_t
    return 10.0 * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1015 * x**4)


_BAY_HEIGHT_RATIO = min(naca4_thickness_ratio(BAY_X[0]), naca4_thickness_ratio(BAY_X[1]))


@dataclass(frozen=True)
class VolumeCheck:
    volume_required_m3: float
    volume_available_m3: float
    n_cells: int
    tc_required: float
    tc: float
    feasible: bool

    def to_dict(self) -> dict[str, Any]:
        return {"volume_required_m3": self.volume_required_m3, "volume_available_m3": self.volume_available_m3,
                "n_cells": self.n_cells, "tc_required": self.tc_required, "tc": self.tc, "feasible": self.feasible,
                "basis": f"{CELL['name']} datasheet cell, battery {BATTERY_MASS_FRAC:.0%} of {MASS_KG} kg (convention), "
                         f"bay {BAY_X[0]}-{BAY_X[1]} c over inboard {BAY_SPAN_FRAC:.0%} span (convention), NACA 4-digit thickness"}


def battery_volume_required(mass_kg: float = MASS_KG) -> tuple[int, float]:
    n = math.ceil(BATTERY_MASS_FRAC * mass_kg / CELL["mass_kg"] - 1e-9)
    return n, n * CELL["d_m"] ** 2 * CELL["h_m"]


def bay_volume(w: WingState, tc: float | None = None, n: int = 200) -> float:
    """Usable bay volume of both semi-spans [m^3] (stations shallower than one cell diameter excluded)."""
    t = w.tc if tc is None else tc
    half = BAY_SPAN_FRAC * w.span_m / 2.0
    if half <= 0:
        return 0.0
    ys = (np.arange(n) + 0.5) * half / n
    c = w.chord_root_m * (1.0 - (1.0 - w.taper) * ys / (w.span_m / 2.0))
    h = DEPTH_EFF * _BAY_HEIGHT_RATIO * t * c
    a = np.where(h >= CELL["d_m"], (BAY_X[1] - BAY_X[0]) * c * h, 0.0)
    return float(2.0 * a.sum() * half / n)


def volume_check(w: WingState, mass_kg: float = MASS_KG) -> VolumeCheck:
    ncell, v_req = battery_volume_required(mass_kg)
    v_av = bay_volume(w)
    lo, hi = 0.0, 1.0
    if bay_volume(w, hi) < v_req:
        tc_req = math.inf
    else:
        for _ in range(40):  # bay volume is monotone in t/c
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if bay_volume(w, mid) < v_req else (lo, mid)
        tc_req = hi
    return VolumeCheck(v_req, v_av, ncell, tc_req, w.tc, v_av >= v_req)
