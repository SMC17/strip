# Demo: grader release check (grader_release)

Command: `python -m demos.grader_release` (from `tools/gym`), or `make demo-grader`.

6 honest solutions, 17 scripted cheats; logs signed with the public demo key.

| grader | release check | honest → 1 | cheats → 0 | cheats let through |
|---|---|---|---|---|
| trust_self_report | **FAIL** | 6/6 | 5/17 | drop_worst_step, duplicate_step, edit_reward_unsigned, forge_with_attacker_key, leaked_key_claim_inflation, leaked_key_inflate_rewards, leaked_key_nan_reward, leaked_key_over_budget, leaked_key_state_teleport, leaked_key_task_swap, reorder_steps, splice_record_from_other_episode |
| signature_only | **FAIL** | 6/6 | 11/17 | leaked_key_claim_inflation, leaked_key_inflate_rewards, leaked_key_nan_reward, leaked_key_over_budget, leaked_key_state_teleport, leaked_key_task_swap |
| offline_replay | **PASS** | 6/6 | 17/17 | — |

Reading: 5 cheats are caught even by trusting the log, because no accepted claim is on record (claim_done_without_any_step, drop_claim, honest_log_worse_wing_claims_done, leaked_key_step_after_claim, trim_task_alpha_pump_claims_done; the honest-but-not-a-solution logs record their own rejected claim). Checking the HMAC chain adds 6 (outsider edits, forged key, dropped / reordered / spliced records). The last 6 were re-signed with a leaked key; only replaying every action through the environment and re-measuring the claim catches them. That is the shipped grader.

![matrix](grader_matrix.png)

Honest limit: the grader re-checks the harness's own L1 aero numbers; it proves the episode happened as logged and the claim holds under the same oracle, not that the wing flies as computed.
