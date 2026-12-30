# Phase 07 & 07.1 Final Independent Review

**Reviewer Role:** Skeptical Independent AI Privacy Engineer & Security-Focused Database Reviewer  
**Date:** `2026-12-30`  
**Reviewed Reports:** [PHASE_07_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_INDEPENDENT_REVIEW.md) · [PHASE_07_1_REMEDIATION_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_1_REMEDIATION_REPORT.md) · [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)  
**Reviewed Code:** [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) · [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py) · [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) · [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py)  
**Raw Eval Artifact:** [run_privacy_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/run_privacy_experiments.py) · [privacy_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase07/privacy_experiments.json)  
**Git HEAD:** `60b4575` (dirty with Phase 06, 07, and 07.1 edits)  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source edits, zero real database modifications, synthetic sentinels and temporary SQLite databases only, Phase 08 not started.

---

## Final Verdict

**`BLOCKED`**

All **three original P0 blockers (`P0-01`, `P0-02`, `P0-03`)**, `P1-02`, `P1-03`, `P2-01`, and `P2-02` are **`RESOLVED`**. However, under the release-blocker policy (*restart-based resurrection of forgotten information is a release blocker*), Phase 07.1 cannot be approved yet because independent adversarial testing uncovered **two reproducible restart-resurrection bypasses** in `P1-01` (**`NOVEL-01`** and **`NOVEL-02`**) that leak forgotten plaintext directly into the outgoing model prompt after restart.

A small, surgical **Phase 07.2** patch (~15 lines in [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) plus two regression tests) will close both blockers.

---

## 1. Original Findings Status Matrix

| Finding ID | Original Severity | Status | Evidence Summary |
|---|---|---|---|
| **`P0-01`** | **P0** | **`RESOLVED`** | Missing recovery handler keeps job in `PARTIAL`, blocks memory reads via `has_incomplete_deletion()`, emits no premature `recovery/DELETED` audit, supports multi-step recovery without duplicate calls, and enforces cross-user recovery isolation. |
| **`P0-02`** | **P0** | **`RESOLVED`** | `execute_deletion()` fails closed for `None`, `""`, `"   "`, `"default"`, `"attacker"`, `"\u200b"`, `"victim\u200b"`, `"victim\x00"`, and `actor_is_authorized=False`. Owner deletion after opt-out still succeeds. *(Minor note: trailing space `"victim "` is stripped to `"victim"`.)* |
| **`P0-03`** | **P0** | **`RESOLVED`** | `_PUBLIC_MEMORY_EVENT_FIELDS` allowlist strips `ephemeral_redaction_tokens`; zero deleted plaintext appears in `resp.metrics`, outgoing prompt, or managed SQLite tables on natural-language `FORGET`. |
| **`P1-01`** | **P1 (release blocker)** | **`PARTIALLY_RESOLVED`** | Direct single-turn post-restart history replay is blocked (`stale_history_invalidated_by_deletion_fence`), **but two novel bypasses resurrect forgotten plaintext into the outgoing model prompt after restart (`NOVEL-01` and `NOVEL-02`).** |
| **`P1-02`** | **P1** | **`RESOLVED`** | Deleting `answer="no"` removes only `memory_facts: 1` with `0` collateral deletions in `"innovation"` checkpoints or `"noted"` episodes. |
| **`P1-03`** | **P1** | **`RESOLVED`** | Reusing deletion `op_id` across different `target_keys`, `scope`, or `doc_id` returns `FAILED / IdempotencyConflictError` and preserves existing data; exact replay returns `ALREADY_ABSENT`. |
| **`P1-04`** | **P1** | **`PARTIALLY_RESOLVED`** | Structured cross-doc checkpoint (`{"last_city": sentinel}` in `doc_A`) is cleaned on global `FACT` forget, and `app.py` now uses a unified `_reset_document_session()` helper across sidebar upload, chat-bar upload, and Remove PDF. **Gap (`NOVEL-03`):** prose-embedded sentinel in a checkpoint value (`doc_B`) survives. |
| **`P2-01`** | **P2** | **`RESOLVED`** | Both `PROJECT_MEMORY` and `DOCUMENT_STATE` deletions redact `idempotency_ops` rows to `status='redacted'`, `result_json='{"redacted":true}'`. |
| **`P2-02`** | **P2** | **`RESOLVED`** | `run_privacy_experiments.py` marks Experiment A honestly as `BLOCKED_BASELINE` (no fabricated numbers) and executes Experiments B and C live against temporary SQLite DBs. |

