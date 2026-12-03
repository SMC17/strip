"""Shared helpers for the Strip demos: output dirs, JSONL evidence, copies to a showcase dir."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"


# Public, fixed demo key so signed logs reproduce byte-for-byte. Not a secret; real runs use new_key().
DEMO_KEY = hashlib.sha256(b"yard/strip public demo key - not a secret").digest()


def out_dir(name: str) -> Path:
    d = Path(os.environ.get("DEMOS_RESULTS_DIR", OUT)) / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def git_rev() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              timeout=5).stdout.strip() or None
    except Exception:
        return None


def provenance(demo: str, **extra: Any) -> dict[str, Any]:
    return {"type": "provenance", "demo": demo, "git_rev": git_rev(), "python": platform.python_version(),
            "signing_key": "DEMO_KEY (public, fixed; see demos/_common.py)", **extra}


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> Path:
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True, default=float) + "\n")
    return path


def showcase(files: Iterable[Path], repo: str) -> list[str]:
    """Copy key PNGs to $DEMOS_SHOWCASE_DIR/<repo>/ (default /workspace/demos-out) when that dir is usable."""
    base = os.environ.get("DEMOS_SHOWCASE_DIR", "/workspace/demos-out")
    if not base:
        return []
    base = Path(base)
    try:
        dst = base / repo
        dst.mkdir(parents=True, exist_ok=True)
    except OSError:
        return []
    out = []
    for f in files:
        shutil.copy2(f, dst / f.name)
        out.append(str(dst / f.name))
    return out


def plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as p

    p.rcParams.update({"figure.dpi": 110, "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})
    return p
