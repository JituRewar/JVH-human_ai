# Phase 07.1 Remediation Report — Privacy, Recovery, Authorization & Restart Safety

**Date:** `2026-12-30`  
**Prior Independent Review:** [PHASE_07_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_INDEPENDENT_REVIEW.md) (verdict: `BLOCKED`)  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(awaiting independent re-review before Phase 08)***  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Phase 08 Started:** **No.** · **Models Downloaded:** **No.** · **Fine-Tuning:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Findings Remediation Matrix

| Finding ID | Severity | Root Cause | Implemented Correction | Regression Test | Before → After | Status |
|---|---|---|---|---|---|---|
| **`P0-01`** | **P0** | `recover_pending_deletions()` skipped unregistered handlers (`if h is None: continue`) and marked `PARTIAL` jobs as `DELETED`. | Added `completed_steps_json`, `failed_steps_json` to `deletion_jobs`; missing handler stays in `remaining`/`PARTIAL`, never emits `DELETED` audit until all required steps execute; added `has_incomplete_deletion()` check in `jvh/pipeline.py` to withhold memory reads while cleanup is incomplete. | `test_p0_01_missing_recovery_handler_stays_partial_and_retries` | `recovered=1 / status=DELETED` → `recovered=0, still_pending=1 / status=PARTIAL`; retry succeeds idempotently | **`FIXED`** |
| **`P0-02`** | **P0** | `execute_deletion()` bypassed ownership check when `authenticated_user_id=None`. | Fail-closed check: `actor_is_authorized` must be `True` AND `authenticated_user_id` must be non-empty, non-placeholder, free of invisible control chars, and equal `user_id`. No `require_auth=False` bypass added. | `test_p0_02_missing_and_invalid_auth_denied_fail_closed` | `None` → `DELETED` → `None`/`""`/`default`/`attacker`/`\u200b` → `DENIED` (owner delete after opt-out preserved) | **`FIXED`** |
| **`P0-03`** | **P0** | `jvh/memory_gate.py` appended `ephemeral_redaction_tokens` (exact deleted plaintext) into `result.executed`, leaked via `metrics["memory_events"]`. | Moved tokens to internal `GateResult.ephemeral_redaction_tokens`; added explicit `_PUBLIC_MEMORY_EVENT_FIELDS` allowlist and `_sanitize_memory_events()` in `jvh/pipeline.py`. | `test_p0_03_deleted_plaintext_absent_from_metrics` | Plaintext leaked in `metrics["memory_events"]` → **`0` leaks** | **`FIXED`** |
| **`P1-01`** | **P1 (escalated)** | Process-local `_forgotten_terms` lost on restart; stale caller-supplied `history` echoed forgotten facts into outgoing prompt. | Implemented durable deletion-fence invalidation (Option C): `get_max_deletion_fence()` + `_seen_fence_versions`. After restart when `cur_max_fv > seen_fv`, unverifiable caller-supplied history is excluded from the outgoing prompt (`stale_history_invalidated_by_deletion_fence`). New user messages remain allowed for explicit reauthorization. | `test_p1_01_restart_invalidates_unverified_stale_history_but_allows_reauth` | Sentinel leaked into prompt after restart → **`0` leaks**; reauth with fresh fence succeeds | **`FIXED`** |
| **`P1-02`** | **P1** | Bare substring matching (`tok.lower() in blob.lower()`) caused short values like `"no"` to delete `"innovation"` / `"noted"`. | Replaced with structured dependency matching: `_checkpoint_matches_deletion()` (explicit `fact_ids`, deleted-key field match, exact leaf equality `len >= 6`) and `_episode_matches_deletion()` (explicit metadata deps or word-boundary high-specificity identifier tokens). | `test_p1_02_short_common_word_and_unicode_no_collateral_delete` | `2` collateral deletes → **`0` collateral deletes** | **`FIXED`** |
| **`P1-03`** | **P1** | Reusing deletion `op_id` across different `target_keys`/scopes returned `ALREADY_ABSENT` and silently skipped deletion. | Added opaque SHA-256 `request_fingerprint` over `(uid, pid, scope, proj, doc, conv, sorted(keys))` (zero plaintext) in `deletion_jobs`; conflicting reuse returns `FAILED / IdempotencyConflictError`; incomplete jobs return truthful `PARTIAL`/`PENDING`. | `test_p1_03_deletion_op_id_conflict_rejected` | Silent `ALREADY_ABSENT` → explicit `FAILED / IdempotencyConflictError` | **`FIXED`** |
| **`P1-04`** | **P1** | Global `FACT` deletion (`doc_id=""`) skipped checkpoints under non-empty `doc_id`; `app.py` sidebar upload & `Remove PDF` asymmetrically reset `messages` vs `conversation_id`. | Global `FACT` deletion (`doc_id=""`) now sweeps checkpoints across all `doc_id`s within `(uid, pid, proj)` using structured matching; unified `_reset_document_session()` helper in `app.py` applied across sidebar upload, chat-bar upload, and `Remove PDF`. | `test_p1_04_global_fact_forget_cleans_cross_doc_checkpoint_and_app_helper` | Cross-doc checkpoint survived → **`0` leaks**; symmetric UI reset verified | **`FIXED`** |
| **`P2-01`** | **P2** | `PROJECT_MEMORY` and `DOCUMENT_STATE` deletions did not redact `idempotency_ops` metadata. | Added scoped `UPDATE idempotency_ops SET result_json='{"redacted":true}', status='redacted'` for both scopes. | `test_p2_01_project_and_doc_delete_redact_idempotency_ops` | `0` redacted → **`1/1` redacted** in each scope | **`FIXED`** |
| **`P2-02`** | **P2** | `run_privacy_experiments.py` hardcoded Experiment A and omitted Experiment B. | Replaced with honest `BLOCKED_BASELINE` for A (no frozen pre-Phase 07 checkout), live executed Experiment B, and live executed Experiment C covering all Phase 07.1 controls. | [privacy_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments.json) | Hardcoded A → honest `BLOCKED_BASELINE` + live B & C | **`FIXED`** |