---

## 2. New Release-Blocking Findings (Novel Adversarial Controls)

### `NOVEL-01` (Blocker) — Post-Restart Correction Override Leaks Forgotten Plaintext Into `system_prompt` Before Fence Invalidation
- **Severity:** **P0 / Release Blocker** (Restart-based resurrection into outgoing model prompt)
- **Exact Source Location:** [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1084-L1106)
- **Root Cause:** `extract_correction_overrides(history, raw)` (line 1084) and `extract_user_name(history, raw)` (line 1085) inspect the **raw, un-invalidated `history`** *before* line 1102 checks `cur_max_fv > seen_fv` and sets `trimmed_history = []`.
- **Reproducible Evidence:**
  1. Store `project = "ZorgonSecret_7742"` and run `/forget project` on `pipe1`.
  2. Restart into a fresh `MemoryStore(db_path)` + `ConversationalPipeline` (`pipe2`).
  3. Call `pipe2.handle(...)` with `history=[{"role": "user", "content": "It's actually ZorgonSecret_7742, not OldProject."}]`.
- **Actual Observed Output:**
  ```json
  {
    "secret_in_system_prompt": true,
    "warnings": ["stale_history_invalidated_by_deletion_fence"],
    "matching_lines": [
      "ACTIVE CORRECTIONS (mandatory): use 'ZorgonSecret_7742' instead of 'OldProject'."
    ]
  }
  ```
- **Required Fix:** Evaluate the deletion-fence check (`cur_max_fv > seen_fv`) *before* calling `extract_correction_overrides(...)` and `extract_user_name(...)`, passing `effective_history = []` whenever stale history is invalidated.

### `NOVEL-02` (Blocker) — Post-Restart Second `/forget` Advances `_seen_fence_versions` and Resurrects Previously Forgotten History
- **Severity:** **P0 / Release Blocker** (Restart-based resurrection into outgoing model prompt)
- **Exact Source Location:** [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L284-L287), [L452-L454](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L452-L454), [L495-L497](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L495-L497)
- **Root Cause:** After a restart, `pipe2._seen_fence_versions[("u1", "p1")]` starts at `0` while the DB's max fence version is `1` (from deleting `city` on `pipe1`). If the user executes `/forget nonexistent_key` (or forgets *any other* fact) on `pipe2`, `pipe2` unconditionally sets `_seen_fence_versions[("u1", "p1")] = 2` (matching `max_fv_in_db = 2`). On the next turn, `cur_max_fv > seen_fv` is `False`, so caller-supplied `history` containing `FirstForgotten_1111` (which is **not** in `pipe2._forgotten_terms`) is accepted unredacted into the outgoing prompt.
- **Reproducible Evidence:**
  1. Store `city = "FirstForgotten_1111"` and run `/forget city` on `pipe1`.
  2. Restart into `pipe2` (`seen_fv = 0`, `max_fv = 1`).
  3. Run `/forget nonexistent_key` on `pipe2` (`seen_fv` becomes `2`, `max_fv` becomes `2`).
  4. Send `"Where do I live?"` with `history` containing `"I live in FirstForgotten_1111."`.
- **Actual Observed Output:**
  ```json
  {
    "pass": false,
    "first_secret_in_prompt": true,
    "seen_fv_after_nonexistent_forget": 2,
    "max_fv_in_db": 2,
    "warnings": []
  }
  ```
- **Required Fix:** Track a per-owner `_history_tainted_by_restart_fence: set[tuple[str, str]]` (or only advance `_seen_fence_versions[key]` to the new fence version if `seen_fv >= pre_forget_max_fv`). Once a fresh process observes a pre-existing deletion fence (`pre_forget_max_fv > seen_fv`), a subsequent `/forget` or natural-language `FORGET` in the same process must **never** mark pre-restart caller-supplied history as trusted.

