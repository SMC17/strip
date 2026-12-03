"""Strip rules for typed failures (``failures.py``) on evidence packs and teacher results."""

from __future__ import annotations

import math
from typing import Any, Mapping

from .failures import Rule, TypedFailure, typed

RULES: tuple[Rule, ...] = (
    (r"^stability\b", "stability"),
    (r"tc_below_spar_depth_floor|wing_volume_below_battery_floor", "capacity"),
    (r"(?i)mesh|degen|\bstl|vsp3_export", "mesh"),
    (r"(?i)diverg|not_converged|run_error|nonzero_exit", "divergence"),
    (r"(?i)timeout|timed_out", "timeout"),
    (r"(?i)not_available|unavailable|not_installed|no_binary|loader|load_error", "oracle_unavailable"),
    (r"_finite$", "nonfinite"),
    (r"fidelity", "fidelity_mismatch"),
    (r"^(CD_plausible|CL_not_clamped|alpha_in_attached_band|Re_in_range)|CL_req_outside|trim_not|mission_", "envelope"),
    (r"_out_of_band|non_positive|geometry_model_outside", "constraint"),
)


def classify_pack(pack: Mapping[str, Any]) -> list[TypedFailure]:
    """Typed failures for one strip step / claim evidence pack (empty list = valid)."""
    out: list[TypedFailure] = []
    mon = pack.get("monitor") or {}
    if mon and not mon.get("allow", True):
        out += typed(mon.get("reason_codes") or [], RULES, source="monitor")
    aero = pack.get("aero")
    if mon.get("allow", True) and isinstance(aero, Mapping):
        for k in ("CL", "CD", "LD"):
            v = aero.get(k)
            if v is None or not math.isfinite(float(v)):
                out.append(TypedFailure("nonfinite", f"{k}_finite", str(v), "oracle"))
    seen = {(f.type, f.code) for f in out}
    acc = pack.get("acceptance") or {}
    out += [f for f in typed(acc.get("failed_checks") or [], RULES, source="acceptance", default="envelope")
            if (f.type, f.code) not in seen]
    ms = pack.get("mission")
    if isinstance(ms, Mapping) and ms.get("accepted") is False:
        for p in ms.get("points", []):
            if not p.get("credited"):
                c = p.get("child") or {}
                out.append(TypedFailure("envelope", f"mission_point_not_credited", f"{p.get('name')}:{c.get('reason', '')}", "mission"))
    if pack.get("type") == "claim":
        l0 = pack.get("l0") or {}
        if not l0.get("feasible", True):
            out += typed(l0.get("violations") or [], RULES, source="l0")
        if not pack.get("accepted", True):
            out += [TypedFailure("claim", r.split(":", 1)[0], r.partition(":")[2][:200], "claim") for r in pack.get("reasons", [])]
    return out


def classify_teacher(result: Mapping[str, Any] | None, *, keys: tuple[str, ...] = ("CL", "CD")) -> list[TypedFailure]:
    """Typed failures for a VSPAERO / OpenVSP / JSBSim teacher result dict."""
    r = dict(result or {})
    if r.get("skipped"):
        return typed([str(r.get("skip_reason") or "skipped")], RULES, source=str(r.get("teacher") or "teacher"),
                     default="oracle_unavailable")
    out = []
    for k in keys:
        v = r.get(k)
        if v is None or not (isinstance(v, (int, float)) and math.isfinite(float(v))):
            out.append(TypedFailure("nonfinite", f"{k}_finite", str(v), str(r.get("teacher") or "teacher")))
    return out
