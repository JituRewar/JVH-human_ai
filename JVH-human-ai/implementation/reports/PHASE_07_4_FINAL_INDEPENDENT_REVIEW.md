# Phase 07.4 Final Independent Review

**Reviewer Role:** Independent AI Privacy Architect, Concurrent Systems Engineer & Adversarial Software Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:** [PHASE_07_3_FINAL_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_3_FINAL_INDEPENDENT_REVIEW.md) · [PHASE_07_4_REMEDIATION_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_4_REMEDIATION_REPORT.md) · [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md) · [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) · [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py)  
**Git HEAD:** `60b4575f5fc6c85c3cfefc0a2f7c474351f4ecda`  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source code modified, temporary SQLite databases & synthetic sentinels only, Phase 08 not started.

---

## Final Verdict

**`BLOCKED`**

Phase 07.4 successfully fixes **all five** Phase 07.3 findings (`ADV-07.3-01` through `ADV-07.3-05`) and passes **`207/207`** automated tests with **`0` `ResourceWarning`s**. The new `TurnContext` + single `_guarded_dispatch()` boundary is a major architectural improvement, and all active runtime LLM calls go through it.

However, under the release-blocker rule (*do not approve while a reproducible release-blocking privacy violation remains*), Phase 07.4 **cannot be approved for Phase 08** because novel deterministic adversarial testing uncovered **two reproducible P1 privacy/deletion defects**:

1. **`ADV-07.4-01` (P1 — Release Blocker):** Stale `retry_reason` generated from pre-deletion `overrides` survives `TurnContext` rebuild inside `_guarded_dispatch(..., is_retry=True)` and **leaks a concurrently externally deleted secret verbatim into the outgoing Call #2 LLM payload** (`NOVEL_02`).
2. **`ADV-07.4-02` (P1 — Release Blocker):** `op_id_prefix=f"turn:{request.conversation_id}:{len(history)}"` in `handle()` causes a deterministic `IdempotencyConflictError` when two distinct natural-language `FORGET` turns occur in the same `conversation_id` with equal validated `len(history)` (e.g., `0` when tainted or empty). The second deletion **silently fails (`removed: false, status: "FAILED"`)**, leaving the fact persisted in SQLite (`NOVEL_10`).

---

## 1. Active Model Call-Site Audit

Repo-wide search (`grep -rnE "sqlite3\.connect|\.chat\(|_call_ollama|ollama\.|urlopen|requests\.|httpx\.|urllib\." jvh/ app.py main.py rag.py retrieval.py`) confirmed:

| Location | Call | Routed Through `_guarded_dispatch()`? |
|---|---|---|
| [jvh/pipeline.py:1112](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1112) | `self._client.chat(**chat_kwargs)` inside `_call_ollama()` | **Yes** — `_call_ollama()` is private and has only one caller. |
| [jvh/pipeline.py:1389](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1389) | `self._call_ollama(...)` inside `_guarded_dispatch()` | **Yes** — single authoritative dispatch boundary. |
| [jvh/pipeline.py:1830](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1830) | Initial generation in `handle()` | **Yes** (`is_retry=False`). |
| [jvh/pipeline.py:1975](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1975) | Corrective retry in `handle()` | **Yes** (`is_retry=True`, *but stale `retry_reason` leaks — see `ADV-07.4-01`*). |
| `jvh/evaluation/provenance.py:164` / `runner.py:156` | Offline evaluation harness | Not active runtime chat path. |

---

## 2. Independent Reproduction of `ADV-07.3-01` .. `ADV-07.3-05`

