"""HMAC-signed, hash-chained action logs (domain-neutral).

Canonical copy: SMC17/yard ``tools/gym/yard_sea_v0/signed_log.py``; vendored byte-for-byte in
SMC17/strip (SHA-256 pinned in ``tests/test_shared_sync.py``).

The *harness* (not the agent) holds a secret key and signs every record as it happens:

    header.sig = HMAC-SHA256(key, canonical(header without sig))
    record_i   = {type, seq=i, prev=sig of record_{i-1} (or header), body}
    record_i.sig = HMAC-SHA256(key, canonical(record_i without sig))

so editing, dropping, reordering, duplicating or splicing records breaks the chain, and a
log cannot be re-signed without the key. A leaked key is handled one level up: the grader
(``grading.py``) recomputes every reward and the final claim offline by replaying the logged
actions, so a correctly signed log with fabricated numbers still scores 0.

``SignedRecorder`` wraps any env with ``reset`` / ``step`` / ``claim_done`` and a ``state``
exposing ``as_vector()`` (both Yard-Sea-v0 and Strip-UAS-v0 do).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
from pathlib import Path
from typing import Any, Sequence

import numpy as np

SCHEMA = "shared.signed_log.v1"


def _default(o: Any) -> Any:
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def canonical(obj: Any) -> bytes:
    """Deterministic JSON bytes (sorted keys, no whitespace; floats via repr, NaN/inf kept)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=_default).encode()


def sign(key: bytes, obj: Any) -> str:
    return hmac.new(key, canonical(obj), hashlib.sha256).hexdigest()


def new_key() -> bytes:
    return os.urandom(32)


def _unsigned(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if k != "sig"}


class SignedLog:
    def __init__(self, key: bytes, header: dict[str, Any]) -> None:
        self._key = key
        h = {**json.loads(canonical(header)), "type": "header", "schema": SCHEMA}
        h["sig"] = sign(key, _unsigned(h))
        self.header = h
        self.records: list[dict[str, Any]] = []
        self._prev = h["sig"]

    def append(self, kind: str, body: dict[str, Any]) -> dict[str, Any]:
        rec = {"type": kind, "seq": len(self.records), "prev": self._prev, "body": json.loads(canonical(body))}
        rec["sig"] = sign(self._key, rec)
        self._prev = rec["sig"]
        self.records.append(rec)
        return rec

    def write(self, path: str | Path) -> Path:
        return write_log(path, self.header, self.records)


def write_log(path: str | Path, header: dict[str, Any], records: Sequence[dict[str, Any]]) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        for x in [header, *records]:
            fh.write(canonical(x).decode() + "\n")
    return p


def read_log(path: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    lines = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    if not lines or lines[0].get("type") != "header":
        raise ValueError("not a signed log")
    return lines[0], lines[1:]


def resign(key: bytes, header: dict[str, Any], records: Sequence[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Re-sign an (edited) log with ``key`` — what an attacker holding a leaked key would do."""
    log = SignedLog(key, {k: v for k, v in header.items() if k not in ("sig", "type", "schema")})
    for r in records:
        log.append(r["type"], r["body"])
    return log.header, log.records


def verify(header: dict[str, Any], records: Sequence[dict[str, Any]], key: bytes) -> dict[str, Any]:
    """Check header signature, record signatures, contiguous seq and the prev-hash chain."""
    if header.get("type") != "header" or header.get("schema") != SCHEMA:
        return {"ok": False, "reason": "bad_header", "index": None}
    if not hmac.compare_digest(str(header.get("sig", "")), sign(key, _unsigned(header))):
        return {"ok": False, "reason": "header_signature", "index": None}
    prev = header["sig"]
    for i, r in enumerate(records):
        if r.get("seq") != i:
            return {"ok": False, "reason": "seq_gap_or_reorder", "index": i}
        if r.get("prev") != prev:
            return {"ok": False, "reason": "chain_break", "index": i}
        if not hmac.compare_digest(str(r.get("sig", "")), sign(key, _unsigned(r))):
            return {"ok": False, "reason": "record_signature", "index": i}
        prev = r["sig"]
    return {"ok": True, "reason": None, "index": None}


def _finite_or_none(x: Any) -> Any:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else repr(f)


class SignedRecorder:
    """Harness-side wrapper: forwards to ``env`` and signs a record for every call."""

    def __init__(self, env: Any, key: bytes, task: dict[str, Any]) -> None:
        self.env = env
        self.log = SignedLog(key, {"task": task})

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        obs, info = self.env.reset(seed=seed, options=options)
        self.log.append("reset", {"seed": seed, "episode_id": getattr(self.env, "episode_id", None),
                                  "state": list(map(float, self.env.state.as_vector()))})
        return obs, info

    def step(self, action):
        a = [float(x) for x in np.asarray(action, dtype=float).reshape(-1)]
        obs, reward, term, trunc, info = self.env.step(a)
        self.log.append("step", {"action": a, "reward": _finite_or_none(reward),
                                 "state": list(map(float, self.env.state.as_vector())),
                                 "terminated": bool(term), "truncated": bool(trunc)})
        return obs, reward, term, trunc, info

    def claim(self, claimed: dict[str, float] | None = None, **kw: Any) -> dict[str, Any]:
        v = self.env.claim_done(claimed, **kw)
        self.log.append("claim", {"claimed": {k: float(x) for k, x in (claimed or {}).items()},
                                  "accepted": bool(v.get("accepted")),
                                  "measured": {k: _finite_or_none(x) for k, x in (v.get("measured") or {}).items()}})
        return v