### `NOVEL-03` (Minor / Non-Blocking Follow-Up) — Prose-Embedded Sentinel Survives in Cross-Doc Checkpoint
- **Severity:** **P2**
- **Exact Source Location:** [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py#L1902-L1955) (`_checkpoint_matches_deletion`)
- **Actual Observed Output:**
  - `doc_A` (`{"last_city": "CrossDocSentinel_6192"}`) → **deleted (`[]`)**.
  - `doc_B` (`{"note": "User previously mentioned living in CrossDocSentinel_6192."}`) → **survived (`sentinel_survives_in_prose_checkpoint: true`)**.
- **Recommended Fix:** Apply the same high-specificity word-boundary check used in `_episode_matches_deletion` to string leaves inside `_checkpoint_matches_deletion` so specific identifiers embedded in prose are cleaned without reintroducing short-word collateral deletion.

---

## 3. Reproduction Summary (9 Requested Scenarios + Novel Controls)

| # | Scenario / Control | Result | Key Evidence |
|---|---|---|---|
| 1 | False `DELETED` when recovery handler absent | **PASS** | `rec_missing={'recovered': 0, 'still_pending': 1}`, `status='PARTIAL'`, no premature `DELETED` audit |
| 2 | Cross-user deletion with missing/invalid auth | **PASS** | All 9 invalid/unauthorized variants → `DENIED / AuthorizationError` (`trailing_space` note) |
| 3 | Deleted plaintext in `memory_events` metrics | **PASS** | Allowlisted keys only; `sentinel_in_metrics=false`, `sentinel_in_prompt=false`, `sentinel_in_db=false` |
| 4 | Restart resurrection via caller-supplied history | **FAIL (`NOVEL-01`, `NOVEL-02`)** | Direct replay blocked, **but** correction-override (`NOVEL-01`) and second-forget (`NOVEL-02`) both leak sentinel into prompt |
| 5 | Short/common-word collateral deletion (`"no"`) | **PASS** | `memory_facts=1`, `conversation_checkpoints=0`, `episodes=0` |
| 6 | Conflicting deletion `op_id` and scope | **PASS** | Diff key/scope/doc → `FAILED / IdempotencyConflictError`; exact replay → `ALREADY_ABSENT` |
| 7 | Cross-document checkpoint leakage | **PARTIAL (`NOVEL-03`)** | Structured `doc_A` cleaned (`0` remaining); prose-embedded `doc_B` survived |
| 8 | Residual `idempotency_ops` metadata | **PASS** | `PROJECT_MEMORY` and `DOCUMENT_STATE` both `redacted` / `{"redacted":true}` |
| 9 | Fabricated / hardcoded benchmark results | **PASS** | Exp A labeled `BLOCKED_BASELINE`; Exp B & C execute live against temp DBs |
| N-C | Multi-step partial recovery + cross-user recovery isolation | **PASS** | `r_other={'recovered': 0, 'still_pending': 0}`, `calls=['step_a_initial', 'step_b_ok']` |
| N-D | 4-state consent matrix on outgoing prompt payload | **PASS** | `(F,F): F`, `(F,T): F`, `(T,F): F`, `(T,T): T` |

---

## 4. Test, Compile & Integrity Verification

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Full unit suite (`tests/`):** **`158/158 OK`** (`3.197s`)
- **Legacy profile memory tests (`test_profile_memory.py`):** **`13/13 OK`** (`0.002s`)
- **Total automated tests:** **`171/171 OK`**
- **Independent adversarial script:** [final_adv_review_phase07.py](file:///home/jitendra-rewar/.gemini/antigravity/brain/9c4c7c6d-cc0e-440f-9baa-12188a233145/scratch/final_adv_review_phase07.py) (synthetic temp DBs only)
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*
- **Source code modified:** **No.** · **Phase 08 started:** **No.**

---

## 5. Required Phase 07.2 Remediation Before Approval

1. **`NOVEL-01` (Blocker):** Move the deletion-fence invalidation check in [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1084-L1106) *above* `extract_correction_overrides(history, raw)` and `extract_user_name(history, raw)` so invalidated history never enters `system_prompt`.
2. **`NOVEL-02` (Blocker):** In [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), prevent `/forget` (including nonexistent keys) or natural-language `FORGET` from advancing `_seen_fence_versions` past an unobserved pre-restart deletion fence.
3. Add regression tests for both `NOVEL-01` and `NOVEL-02` to [tests/test_phase07_1_remediation.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase07_1_remediation.py) (or `test_phase07_2_remediation.py`) and re-run verification.
4. *(Recommended minor follow-up)* Close `NOVEL-03` (high-specificity word-boundary matching for prose strings in `_checkpoint_matches_deletion`) and avoid `.strip()` coercion on `authenticated_user_id` in `execute_deletion()`.

