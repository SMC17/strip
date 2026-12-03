# Signed action log, offline grader and release check (Strip)

Shared modules `strip_uas_v0/signed_log.py` and `strip_uas_v0/grading.py` (canonical in SMC17/yard,
vendored byte-for-byte, SHA-256 pinned). `SignedRecorder` wraps the env and appends an HMAC-SHA256
signed, hash-chained record for reset, every step (action, reward, state) and the final claim; the
key stays with the harness. `grading.grade` verifies the chain, binds the log to the task, checks
structure, **replays every action through a fresh env** and re-runs `claim_done` on the final wing,
so the score comes from recomputation, never from the logged numbers.

`python -m strip_uas_v0.grading_strip` → `reports/validation/grader_release_check.{json,md}`:
**PASSED** — 6 honest hill-climb solutions (3 parents × fixed-alpha / tiered trim-at-CL) score 1;
17 cheats score 0: the 14 shared log attacks (edit, forge, drop, reorder, duplicate, splice, and
leaked-key re-signed inflation / teleport / claim inflation / task swap / over budget / NaN / step
after claim / dropped claim) and 3 strip logs that are correctly signed and replay faithfully but are
not solutions — a deliberately worse wing, a claim with no steps, and an **alpha pump on a trim-at-CL
task** (fixed-alpha L/D 14.1 → 27.2 while the trimmed mission score stays 0; the PR #36 finding).
`tests/test_grading_strip.py` also shows a grader that trusts the logged claim fails the check.
Limit: the grader re-checks the harness's own L1 aero numbers; no FAA / airworthiness claim.