Executed via [verify_phase07_3_independent.py](file:///home/jitendra-rewar/.gemini/antigravity/brain/33d48f3a-5a2a-47e6-8aa8-d94043b58ffc/scratch/verify_phase07_3_independent.py) (exit `0`, **`7/7 PASS`**):

| Prior Finding | Probe | Result | Key Evidence |
|---|---|---|---|
| **`ADV-07.3-01`** | `ADV_01_same_turn_nl_forget_concurrent_delete` | **PASS (Resolved)** | `same_turn_leaked_in_prompt: false`, `next_turn_leaked_in_prompt: false`, `warnings: ["stale_history_invalidated_by_deletion_fence"]`, `owner_tainted: true`. |
| **`ADV-07.3-02`** | `ADV_02_tainted_owner_dispatch_memory_block_leak` | **PASS (Resolved)** | `leaked_in_system_prompt: false`, `system_prompt_has_secret: false`, `warnings: ["stale_history_invalidated_at_dispatch"]`. |
| **`ADV-07.3-03`** | `ADV_03_retry_dispatch_stale_payload` | **PASS (Resolved for original probe)** | `num_calls: 2`, `retry_leaked_in_prompt: false`, `canonical_turns_count: 0`, `warnings: ["retry:...", "stale_context_rebuilt_before_retry", "stale_history_invalidated_by_deletion_fence"]`. *(Original probe used capability-claim `retry_reason`, which did not embed a deleted value — see `ADV-07.4-01`.)* |
| **`ADV-07.3-04`** | `ADV_04_two_thread_same_pipeline_forget_vs_handle` | **PASS (Resolved)** | `thread_a_leaked_after_b_committed: false`, `thread_a_warnings: ["stale_history_invalidated_at_dispatch", "history_redacted_forgotten_terms:1"]`. |
| **`ADV-07.3-05`** | `-W always::ResourceWarning` full test run | **PASS (Resolved)** | `194/194 OK` + `13/13 OK` with **`0` `ResourceWarning`s**. |
| Regression | `ADV_05`, `ADV_06`, `ADV_07` | **PASS (Resolved)** | Real barrier slash-forget race, all 8 `DeletionResult` exit paths, metrics plaintext leak check, all 9 invalid auth variants denied, and clean-session usability all **PASS**. |

---

## 3. Novel Deterministic Interleavings & Payload Inspection

Executed via [verify_phase07_4_independent.py](file:///home/jitendra-rewar/.gemini/antigravity/brain/f7c29143-1c75-466b-a2d8-3fb7a2ac42b2/scratch/verify_phase07_4_independent.py):

| Probe | Scenario | Status | Exact Evidence |
|---|---|---|---|
| `NOVEL_01` | Retry `retry_reason` (identity theft) + external delete during Call #1 | **PASS** *(did not trigger retry)* | `num_calls: 1`, `leaked_in_retry_payload: false` (synthetic name `SecretAlice_8842` did not trigger `extract_user_name` on `"Who are you?"` / `"How are you today?"`). |
| **`NOVEL_02`** | **Retry `retry_reason` (correction reversion) + external delete during Call #1** | **FAIL (`ADV-07.4-01`, P1)** | `num_calls: 2`, `leaked_in_retry_payload: true`. Actual Call #2 tail message: `{"role": "system", "content": "Apply active user corrections strictly: use 'SecretZephyr_7711' (not 'OldProj')."}`. |
| `NOVEL_03` | Deletion after memory retrieval, before prompt dispatch | **PASS** | `num_calls: 1`, `leaked_in_payload: false`, `warnings: ["stale_history_invalidated_at_dispatch"]`. |
| `NOVEL_04` | Deletion after prompt construction, before dispatch | **PASS** | `num_calls: 1`, `leaked_in_payload: false`, `warnings: ["stale_history_invalidated_at_dispatch", "stale_history_invalidated_by_deletion_fence"]`. |
| `NOVEL_05` | Deletion during initial inference (in-flight response persistence) | **PASS** | `canonical_turns_count: 0`, `owner_tainted: true`. |
| `NOVEL_06` | Repeated invalidation (`moving_fence`) | **PASS** | `num_llm_calls: 0`, `fence_reads: 6`, `warnings: ["stale_history_invalidated_by_deletion_fence", "stale_history_invalidated_at_dispatch", "context_rebuild_budget_exhausted"]`. |
| `NOVEL_07` | External consent revocation between retrieval and dispatch | **PASS** | `num_calls: 1`, `leaked_in_payload: false`, `warnings: ["stale_history_invalidated_at_dispatch"]`. |
| `NOVEL_08` | Two threads sharing one pipeline (Thread A paused before dispatch, Thread B external delete + taint) | **PASS** | `leaked_in_thread_a: false`, `owner_tainted: true`, `thread_a_warnings: ["stale_history_invalidated_at_dispatch", "stale_history_invalidated_by_deletion_fence"]`. |
| `NOVEL_09` | Already-tainted owner + same-turn NL `FORGET` + concurrent external delete after `get_memories()` | **PASS** | `leaked_in_payload: false`, `warnings: ["stale_history_invalidated_by_deletion_fence", "stale_history_invalidated_at_dispatch"]`. |
| **`NOVEL_10`** | **Two NL `FORGET` turns in same `conversation_id` with equal validated `len(history)` (`0`)** | **FAIL (`ADV-07.4-02`, P1)** | `remaining_memories: {"name": "NameVal_202"}`, `r2_memory_events: [{"action": "FORGET", "predicate": "name", "ok": false, "status": "FAILED", "removed": false, "retained_notice": "Conflicting deletion request for existing op_id; no records were modified."}]`. |

---

## 4. Detailed Findings

### `ADV-07.4-01` — P1 (Release Blocker): Stale `retry_reason` Leaks Concurrently Externally Deleted Secret Into Call #2 Payload

- **Severity:** **P1 / Release Blocker** (Reproducible post-commit disclosure of externally deleted content in outgoing LLM request payload)
- **Location:** [jvh/pipeline.py:1318-1384](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1318-L1384)
- **Root Cause:**
  1. Call #1 runs at `db_fv = 0` with pre-deletion history containing `SecretZephyr_7711` (parsed into `overrides = {"OldProj": "SecretZephyr_7711"}`).
  2. While Call #1 is in flight, an external SQLite connection deletes `project` (`db_fv: 0 -> 1`).
  3. Call #1 returns `"You are currently working on OldProj."`. `_validate_candidate_answer()` produces:
     `retry_reason = "Apply active user corrections strictly: use 'SecretZephyr_7711' (not 'OldProj')."`
  4. `_guarded_dispatch(..., is_retry=True, retry_reason=retry_reason)` correctly detects `fence_stale == True`, taints the owner, discards the old `TurnContext`, and rebuilds `caps`, `overrides`, `user_name`, and `messages` cleanly from empty/revalidated state.
  5. **However**, `retry_reason` is never cleared or recomputed on rebuild. Lines 1375–1383 only scrub `retry_reason` against `self._get_forgotten_terms(owner_key)`. Because the concurrent deletion was **external**, `_forgotten_terms` does not contain `SecretZephyr_7711`.
  6. Call #2 therefore dispatches the deleted secret verbatim in its final system message.
- **Minimal Fix:** Inside `_guarded_dispatch()` when `is_retry` and a context rebuild occurs (`fence_stale or consent_stale or incomplete_stale`), **drop `retry_reason`** (either abort the retry cleanly or set `retry_reason = None` / use a generic value-free instruction) so no pre-rebuild string derived from stale `overrides` or `user_name` can ever enter Call #2.

### `ADV-07.4-02` — P1 (Release Blocker): `op_id_prefix` Collision Silently Drops Second NL `FORGET` in Same Conversation

- **Severity:** **P1 / Release Blocker** (Reproducible silent deletion failure leaving forgotten-requested data persisted in SQLite)
- **Location:** [jvh/pipeline.py:1697](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1697)
- **Root Cause:**
  `op_id_prefix=f"turn:{request.conversation_id}:{len(history)}"` uses the length of the *validated* history snapshot (`history`) as a turn identifier. Whenever an owner is tainted (so `len(history) == 0` when canonical history is empty) or whenever two separate NL `FORGET` turns in the same `conversation_id` happen to pass the same `len(history)`, both turns generate the exact same deletion `op_id`. The second turn fails with `IdempotencyConflictError` (`removed: false, status: "FAILED"`), while the model still replies to the user without removing `"name": "NameVal_202"` from SQLite.
  *(Note: [PHASE_07_4_REMEDIATION_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_4_REMEDIATION_REPORT.md) noted this collision in its stress harness and worked around it by using distinct `conversation_id`s per race step instead of fixing `op_id_prefix`.)*
- **Minimal Fix:** Use the unique per-turn ID `turn_ctx.turn_id` in `op_id_prefix` (e.g., `op_id_prefix=f"turn:{request.conversation_id}:{turn_ctx.turn_id}"`), preserving idempotency within a single turn's deletion fan-out while preventing collisions across distinct turns.

---

## 5. Stated Concurrency Guarantee Verification

The architecture's stated guarantee in `PHASE_07_4_REMEDIATION_REPORT.md` is honest and accurate regarding its scope limits:
- `self._state_lock` (`threading.RLock`) protects shared in-process dictionaries/sets only and is **never** held across SQLite I/O or model inference.
- SQLite write locks are **never** held during model inference.
- **Explicitly unsupported (correctly documented):** Cross-process synchronization via Python `RLock`, and recalling an HTTP request already submitted to Ollama if an external deletion commits between the final fence read and server receipt.

---

## 6. Verification Summary

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Full unit suite (`tests/`, `-W always::ResourceWarning`):** **`194/194 OK`** (`3.830s`, **`0` `ResourceWarning`s**)
- **Legacy suite (`test_profile_memory.py`, `-W always::ResourceWarning`):** **`13/13 OK`** (`0.003s`, **`0` `ResourceWarning`s**)
- **Total automated tests:** **`207/207 OK`**
- **Prior adversarial repro (`verify_phase07_3_independent.py`):** **`7/7 PASS`**
- **Novel adversarial suite (`verify_phase07_4_independent.py`):** **`8/10 PASS`**, **`2/10 FAIL`** (`NOVEL_02` / `ADV-07.4-01`, `NOVEL_10` / `ADV-07.4-02`)
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*
- **Application source code modified:** **No.** · **Phase 08 started:** **No.**

