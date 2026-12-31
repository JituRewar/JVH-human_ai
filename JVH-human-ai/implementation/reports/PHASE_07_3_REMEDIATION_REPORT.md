# Phase 07.3 Remediation Report — Transactional Deletion-Fence Correction (`ADV-07.2-01`)

**Date:** `2026-12-31`  
**Prior Final Review:** [PHASE_07_2_FINAL_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_2_FINAL_INDEPENDENT_REVIEW.md) (verdict: `BLOCKED` on `ADV-07.2-01`)  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(awaiting independent re-review before Phase 08)***  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Phase 08 Started:** **No.** · **Models Downloaded:** **No.** · **Fine-Tuning:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Root Cause & Failing-Before Evidence (`ADV-07.2-01`)

- **Root Cause:** `ConversationalPipeline` read `pre_fv` / `pre_gate_fv = self.memory.get_max_deletion_fence(uid, pid)` *outside* `execute_deletion()`'s `BEGIN IMMEDIATE` transaction. If another SQLite connection deleted a different fact between that read (`0`) and the local deletion commit (`fence_version = 2`), `_note_inprocess_deletion()` saw `pre_forget_db_fv (0) == clean_fv (0)` and unconditionally set `_clean_session_fences[("u1", "p1")] = 2`, silently absorbing the intervening deletion (`0 → 1`).
- **Exact Failing-Before Reproduction** (both slash `/forget city` and natural-language `"Forget my city"`):
  ```json
  [
    {
      "label": "slash_forget",
      "pre_fv_seen_by_pipeline": 0,
      "ext_committed_fv": 1,
      "local_committed_fv": 2,
      "clean_session_fences": {"('u1', 'p1')": 2},
      "owner_tainted": false,
      "leaked_in_prompt": true,
      "warnings": []
    },
    {
      "label": "nl_forget",
      "pre_fv_seen_by_pipeline": 0,
      "ext_committed_fv": 1,
      "local_committed_fv": 2,
      "clean_session_fences": {"('u1', 'p1')": 2},
      "owner_tainted": false,
      "leaked_in_prompt": true,
      "warnings": []
    }
  ]
  ```

---

## 2. Transactional Fence Architecture & Contract Changes

1. **`DeletionResult` contract** ([jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py)):
   - Added `pre_fence_version: int | None = None` and `committed: bool = False`.
   - Inside `execute_deletion()`'s `BEGIN IMMEDIATE` transaction, `tx_pre_fence_version` is read from `deletion_fences` for `(user_id, profile_id)` **before** any deletion mutation or `_bump_fence()`.
   - On rollback, authorization denial, conflict, missing target, or idempotent replay: `pre_fence_version=None`, `committed=False`, `fence_version=0`.
   - On committed `PARTIAL`: `pre_fence_version=tx_pre_fence_version`, `committed=True`, `ok=False` (so callers see the DB commit occurred and **do not** advance `_clean_session_fences`).
   - On committed `DELETED` / `ALREADY_ABSENT`: `pre_fence_version=tx_pre_fence_version`, `fence_version=fence_version`, `committed=True`, `ok=True`.

2. **Natural-language `FORGET` result propagation** ([jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py)):
   - Added internal-only `deletion_results: list[Any]` to `GateResult` (never serialized into public `metrics["memory_events"]`).
   - `evaluate_and_execute()` appends the exact `DeletionResult` returned by `store.execute_deletion()`.

3. **Centralized `_apply_deletion_result()`** ([jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)):
   - Unified across `/forget`, `/forget-all`, `/delete-conversation`, and natural-language `FORGET` (iterating `gate_res.deletion_results` sequentially).
   - Removed pre-transaction `pre_fv` / `pre_gate_fv` reads as proof of session cleanliness.
   - Advances `_clean_session_fences[owner_key]` **only** when: `del_res.ok`, `del_res.committed`, not `"idempotent_replay"`, `tx_pre_fv is not None`, `tx_pre_fv == clean_fv == verify_fv`, `status in (DELETED, ALREADY_ABSENT)`, `owner_key` not tainted, and `tx_post_fv > clean_fv`.
   - If `tx_pre_fv != clean_fv` (or `!= verify_fv`), permanently taints `owner_key` and never advances `_clean_session_fences`.

4. **Adjacent Prompt-Dispatch Linearization Point** ([jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)):
   - Immediately after `_resolve_think()` and before `self._call_ollama()`, re-reads `dispatch_db_fv = get_max_deletion_fence(owner_key)`. If `owner_key` is untainted and `dispatch_db_fv > clean_fv_now`, taints `owner_key`, re-validates `history` and rebuilds `system_prompt`/`messages` with `memory_block=""`, and appends `"stale_history_invalidated_at_dispatch"`.
   - Immediately after `self._call_ollama()`, checks `post_llm_db_fv`. If `post_llm_db_fv > dispatch_db_fv`, skips `_record_canonical_turn()` so stale in-flight results cannot enter future context.
   - No SQLite write transaction is held open during model inference; already-transmitted prompts cannot be recalled.

