# Phase 07.2 Remediation Report — Canonical Validated-History Boundary & Restart-Safe Deletion Fencing

**Date:** `2026-12-30`  
**Prior Final Review:** [PHASE_07_FINAL_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_FINAL_INDEPENDENT_REVIEW.md) (verdict: `BLOCKED`)  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(awaiting independent re-review before Phase 08)***  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Phase 08 Started:** **No.** · **Models Downloaded:** **No.** · **Fine-Tuning:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Root Cause Analysis & Architectural Fix

| Finding | Root Cause | Architectural Fix (Phase 07.2) | Before → After | Status |
|---|---|---|---|---|
| **`NOVEL-01`** (P0 Blocker) | `extract_correction_overrides(history, raw)` and `extract_user_name(history, raw)` ran on raw `request.history` *before* deletion-fence invalidation, leaking deleted plaintext into `system_prompt` (`ACTIVE CORRECTIONS`). | Introduced one canonical `validate_history(...) -> ValidatedHistory` boundary at Step 2c of `ConversationalPipeline.handle()`. Every downstream consumer (`route_message`, `_conditional_retrieve`/`_rewrite_query_with_history`, `evaluate_and_execute` turn index, `extract_correction_overrides`, `extract_user_name`, `trim_history_to_budget`, prompt assembly) receives only `validated.messages`. Post-Step-5 natural-language `FORGET` also re-scrubs `history` *before* `extract_correction_overrides` and `build_system_prompt`. | `secret_in_system_prompt: true` → **`false`** | **`FIXED`** |
| **`NOVEL-02`** (P0 Blocker) | Conflated DB fence observation (`get_max_deletion_fence`) with history validation trust inside `_seen_fence_versions`. Executing `/forget nonexistent_key` or forgetting another fact after restart unconditionally updated `_seen_fence_versions` to `max_fv_in_db`, re-enabling stale caller-supplied history. | Replaced `_seen_fence_versions` with three explicit concepts: (A) `db_fv` (authoritative DB fence, never grants trust), (B) `_clean_session_fences` (fences originated strictly in-process for an untainted owner), and (C) `_restart_tainted_owners` (permanent-for-process-lifetime taint once an unobserved/pre-restart fence is seen). Added `_note_inprocess_deletion()` so unrelated/failed/denied/partial deletions and greetings never clear taint. Added scoped `_canonical_turns` buffer for fresh post-deletion multi-turn continuity. | `first_secret_in_prompt: true` → **`false`** (`warnings: ["stale_history_invalidated_by_deletion_fence"]`) | **`FIXED`** |
| **`NOVEL-03`** (Cross-doc prose checkpoint) | `_checkpoint_matches_deletion()` only matched exact leaf string equality, explicit `fact_ids`, or deleted-key names, allowing high-specificity sentinels embedded in prose (`doc_B`) to survive global `FACT` forget. | Extracted shared `_high_specificity_tokens()` and `_contains_high_specificity_token()` helpers in [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) and applied word-boundary matching to checkpoint string leaves while preserving zero collateral deletion for short/common words (`"no"` vs `"innovation"`). | `doc_b` prose checkpoint survived → **`0` surviving** (`doc_c` spared) | **`FIXED`** |
| **Minor Auth Hardening** | `execute_deletion()` stripped trailing whitespace on `authenticated_user_id` before comparing to `user_id`. | Rejected unnormalized mismatch (`raw_auth != uid`) in addition to all existing fail-closed checks. | `trailing_space: DELETED` → **`DENIED / AuthorizationError`** | **`FIXED`** |

---

## 2. Canonical Validated-History Architecture & Consumer Audit

All incoming `request.history` enters `ConversationalPipeline.handle()` strictly through `self.validate_history(...)` (`ValidatedHistory` frozen dataclass) at Step 2c:

| Consumer | History Source | Scope / Fence Handling | Boundary Test |
|---|---|---|---|
| `route_message` | `validated.messages` | Caller history dropped if owner tainted; scrubbed if clean session had deletion | `test_history_consumer_boundary_instrumentation` |
| `_conditional_retrieve` / `_rewrite_query_with_history` | `validated.messages` | Same canonical validated history | `test_history_consumer_boundary_instrumentation` |
| `evaluate_and_execute` (turn index) | `len(validated.messages)` | Never reads raw caller messages | `test_history_consumer_boundary_instrumentation` |
| `extract_correction_overrides` | `validated.messages` (re-scrubbed post-NL-`FORGET`) | Discarded stale history yields `overrides={}` | `test_seq_a_novel_01_correction_override_blocked_after_restart` |
| `extract_user_name` | `validated.messages` (re-scrubbed post-NL-`FORGET`) | Discarded stale history never leaks old name | `test_history_consumer_boundary_instrumentation` |
| `trim_history_to_budget` & outgoing `messages` | `validated.messages` | Preserves fresh `_canonical_turns` post-deletion; drops stale caller history on every repeat | `test_seq_j_k_reauth_and_fresh_multiturn_continuity` |
| Checkpoint restoration (`restore_checkpoint`) | SQLite `conversation_checkpoints` | Global `FACT` delete removes structured AND high-specificity prose-embedded matches across all `doc_id`s | `test_seq_h_i_novel_03_prose_checkpoint_and_short_word_safety` |

**Continuity Trade-Off Disclosure:** Once a fresh process observes a pre-existing or out-of-band deletion fence for `(user_id, profile_id)`, arbitrary caller-supplied `history` is conservatively discarded for that process lifetime rather than persisting deleted plaintext tombstones on disk. Fresh post-deletion turns answered inside that process are retained in the bounded, scoped `_canonical_turns` buffer (`max=20` messages) so multi-turn follow-ups continue naturally.

---

## 3. Verification Summary

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Full unit suite (`tests/`):** **`165/165 OK`** (`3.321s`, includes **7 new Phase 07.2 test methods** in [test_phase07_2_canonical_history.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_2_canonical_history.py))
- **Legacy profile memory tests (`test_profile_memory.py`):** **`13/13 OK`** (`0.002s`)
- **Total automated tests:** **`178/178 OK`**
- **Original independent adversarial suite (`final_adv_review_phase07.py`, adapted solely for removed `_seen_fence_versions` attribute inspection):** **13/13 probes `pass: true`** (`novel_a_restart_second_forget_resurrection: pass`, `novel_b_correction_override_bypasses_fence: pass`, `novel_prose_embedded_checkpoint_leak: pass`, `repro_2_auth_fail_closed` even blocks `trailing_space`).
- **Exact `NOVEL-01` inline check:** `{"novel_01_secret_in_system_prompt": false, "warnings": ["stale_history_invalidated_by_deletion_fence"]}`
- **Live privacy experiments ([privacy_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments.json)):** `10/10` authorized deletes, `10/10` missing-auth denials, `0` false `DELETED`, `0` metrics leaks, `0` restart resurrections, `0` collateral deletes, `10/10` idempotency conflicts caught, `0` cross-doc checkpoint leaks; `normal_turn_avg_ms_fake_llm: 1.007 ms`.
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 4. Changed Files

- [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)
- [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py)
- [tests/test_phase07_2_canonical_history.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_2_canonical_history.py)
- [eval/results/phase07/privacy_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments.json)
- [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [implementation/reports/PHASE_07_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_REPORT.md)

**Ready for independent Phase 07.2 re-review before starting Phase 08.**

