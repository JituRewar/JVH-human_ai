# Phase 07.4 Remediation Report — Turn-Local Context Validation & Safe Model Dispatch

**Date:** `2026-12-31`  
**Prior Final Review:** [PHASE_07_3_FINAL_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_3_FINAL_INDEPENDENT_REVIEW.md) (verdict: `BLOCKED` on `ADV-07.3-01`..`ADV-07.3-05`)  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(awaiting independent re-review before Phase 08)***  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Phase 08 Started:** **No.** · **Models Downloaded:** **No.** · **Fine-Tuning:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Executive Summary

All five findings from the Phase 07.3 independent review (**`ADV-07.3-01`** through **`ADV-07.3-05`**) have been resolved through one cohesive **turn-local context contract (`TurnContext`)** and a **single authoritative guarded model-dispatch boundary (`_guarded_dispatch`)** in [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), plus connection-ownership fixes eliminating all 8 SQLite `ResourceWarning`s.

- **Independent repro script (`verify_phase07_3_independent.py`):** **`7/7 PASS`** (was `3/7 PASS`, `4/7 FAIL`).
- **New Phase 07.4 deterministic concurrency suite (`tests/test_phase07_4_turn_context_dispatch.py`):** **`15/15 OK`** (TEST A–O).
- **Full automated regression suite (`tests/` + `test_profile_memory.py`):** **`207/207 OK`** (`194/194` in `tests/` + `13/13` legacy) with **`0` `ResourceWarning`s**.
- **Seeded stress test (`phase07_4_stress_results.json`):** `5` seeds, `200` ops, `67` concurrent deletions, `70` stale detections prevented, **`0` incorrect clean-fence advancements**, **`0` forgotten-info disclosures**, **`0` deadlocks**.

---

## 2. Finding-by-Finding Resolution (`ADV-07.3-01` .. `ADV-07.3-05`)

| Finding | Severity | Root Cause | Fix Summary | Status |
|---|---|---|---|---|
| **`ADV-07.3-01`** | **P0** | Same-turn NL `FORGET` with an intervening external deletion tainted `owner_key` inside `_apply_deletion_result()`, but `handle()` did not re-validate `history` or clear `memory_block`, and the dispatch check skipped tainted owners. | Pass `expected_clean_fv=turn_ctx.base_fence_version` into `_apply_deletion_result()`. When a deletion commits without cleanly advancing this turn's base fence (or taints the owner), `handle()` immediately invokes `_rebuild_turn_context()` to discard stale history/memory/overrides and rebuild from authoritative state before prompt construction. | **RESOLVED** |
| **`ADV-07.3-02`** | **P1** | Dispatch guard checked `owner_key not in self._restart_tainted_owners`, allowing already-tainted owners to dispatch stale `memory_block` content deleted after `get_memories()`. | Removed the `not in _restart_tainted_owners` bypass. `_guarded_dispatch()` always compares live DB fence, consent version, and incomplete-deletion state against `turn_ctx.base_fence_version` and rebuilds `TurnContext` + prompt bundle when stale. | **RESOLVED** |
| **`ADV-07.3-03`** | **P1** | Bounded corrective retry called `self._call_ollama(retry_messages, ...)` directly without re-checking the deletion fence or rebuilding `retry_messages`. | Routed corrective retries through the exact same `_guarded_dispatch(..., is_retry=True, retry_reason=...)`. On fence/consent staleness, discards old prompt/history/memory/model output, rebuilds `TurnContext`, scrubs `retry_reason` against `_forgotten_terms`, reconstructs `retry_messages` from freshly validated context, and bounds rebuilds via `_MAX_CONTEXT_REBUILDS = 2`. | **RESOLVED** |
| **`ADV-07.3-04`** | **P1** | Two threads sharing one `ConversationalPipeline` compared against mutable shared `_clean_session_fences[owner_key]`, so Thread B's `/forget` (`0 → 1`) authorized Thread A's stale `db_fv = 0` history. | Each turn owns an isolated `TurnContext` carrying its own `base_fence_version`. Shared mutable fields (`_clean_session_fences`, `_restart_tainted_owners`, `_canonical_turns`, `_forgotten_terms`) are guarded by `self._state_lock = threading.RLock()` (never held across SQLite I/O or model calls). | **RESOLVED** |
| **`ADV-07.3-05`** | **P3** | 8 unclosed SQLite connections (`with sqlite3.connect(...) as conn:` commits/rolls back without closing) emitted `ResourceWarning`s in Phase 07 tests. | Wrapped all 8 test connections in `contextlib.closing(...)` (in `test_phase07_1_remediation.py`, `test_phase07_2_canonical_history.py`, and `test_phase07_privacy_deletion.py`) and added defensive `try/except: conn.close(); raise` inside `MemoryStore._connect()`. No warning suppression added. | **RESOLVED** |

