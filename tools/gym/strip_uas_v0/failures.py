"""Typed failures and separate validity / quality metrics (domain-neutral).

Canonical copy: SMC17/yard ``tools/gym/yard_sea_v0/failures.py``; vendored byte-for-byte in
SMC17/strip ``tools/gym/strip_uas_v0/failures.py`` (SHA-256 pinned in both repos'
``tests/test_shared_sync.py``).

Every evaluation that does not produce a usable number gets one or more *typed* failures
instead of a bare ``-1``. Types (``FAILURE_TYPES``):

* ``mesh``               — geometry/mesh generation or mesh-quality check failed
* ``divergence``         — solver ran but did not converge / did not settle / crashed
* ``nonfinite``          — oracle returned NaN / inf
* ``timeout``            — oracle exceeded its time budget
* ``oracle_unavailable`` — oracle not installed / binary does not load
* ``constraint``         — hard geometric / parametric constraint violated
* ``stability``          — hydrostatic / static-stability floor violated
* ``capacity``           — capacity floor violated (freeboard, internal volume, spar depth)
* ``envelope``           — number lies outside the oracle's declared method range
* ``fidelity_mismatch``  — compared against a baseline evaluated at another fidelity
* ``claim``              — a "done" claim failed re-measurement

``validity_quality_report`` keeps the two questions apart (WingBench-style): *how often is
an evaluation valid at all* (validity rate with a Wilson interval, failure histogram by
type) and *how good are the valid ones* (quality statistics over valid rows only). The two
are never folded into one number.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

SCHEMA = "shared.failures.v1"
FAILURE_TYPES = (
    "mesh", "divergence", "nonfinite", "timeout", "oracle_unavailable",
    "constraint", "stability", "capacity", "envelope", "fidelity_mismatch", "claim",
)
# Failures that mean "no number was produced" (as opposed to "a number violates a rule").
VALIDITY_TYPES = ("mesh", "divergence", "nonfinite", "timeout", "oracle_unavailable")


@dataclass(frozen=True)
class TypedFailure:
    type: str
    code: str
    detail: str = ""
    source: str = ""

    def __post_init__(self) -> None:
        if self.type not in FAILURE_TYPES:
            raise ValueError(f"unknown failure type {self.type!r}")

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, "code": self.code, "detail": self.detail, "source": self.source}


Rule = tuple[str, str]  # (regex searched in the code, failure type)


def classify_code(code: str, rules: Sequence[Rule], default: str = "constraint") -> str:
    """Type of a violation / check / skip-reason code: first matching rule wins."""
    for pat, typ in rules:
        if re.search(pat, code):
            return typ
    return default


def typed(codes: Iterable[str], rules: Sequence[Rule], *, source: str, default: str = "constraint") -> list[TypedFailure]:
    out = []
    for c in codes:
        code, _, detail = str(c).partition(":")
        out.append(TypedFailure(classify_code(code, rules, default), code, detail, source))
    return out


def failure_types(failures: Iterable[Mapping[str, Any] | TypedFailure]) -> set[str]:
    return {f.type if isinstance(f, TypedFailure) else str(f["type"]) for f in failures}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for k successes in n trials."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def _quantile(xs: Sequence[float], q: float) -> float:
    s = sorted(xs)
    if not s:
        return math.nan
    pos = q * (len(s) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def validity_quality_report(rows: Iterable[Mapping[str, Any]], *, higher_is_better: bool = True) -> dict[str, Any]:
    """Separate validity and quality metrics.

    Each row: ``{"failures": [typed failure dicts], "quality": float | None, ...}``. A row is
    *valid* when it has no failures and a finite quality. Quality statistics use valid rows only.
    """
    rows = list(rows)
    n = len(rows)
    counts = {t: 0 for t in FAILURE_TYPES}
    first = {t: 0 for t in FAILURE_TYPES}
    valid_q: list[float] = []
    for r in rows:
        fs = list(r.get("failures") or [])
        ts = [f.type if isinstance(f, TypedFailure) else str(f["type"]) for f in fs]
        for t in set(ts):
            counts[t] += 1
        if ts:
            first[ts[0]] += 1
        q = r.get("quality")
        if not ts and q is not None and math.isfinite(float(q)):
            valid_q.append(float(q))
    k = len(valid_q)
    lo, hi = wilson(k, n)
    best = (max(valid_q) if higher_is_better else min(valid_q)) if valid_q else None
    return {
        "schema": SCHEMA,
        "validity": {"n": n, "n_valid": k, "rate": (k / n) if n else None, "wilson95": [lo, hi],
                     "rows_with_failure_type": {t: c for t, c in counts.items() if c},
                     "first_failure_type": {t: c for t, c in first.items() if c},
                     "no_number_rate": (sum(1 for r in rows if failure_types(r.get("failures") or []) & set(VALIDITY_TYPES)) / n) if n else None},
        "quality_valid_only": {"n": k, "higher_is_better": higher_is_better,
                               "mean": (sum(valid_q) / k) if k else None,
                               "median": _quantile(valid_q, 0.5) if k else None,
                               "p10": _quantile(valid_q, 0.1) if k else None,
                               "p90": _quantile(valid_q, 0.9) if k else None,
                               "best": best},
        "notes": "Validity and quality are reported separately; invalid rows never enter quality.",
    }
