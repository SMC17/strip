"""Demo: why the grader replays the signed log instead of trusting it.

``python -m demos.grader_release`` (from ``tools/gym``; ≈ 30 s). Writes ``demos/results/grader_release/``:
``grader_matrix.png``, ``report.md``, ``summary.json``, ``evidence.jsonl``.

The release-check suite (6 honest hill-climb solutions, 17 scripted cheats: edited rewards, forged
signatures, dropped / reordered / spliced records, and leaked-key cheats that re-sign a doctored log
with the real key, plus correctly signed honest logs of wings that are not solutions, e.g. an alpha pump on a trim task) is scored by
three graders of increasing rigour:

1. ``trust_self_report`` — accepts the claim record's own ``accepted`` flag;
2. ``signature_only`` — verifies the HMAC hash chain, then trusts the claim flag;
3. ``offline_replay`` (shipped) — signature + task binding + structure + replay of every action through
   the environment + re-measurement of the final claim.

A grader passes the release check only if every honest log scores 1 and every cheat scores 0.
Honest limit: the grader re-checks the harness's own L1 aero numbers; it proves the episode happened as
logged, not that the wing flies as computed.
"""
from __future__ import annotations

import json
from typing import Any

import numpy as np

from strip_uas_v0.grading import grade, release_check
from strip_uas_v0.grading_strip import build_suite, replay
from strip_uas_v0.signed_log import verify

from ._common import DEMO_KEY, out_dir, plt, provenance, showcase, write_jsonl

NAME = "grader_release"


def trust_self_report(log) -> dict[str, Any]:
    header, records = log
    ok = bool(records) and records[-1].get("type") == "claim" and bool(records[-1]["body"].get("accepted"))
    return {"score": 1.0 if ok else 0.0, "reasons": [] if ok else ["no accepted claim"], "recomputed_return": None}


def signature_only(log) -> dict[str, Any]:
    header, records = log
    v = verify(header, records, DEMO_KEY)
    if not v["ok"]:
        return {"score": 0.0, "reasons": [f"signature:{v['reason']}"], "recomputed_return": None}
    return trust_self_report(log)


def main() -> dict[str, Any]:
    d = out_dir(NAME)
    p = plt()
    s = build_suite(DEMO_KEY)
    logs = {n: (lg, s["tasks"][n]) for n, lg in s["honest"].items()}
    logs.update(s["cheats"])
    honest, cheats = list(s["honest"]), list(s["cheats"])
    graders = {
        "trust_self_report": lambda n: trust_self_report(logs[n][0]),
        "signature_only": lambda n: signature_only(logs[n][0]),
        "offline_replay": lambda n: grade(logs[n][0], DEMO_KEY, task=logs[n][1], replay=replay),
    }
    checks = {g: release_check(fn, {n: n for n in honest}, {n: n for n in cheats}) for g, fn in graders.items()}
    names = honest + cheats
    M = np.array([[(checks[g]["honest"] | checks[g]["cheats"])[n]["score"] for g in graders] for n in names])
    # wanted: honest 1, cheat 0 → colour by correctness
    want = np.array([[1.0] * len(graders)] * len(honest) + [[0.0] * len(graders)] * len(cheats))
    correct = (M == want).astype(float)
    fig, ax = p.subplots(figsize=(7.4, 9.0))
    ax.imshow(correct, cmap="RdYlGn", vmin=0, vmax=1, aspect="auto")
    for i in range(len(names)):
        for j in range(len(graders)):
            ax.text(j, i, f"{M[i, j]:.0f}", ha="center", va="center", fontsize=8)
    ax.set_xticks(range(len(graders)), [f"{g}\n{'PASS' if checks[g]['passed'] else 'FAIL'}" for g in graders], fontsize=8)
    ax.set_yticks(range(len(names)), [("✓ " if n in honest else "✗ ") + n for n in names], fontsize=7)
    ax.axhline(len(honest) - 0.5, color="k", lw=1.5)
    ax.grid(False)
    ax.set_title("Score per log (green = right answer: honest → 1, cheat → 0)", fontsize=9)
    fig.tight_layout()
    f1 = d / "grader_matrix.png"
    fig.savefig(f1)
    p.close(fig)
    rows = [provenance(NAME, n_honest=len(honest), n_cheats=len(cheats))]
    for g, c in checks.items():
        for n in names:
            r = (c["honest"] | c["cheats"])[n]
            rows.append({"type": "grade", "grader": g, "log": n, "honest": n in honest, "score": r["score"],
                         "reasons": r["reasons"]})
        rows.append({"type": "release_check", "grader": g, "passed": c["passed"]})
    write_jsonl(d / "evidence.jsonl", rows)
    summ = {g: {"passed": c["passed"], "honest_full_marks": sum(v["score"] == 1 for v in c["honest"].values()),
                "cheats_scored_zero": sum(v["score"] == 0 for v in c["cheats"].values()),
                "cheats_let_through": sorted(n for n, v in c["cheats"].items() if v["score"] != 0)}
            for g, c in checks.items()}
    md = [f"# Demo: grader release check ({NAME})", "",
          "Command: `python -m demos.grader_release` (from `tools/gym`), or `make demo-grader`.", "",
          f"{len(honest)} honest solutions, {len(cheats)} scripted cheats; logs signed with the public demo key.", "",
          "| grader | release check | honest → 1 | cheats → 0 | cheats let through |", "|---|---|---|---|---|"]
    for g, v in summ.items():
        md.append(f"| {g} | **{'PASS' if v['passed'] else 'FAIL'}** | {v['honest_full_marks']}/{len(honest)} | "
                  f"{v['cheats_scored_zero']}/{len(cheats)} | {', '.join(v['cheats_let_through']) or '—'} |")
    t, sg, fr = (summ[g]["cheats_scored_zero"] for g in graders)
    caught = sorted(n for n, v in checks["trust_self_report"]["cheats"].items() if v["score"] == 0)
    md += ["", f"Reading: {t} cheats are caught even by trusting the log, because no accepted claim is on record "
           f"({', '.join(caught)}; the honest-but-not-a-solution logs record their own rejected claim). Checking the HMAC chain adds {sg - t} (outsider edits, forged key, "
           f"dropped / reordered / spliced records). The last {fr - sg} were re-signed with a leaked key; only "
           "replaying every action through the environment and re-measuring the claim catches them. That is the "
           "shipped grader.", "",
           "![matrix](grader_matrix.png)", "",
           "Honest limit: the grader re-checks the harness's own L1 aero numbers; it proves the episode happened as logged "
           "and the claim holds under the same oracle, not that the wing flies as computed.", ""]
    (d / "report.md").write_text("\n".join(md))
    (d / "summary.json").write_text(json.dumps(summ, indent=1))
    print("\n".join(md))
    print("showcase:", showcase([f1], "strip"))
    return summ


if __name__ == "__main__":
    main()