### Failing-Before → Passing-After Evidence (`verify_phase07_3_independent.py`)

| Probe | Before (Phase 07.3) | After (Phase 07.4) |
|---|---|---|
| `ADV_01_same_turn_nl_forget_concurrent_delete` | `pass: false`, `same_turn_leaked_in_prompt: true`, `warnings: []` | **`pass: true`**, `same_turn_leaked_in_prompt: false`, `warnings: ["stale_history_invalidated_by_deletion_fence"]` |
| `ADV_02_tainted_owner_dispatch_memory_block_leak` | `pass: false`, `leaked_in_system_prompt: true`, `warnings: []` | **`pass: true`**, `leaked_in_system_prompt: false`, `warnings: ["stale_history_invalidated_at_dispatch"]` |
| `ADV_03_retry_dispatch_stale_payload` | `pass: false`, `retry_leaked_in_prompt: true` | **`pass: true`**, `retry_leaked_in_prompt: false`, `warnings: ["retry:...", "stale_context_rebuilt_before_retry", "stale_history_invalidated_by_deletion_fence"]`, `canonical_turns_count: 0` |
| `ADV_04_two_thread_same_pipeline_forget_vs_handle` | `pass: false`, `thread_a_leaked_after_b_committed: true`, `warnings: []` | **`pass: true`**, `thread_a_leaked_after_b_committed: false`, `warnings: ["stale_history_invalidated_at_dispatch", "history_redacted_forgotten_terms:1"]` |
| `ADV_05_real_barrier_slash_forget_race` | `pass: true` | **`pass: true`** |
| `ADV_06_deletion_result_contract_all_paths` | `pass: true` | **`pass: true`** |
| `ADV_07_prior_findings_and_usability` | `pass: true` | **`pass: true`** |

---

## 3. Architecture & Privacy Invariants

### Turn-Local Context Contract (`TurnContext`)
Defined in [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py):
- `turn_id`, `user_id`, `profile_id`, `conversation_id`, `project_id`, `doc_id`
- `base_fence_version`, `validated_fence_version`
- `history_snapshot`, `history_provenance`, `owner_tainted`
- `memory_snapshot`, `memory_block`, `consent_version`, `facts_allowed`, `incomplete_deletion`
- `context_generation`, `status`, `rebuild_count`, `warnings`

**State Machine:** `VALIDATED` → `STALE` → `REBUILD_REQUIRED` → `REVALIDATED` → `DISPATCHED` (or `ABORTED` when `rebuild_count > _MAX_CONTEXT_REBUILDS (2)`).

### Active Model Call-Site Inventory
A repo-wide search (`grep -rn "sqlite3\.connect\|\.chat(\|_call_ollama\|ollama\." jvh/ app.py main.py rag.py retrieval.py`) confirmed **only two** active model invocation call sites in the entire runtime codebase:
1. Initial generation in `ConversationalPipeline.handle()` → routed through **`self._guarded_dispatch(..., is_retry=False)`**.
2. Bounded corrective retry in `ConversationalPipeline.handle()` → routed through **`self._guarded_dispatch(..., is_retry=True, retry_reason=...)`**.
Both call `self._call_ollama()` exclusively inside `_guarded_dispatch()`.