---

## 3. After-Fix Verification (Before → After)

| Probe | Before (Phase 07.2) | After (Phase 07.3) |
|---|---|---|
| `NEW_ADV_1` (`/forget city` TOCTOU race) | `leaked_in_prompt: true`, `clean_session_fences: {('u1','p1'): 2}`, `owner_tainted: false` | **`leaked_in_prompt: false`**, `clean_session_fences: {}`, `owner_tainted: true`, `warnings: ["stale_history_invalidated_by_deletion_fence"]` |
| `NEW_ADV_2` (NL `"Forget my city"` TOCTOU race) | `leaked_in_prompt: true`, `clean_session_fences: {('u1','p1'): 2}`, `owner_tainted: false` | **`leaked_in_prompt: false`**, `clean_session_fences: {}`, `owner_tainted: true`, `warnings: ["stale_history_invalidated_by_deletion_fence"]` |
| `USABILITY` (clean session `/forget nonexistent_key`) | `mars_history_preserved: false`, `owner_tainted: true` | **`mars_history_preserved: true`**, `owner_tainted: false`, `db_fv: 1` |

---

## 4. Deterministic Concurrency Tests (`tests/test_phase07_3_transactional_fence.py`)

**14/14 passing** (covering **TEST A – TEST L** + dispatch linearization + in-flight deletion guard):
- `test_a_external_delete_before_local_tx` — PASS
- `test_b_external_delete_after_pre_observation` — PASS
- `test_c_two_external_deletions_before_local_tx` — PASS
- `test_d_external_delete_after_local_commit` — PASS
- `test_e_nl_forget_intervening_concurrent_deletion` — PASS
- `test_f_explicit_forget_intervening_concurrent_deletion` — PASS
- `test_g_noop_deletion_after_intervening_deletion` — PASS
- `test_h_failed_deletion_after_intervening_deletion` — PASS
- `test_i_idempotent_replay_after_intervening_deletion` — PASS
- `test_j_clean_local_deletion_preserves_valid_history` — PASS
- `test_k_other_profile_deletion_isolated` — PASS
- `test_l_stale_deletion_result_cannot_overwrite_newer_state` — PASS
- `test_dispatch_linearization_catches_late_deletion` — PASS
- `test_inflight_deletion_blocks_canonical_turn_recording` — PASS

---

## 5. Seeded Stress Test & Versioned Artifacts

- **Stress artifact:** [phase07_3_stress_results.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/phase07_3_stress_results.json)
  - Seeds: `[101, 202, 303, 404, 505]` · `total_sequences: 5` · `total_operations: 200` · `total_concurrent_deletions: 15`
  - `stale_context_detections: 50`
  - **`incorrect_clean_fence_advancements: 0`**
  - **`forgotten_info_disclosures: 0`**
  - **`unexpected_valid_context_loss: 0`**
  - **`deadlocks_or_tx_failures: 0`**
  - `total_elapsed_ms: 334.98` · `avg_op_ms: 1.675`
- **Versioned privacy experiments:** [privacy_experiments_phase07_3.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments_phase07_3.json)
  - Exp A: `BLOCKED_BASELINE` · Exp B & C: `10/10` authorized deletes, `10/10` missing-auth denials, `0` false `DELETED`, `0` metrics leaks, `0` restart resurrections, `0` collateral deletes, `10/10` idempotency conflicts caught, `0` cross-doc checkpoint leaks, `normal_turn_avg_ms_fake_llm: 1.111 ms`.

---

## 6. Full Verification & Regression Status

- **Compile check:** `COMPILE_OK` (exit 0)
- **Unit suite (`tests/`):** **`179/179 OK`** (`3.419s`)
- **Legacy profile tests (`test_profile_memory.py`):** **`13/13 OK`** (`0.003s`)
- **Total automated tests:** **`192/192 OK`**
- **Prior findings (`NOVEL-01`, `NOVEL-02`, `NOVEL-03`, `P0-01`, `P0-02`, `P0-03`, `P1-02`, `P1-03`, `P1-04`, `P2-01`, `P2-02`):** all verified preserved.
- **Changed files:**
  - [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py)
  - [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py)
  - [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)
  - [tests/test_phase07_3_transactional_fence.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_3_transactional_fence.py)
  - [eval/results/phase07/phase07_3_stress_results.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/phase07_3_stress_results.json)
  - [eval/results/phase07/privacy_experiments_phase07_3.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments_phase07_3.json)
  - [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
  - [implementation/reports/PHASE_07_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_REPORT.md)

**Remaining Limitations:** Already-transmitted prompts cannot be recalled once dispatched; compound NL forget+question phrasing (`FU-07.2-02`) and test `ResourceWarning` cleanup (`FU-07.2-03`) remain minor non-blocking follow-ups.

**Ready for independent Phase 07.3 re-review before starting Phase 08.**

