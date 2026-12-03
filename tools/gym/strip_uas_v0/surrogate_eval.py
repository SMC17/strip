"""Surrogate evaluation rigor (domain-neutral): family hold-out, seed and sampling spread,
sensitivity mismatch.

Canonical copy: SMC17/yard ``tools/gym/yard_sea_v0/surrogate_eval.py``; vendored byte-for-byte in
SMC17/strip (SHA-256 pinned in ``tests/test_shared_sync.py``).

A single random-split error number hides three things this module reports separately:

* **Family hold-out.** Random splits put sibling designs (same hull / airfoil family) on both sides,
  so they measure interpolation. ``group_splits`` holds out whole families (leave-one-group-out).
* **Spread.** Each configuration is re-trained over several seeds (initialisation + subsample) and
  several training-set *sampling designs* (``random``, ``maximin``, ``sobol_nearest``); the report
  gives mean, sd, min and max instead of one number.
* **Sensitivity mismatch.** Low error on values does not mean the response to an input is right.
  ``sensitivity_mismatch`` compares surrogate slopes with reference slopes (an oracle's finite
  difference, or measured slopes between neighbouring data points): median relative slope error and
  the share with the wrong sign.

The surrogate is a small numpy MLP (one tanh hidden layer, Adam, standardised inputs/outputs), so
results are reproducible from the seed without extra dependencies.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping, Sequence

import numpy as np

SCHEMA = "shared.surrogate_eval.v1"
SAMPLING_DESIGNS = ("random", "maximin", "sobol_nearest")


@dataclass
class MLP:
    hidden: int = 32
    epochs: int = 3000
    lr: float = 3e-3
    l2: float = 1e-4
    seed: int = 0

    def fit(self, X: np.ndarray, y: np.ndarray) -> "MLP":
        X, y = np.asarray(X, float), np.asarray(y, float).reshape(-1)
        self.xm, self.xs = X.mean(0), X.std(0) + 1e-12
        self.ym, self.ys = y.mean(), y.std() + 1e-12
        Z, t = (X - self.xm) / self.xs, (y - self.ym) / self.ys
        rng = np.random.default_rng(self.seed)
        d = X.shape[1]
        p = {"W1": rng.normal(0, 1 / math.sqrt(d), (d, self.hidden)), "b1": np.zeros(self.hidden),
             "w2": rng.normal(0, 1 / math.sqrt(self.hidden), self.hidden), "b2": np.zeros(1)}
        m = {k: np.zeros_like(v) for k, v in p.items()}
        v = {k: np.zeros_like(v) for k, v in p.items()}
        n = len(t)
        for it in range(1, self.epochs + 1):
            H = np.tanh(Z @ p["W1"] + p["b1"])
            e = H @ p["w2"] + p["b2"][0] - t
            gH = np.outer(e, p["w2"]) * (1 - H * H) * (2 / n)
            g = {"W1": Z.T @ gH + self.l2 * p["W1"], "b1": gH.sum(0),
                 "w2": H.T @ e * (2 / n) + self.l2 * p["w2"], "b2": np.array([e.sum() * 2 / n])}
            for k in p:
                m[k] = 0.9 * m[k] + 0.1 * g[k]
                v[k] = 0.999 * v[k] + 0.001 * g[k] ** 2
                p[k] -= self.lr * (m[k] / (1 - 0.9**it)) / (np.sqrt(v[k] / (1 - 0.999**it)) + 1e-8)
        self.p = p
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        Z = (np.asarray(X, float) - self.xm) / self.xs
        return (np.tanh(Z @ self.p["W1"] + self.p["b1"]) @ self.p["w2"] + self.p["b2"][0]) * self.ys + self.ym


def random_split(n: int, test_frac: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    idx = np.random.default_rng(seed).permutation(n)
    k = max(1, int(round(test_frac * n)))
    return np.sort(idx[k:]), np.sort(idx[:k])


def group_splits(groups: Sequence[Any]) -> list[tuple[Any, np.ndarray, np.ndarray]]:
    """Leave-one-group-out: (held-out group, train idx, test idx) for every group."""
    g = np.asarray(groups)
    return [(u, np.where(g != u)[0], np.where(g == u)[0]) for u in sorted(set(g.tolist()))]


def subsample(X: np.ndarray, pool: np.ndarray, n: int, design: str, seed: int) -> np.ndarray:
    """Pick ``n`` training rows from ``pool`` with a sampling design."""
    pool = np.asarray(pool)
    if n >= len(pool):
        return pool
    rng = np.random.default_rng(seed)
    Z = (X[pool] - X[pool].mean(0)) / (X[pool].std(0) + 1e-12)
    if design == "random":
        return np.sort(rng.choice(pool, n, replace=False))
    if design == "maximin":
        chosen = [int(rng.integers(len(pool)))]
        d = np.linalg.norm(Z - Z[chosen[0]], axis=1)
        for _ in range(n - 1):
            j = int(np.argmax(d))
            chosen.append(j)
            d = np.minimum(d, np.linalg.norm(Z - Z[j], axis=1))
        return np.sort(pool[chosen])
    if design == "sobol_nearest":
        import warnings

        from scipy.stats import qmc

        lo, hi = Z.min(0), Z.max(0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # n need not be a power of 2 here
            pts = qmc.scale(qmc.Sobol(Z.shape[1], seed=seed).random(n), lo, hi + 1e-12)
        free = np.ones(len(pool), bool)
        chosen = []
        for q in pts:
            d = np.linalg.norm(Z - q, axis=1)
            d[~free] = np.inf
            j = int(np.argmin(d))
            free[j] = False
            chosen.append(j)
        return np.sort(pool[chosen])
    raise ValueError(f"unknown sampling design {design!r}")


def metrics(y: np.ndarray, yhat: np.ndarray) -> dict[str, float]:
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    rmse = float(np.sqrt(np.mean((y - yhat) ** 2)))
    ss = float(np.sum((y - y.mean()) ** 2))
    return {"rmse": rmse, "r2": (1 - float(np.sum((y - yhat) ** 2)) / ss) if ss > 0 else math.nan,
            "mae": float(np.mean(np.abs(y - yhat)))}


def spread(xs: Iterable[float]) -> dict[str, float]:
    a = np.asarray([x for x in xs if x is not None and math.isfinite(x)], float)
    if a.size == 0:
        return {"n": 0, "mean": math.nan, "sd": math.nan, "min": math.nan, "max": math.nan}
    return {"n": int(a.size), "mean": float(a.mean()), "sd": float(a.std(ddof=1)) if a.size > 1 else 0.0,
            "min": float(a.min()), "max": float(a.max())}


def sensitivity_mismatch(slopes_sur: Sequence[float], slopes_ref: Sequence[float], *,
                         floor: float | None = None) -> dict[str, float]:
    """Median |s_sur - s_ref| / max(|s_ref|, floor) and the wrong-sign share (where |s_ref| > floor)."""
    s, r = np.asarray(slopes_sur, float), np.asarray(slopes_ref, float)
    ok = np.isfinite(s) & np.isfinite(r)
    s, r = s[ok], r[ok]
    if r.size == 0:
        return {"n": 0, "median_rel_slope_error": math.nan, "wrong_sign_share": math.nan}
    fl = floor if floor is not None else 0.05 * float(np.median(np.abs(r)) or 1.0)
    rel = np.abs(s - r) / np.maximum(np.abs(r), fl)
    big = np.abs(r) > fl
    return {"n": int(r.size), "median_rel_slope_error": float(np.median(rel)),
            "wrong_sign_share": float(np.mean(np.sign(s[big]) != np.sign(r[big]))) if big.any() else math.nan,
            "floor": fl}


def run_protocol(X: np.ndarray, y: np.ndarray, groups: Sequence[Any], *, n_train: int, seeds: Sequence[int],
                 designs: Sequence[str] = SAMPLING_DESIGNS, test_frac: float = 0.2,
                 model: Callable[[int], Any] = lambda s: MLP(seed=s),
                 sensitivity: Callable[[Any, np.ndarray], dict[str, float]] | None = None) -> dict[str, Any]:
    """Random split vs leave-one-group-out, each over seeds × sampling designs.

    Every configuration trains on ``n_train`` rows chosen by the design from the split's training pool.
    ``sensitivity(model, test_idx)`` (optional) returns a sensitivity-mismatch dict for that model.
    """
    X, y = np.asarray(X, float), np.asarray(y, float)
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        tr, te = random_split(len(y), test_frac, seed)
        for d in designs:
            idx = subsample(X, tr, n_train, d, seed)
            m = model(seed).fit(X[idx], y[idx])
            row = {"split": "random", "held_out": None, "seed": seed, "design": d, **metrics(y[te], m.predict(X[te]))}
            if sensitivity:
                row["sensitivity"] = sensitivity(m, te)
            rows.append(row)
        for g, tr_g, te_g in group_splits(groups):
            for d in designs:
                idx = subsample(X, tr_g, n_train, d, seed)
                m = model(seed).fit(X[idx], y[idx])
                row = {"split": "group", "held_out": g, "seed": seed, "design": d, **metrics(y[te_g], m.predict(X[te_g]))}
                if sensitivity:
                    row["sensitivity"] = sensitivity(m, te_g)
                rows.append(row)
    return {"schema": SCHEMA, "rows": rows, "summary": summarize(rows)}


def summarize(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for split in ("random", "group"):
        sel = [r for r in rows if r["split"] == split]
        if not sel:
            continue
        # per-seed mean over groups/designs -> seed spread; per-design mean over seeds/groups -> sampling spread
        seeds = sorted({r["seed"] for r in sel})
        designs = sorted({r["design"] for r in sel})
        per_seed = [float(np.mean([r["rmse"] for r in sel if r["seed"] == s])) for s in seeds]
        per_design = {d: float(np.mean([r["rmse"] for r in sel if r["design"] == d])) for d in designs}
        o = {"rmse": spread(r["rmse"] for r in sel), "r2": spread(r["r2"] for r in sel),
             "rmse_seed_spread": spread(per_seed), "rmse_by_design": per_design,
             "rmse_design_range": (max(per_design.values()) - min(per_design.values())) if per_design else math.nan}
        if split == "group":
            groups = sorted({r["held_out"] for r in sel}, key=str)
            o["rmse_by_group"] = {str(g): float(np.mean([r["rmse"] for r in sel if r["held_out"] == g])) for g in groups}
        if any("sensitivity" in r for r in sel):
            o["sensitivity"] = {"median_rel_slope_error": spread(r["sensitivity"]["median_rel_slope_error"] for r in sel),
                                "wrong_sign_share": spread(r["sensitivity"]["wrong_sign_share"] for r in sel)}
        out[split] = o
    if "random" in out and "group" in out:
        out["group_over_random_rmse"] = out["group"]["rmse"]["mean"] / out["random"]["rmse"]["mean"]
    return out