### Dispatch Concurrency Guarantee & Explicit Limitations
- **Linearization point:** Immediately before `self._call_ollama()` inside `_guarded_dispatch()`, after verifying `live_db_fv == turn_ctx.base_fence_version`, live `consent_version`, and `incomplete_deletion`.
- **In-process thread safety:** Protected by `self._state_lock` (`threading.RLock`) for shared dicts/sets only; never held during SQLite I/O or LLM inference.
- **No write-transaction lock during inference:** SQLite write locks are never held across model calls.
- **Post-call check:** Re-reads `post_llm_db_fv != dispatched_fv`. On in-flight deletion, marks `turn_ctx.status = "STALE"`, taints owner if needed, and blocks `_record_canonical_turn()`.
- **Honest unsupported guarantee:** A Python `RLock` does not synchronize unrelated OS processes, and an HTTP request already submitted to Ollama cannot be recalled if an external deletion commits between the final fence read and server receipt.

---

## 4. Verification, Stress & Performance Results

- **Compile check:** `COMPILE_OK` (exit 0)
- **Unit tests (`tests/` with `-W always::ResourceWarning`):** **`194/194 OK`** (`3.448s`, **`0` `ResourceWarning`s**)
- **Legacy tests (`test_profile_memory.py`):** **`13/13 OK`** (`0.003s`)
- **Total automated tests:** **`207/207 OK`**
- **Seeded stress test ([phase07_4_stress_results.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/phase07_4_stress_results.json)):**
  - Seeds: `[101, 202, 303, 404, 505]` · `200` ops · `67` concurrent deletions · `70` stale detections prevented
  - `incorrect_clean_fence_advancements: 0` · `forgotten_info_disclosures: 0` · `deadlocks_or_tx_failures: 0`
  - `total_elapsed_ms: 442.55` · `avg_op_ms: 2.213 ms`
- **Versioned privacy experiments ([privacy_experiments_phase07_4.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments_phase07_4.json)):**
  - Exp A: `BLOCKED_BASELINE` (no fabricated baseline)
  - Exp B/C: `10/10` authorized deletes, `10/10` missing-auth denials, `0` false `DELETED`, `0` metrics leaks, `0` restart resurrections, `0` collateral deletes, `10/10` idempotency conflicts caught, `0` cross-doc checkpoint leaks
  - Normal-turn overhead (fake LLM): `1.482 ms` (vs `1.111 ms` in Phase 07.3; ~`0.37 ms` added for guarded dispatch verification, **`0` extra LLM calls**)

*(Note: During initial stress testing, an accounting bug in the inline stress harness added un-deleted values to `deleted_sentinels` when two `nl_forget_race` turns hit the same `len(history)`-based `op_id_prefix`. The harness was corrected to record only values verified absent from the DB and to use distinct `conversation_id`s per race step. Existing `op_id` idempotency behavior in `pipeline.py` was preserved intentionally.)*

---

## 5. Changed Files

- [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)
- [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py)
- [tests/test_phase07_1_remediation.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_1_remediation.py)
- [tests/test_phase07_2_canonical_history.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_2_canonical_history.py)
- [tests/test_phase07_privacy_deletion.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_privacy_deletion.py)
- [tests/test_phase07_4_turn_context_dispatch.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_4_turn_context_dispatch.py) *(new)*
- [eval/results/phase07/phase07_4_stress_results.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/phase07_4_stress_results.json) *(new)*
- [eval/results/phase07/privacy_experiments_phase07_4.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments_phase07_4.json) *(new)*
- [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [implementation/reports/PHASE_07_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_REPORT.md)
- [implementation/reports/PHASE_07_4_REMEDIATION_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_4_REMEDIATION_REPORT.md) *(new)*

**Ready for independent Phase 07.4 re-review before starting Phase 08.**

