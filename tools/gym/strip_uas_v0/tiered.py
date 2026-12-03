"""Feasibility-first tiered reward (PhyCAD-style; domain-neutral).

Canonical copy: SMC17/yard ``tools/gym/yard_sea_v0/tiered.py``; vendored byte-for-byte in
SMC17/strip (SHA-256 pinned in ``tests/test_shared_sync.py``).

Hard tiers are checked in order; quality only counts once *every* hard tier passes::

    k = number of leading tiers with no typed failure of that tier's types
    reward = -1 + (k + p) / K                 if k < K      (in [-1, 0))
    reward = 0.5 * (1 + tanh(quality / s))    if k == K     (in (0, 1))

where ``p`` in [0, 1) is optional progress inside the failing tier (e.g. freeboard / required
freeboard), so a search gets a gradient toward feasibility instead of a flat penalty. Any design
that clears all hard tiers outranks any design that does not, a design that
clears more leading tiers outranks one that clears fewer, and quality (any real number,
e.g. a relative improvement vs the parent) is squashed into (0, 1) without changing its
order. Failure types come from ``failures.py``.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Mapping, Sequence

from .failures import TypedFailure

SCHEMA = "shared.tiered_reward.v1"
DEFAULT_TIERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("valid_number", ("mesh", "divergence", "nonfinite", "timeout", "oracle_unavailable")),
    ("constraints", ("constraint",)),
    ("stability", ("stability",)),
    ("capacity", ("capacity",)),
    ("envelope", ("envelope", "fidelity_mismatch")),
)


def _types(failures: Iterable[Mapping[str, Any] | TypedFailure]) -> set[str]:
    return {f.type if isinstance(f, TypedFailure) else str(f["type"]) for f in failures}


def tiers_passed(failures: Iterable[Mapping[str, Any] | TypedFailure],
                 tiers: Sequence[tuple[str, Sequence[str]]] = DEFAULT_TIERS) -> int:
    ts = _types(failures)
    k = 0
    for _name, types in tiers:
        if ts & set(types):
            break
        k += 1
    return k


def tiered_reward(failures: Iterable[Mapping[str, Any] | TypedFailure], quality: float | None, *,
                  tiers: Sequence[tuple[str, Sequence[str]]] = DEFAULT_TIERS,
                  quality_scale: float = 1.0,
                  progress: Mapping[str, float] | None = None) -> dict[str, Any]:
    fl = list(failures)
    K = len(tiers)
    k = tiers_passed(fl, tiers)
    q_ok = quality is not None and math.isfinite(float(quality))
    if k == K and not q_ok:
        k = 0  # every hard tier passed but no finite quality: treat as no valid number
    p = 0.0
    if k < K and progress:
        v = progress.get(tiers[k][0])
        if v is not None and math.isfinite(float(v)):
            p = min(max(float(v), 0.0), 0.999)
    if k < K:
        r = -1.0 + (k + p) / K
    else:
        # clamp so float saturation of tanh never lets a feasible design tie an infeasible one
        r = min(max(0.5 * (1.0 + math.tanh(float(quality) / quality_scale)), 1e-9), 1.0 - 1e-9)
    return {"schema": SCHEMA, "reward": float(r), "tiers_passed": k, "n_tiers": K,
            "failed_tier": None if k == K else tiers[k][0],
            "tier_names": [t[0] for t in tiers], "quality": float(quality) if q_ok else None,
            "quality_scale": quality_scale, "tier_progress": p}