---

## 2. Key Design Summaries

- **Deletion Recovery State Machine (`deletion_jobs`):** Tracks `status ∈ {PENDING, PARTIAL, DELETED, ALREADY_ABSENT, FAILED}` plus `pending_steps_json`, `completed_steps_json`, `failed_steps_json`, and opaque `request_fingerprint`. Missing required handlers remain in `pending_steps_json` (`PARTIAL`), blocking promotion to `DELETED` and blocking memory reads in `jvh/pipeline.py` via `has_incomplete_deletion()`.
- **Authorization Contract:** Fail-closed in `execute_deletion()` — requires `actor_is_authorized=True` and a valid non-empty `authenticated_user_id == user_id`. Internal recovery operates solely on previously persisted `deletion_jobs` rows owned by `(user_id, profile_id)`.
- **Public Metrics Allowlist (`_PUBLIC_MEMORY_EVENT_FIELDS`):** `{"action", "predicate", "ok", "status", "removed", "retained_notice"}`. Deleted plaintext never enters `ConversationResponse.metrics`.
- **Restart-Safe Context Invalidation (Trade-off Disclosure):** When `get_max_deletion_fence(uid, pid) > _seen_fence_versions[(uid, pid)]` (e.g., fresh restart after prior deletions), unverified caller-supplied `history` is conservatively withheld from the outgoing model prompt rather than persisting deleted plaintext tombstones. Same-process turns retain unrelated history with `[forgotten]` redaction; new user messages are always accepted for explicit reauthorization.
- **Physical Storage Limitation:** Logical deletion removes records from managed SQLite tables and active prompts. JVH does not claim forensic erasure of freed SQLite pages/WAL segments or unmanaged external backups.

---

## 3. Raw Experiment Results (`eval/results/phase07/privacy_experiments.json`)

| Metric | Experiment A (Pre-P07) | Experiment B (Live, no recovery/fence) | Experiment C (Live, Phase 07.1) |
|---|---:|---:|---:|
| Status | `BLOCKED_BASELINE` | Executed (`10` scenarios) | Executed (`10` scenarios) |
| Authorized deletions OK | — | `10 / 10` | **`10 / 10`** |
| Missing `authenticated_user_id` denied | — | `10 / 10` | **`10 / 10`** |
| False `DELETED` confirmations | — | N/A | **`0`** |
| Deleted plaintext in `metrics` | — | `0` | **`0`** |
| Restart resurrections | — | N/A | **`0`** |
| Collateral deletions (`"no"` vs `"innovation"`) | — | N/A | **`0`** |
| Recovery OK after handler restored | — | N/A | **`1 / 1`** |
| Idempotency conflicts caught | — | N/A | **`10 / 10`** |
| Cross-doc checkpoint leaks | — | N/A | **`0`** |
| Deletion latency (median / max) | — | `0.618 ms` / `1.026 ms` | **`0.585 ms` / `0.872 ms`** |
| Ordinary turn avg (50 turns, fake LLM) | — | — | **`0.739 ms`** |

---

## 4. Verification Summary

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Full unit suite (`tests/`):** **`158/158 OK`** (`3.523s`, includes **8 new Phase 07.1 tests** in [test_phase07_1_remediation.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_1_remediation.py))
- **Legacy profile memory tests (`test_profile_memory.py`):** **`13/13 OK`** (`0.002s`)
- **Total unit tests:** **`171/171 OK`**
- **Independent adversarial probe script (`adv_review_phase07.py`):** **14/14 probes PASS** (all previously failing Probes 1–8 now pass)
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 5. Changed Files

- [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py)
- [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py)
- [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)
- [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py)
- [eval/results/phase07/run_privacy_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/run_privacy_experiments.py)
- [eval/results/phase07/privacy_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments.json)
- [tests/test_phase07_1_remediation.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_1_remediation.py)
- [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [implementation/reports/PHASE_07_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_REPORT.md)

**Ready for independent Phase 07.1 re-review before starting Phase 08.**

