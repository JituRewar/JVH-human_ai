# Phase 05.1 Remediation Report — Consent Fail-Closed Enforcement, Schema v3 & Storage Integrity

**Date:** `2026-12-30`  
**Prior Verdict:** `BLOCKED` ([PHASE_05_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_05_INDEPENDENT_REVIEW.md))  
**Git Commit:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`)  
**Model:** `qwen3:1.7b` (digest `8f68893c685c`, quantization `Q4_K_M`, `num_ctx=4096`, `think_default=False`)  
**Schema Version:** `SCHEMA_VERSION = 3` (temp synthetic DBs only; real `data/memory.db` untouched at v2)  
**Real DB Integrity:** `data/memory.db` SHA-256 unchanged (`765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8`)  
**Phase 06 Started:** **No.** · **Models Downloaded:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Finding-by-Finding Remediation Matrix

| Finding ID | Root Cause | Implemented Correction | Primary Files Changed | Regression Test(s) | Status |
|---|---|---|---|---|---|
| **`P0-01`** | `pipeline.py:754` used `request.memory_consent or consent_state.allow_facts` with `require_consent=False` | Replaced with centralized fail-closed `authorize_channel(mem_scope, "allow_facts", request_permission=bool(request.memory_consent))` (`AND` semantics) + `require_consent=True, request_permission=bool(request.memory_consent)` | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py), [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) | `test_10_pipeline_respects_consent_flag` (all 4 combinations) | **FIXED** |
| **`P0-02`** | `_handle_memory_command()` called `set_memory(..., require_consent=False)` and `get_memories()` (default `require_consent=False`) | Enforced `authorize_channel()` + `require_consent=True` on `/remember` and `/memories`; truthful denial message when disabled without revealing stored values | [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) | `test_p0_02_remember_and_memories_fail_closed_without_consent` | **FIXED** |
| **`Task 3 (P0)`** | `save_conversation_jsonl()` wrote CLI history unconditionally on `/exit` / `Ctrl+C` | Gated `save_conversation_jsonl(..., allow_persistence: bool = False)` (raises `MemoryConsentError` unless `True`). Separated `allow_messages` consent via `/history-consent on|off` in `main.py` | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py), [main.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/main.py) | `test_task3_save_conversation_jsonl_requires_explicit_authorization` | **FIXED** |
| **`P1-01`** | No saved raw benchmark script or JSON artifact for Phase 05 claims | Created reproducible benchmark script and saved raw JSON artifact under `eval/results/phase05_1/` | [run_storage_benchmark.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase05_1/run_storage_benchmark.py), [storage_benchmark_v3.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase05_1/storage_benchmark_v3.json) | Benchmark script asserts replay, isolation, restart & `0` concurrency errors | **FIXED** |
| **`P1-02`** | Table-level `UNIQUE` blocked coexisting `superseded` + `approved` rows; lacked Phase 06 metadata columns | Schema v3 replaces `UNIQUE` with partial unique index `WHERE status = 'approved'` and adds `subject`, `confidence` (`CHECK 0..1`), `superseded_by_fact_id`, `consent_version`, `valid_at`, `invalid_at`, `expired_at` | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) | `test_p1_02_schema_v3_allows_superseded_and_approved_coexistence` | **FIXED** |
| **`P1-03`** | `MemoryStore()` defaulted to `auto_migrate=True`; `jvh/doctor.py` and `eval_suite.py` instantiated default store | Defaulted `auto_migrate=False`; added read-only `inspect_schema()` and explicit `migrate_database(db_path, authorized=True)`; injected temp `MemoryStore` in `jvh/doctor.py`, `eval/eval_suite.py`, and `test_runtime_config.py` | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py), [jvh/doctor.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/doctor.py), [eval/eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/eval_suite.py) | `test_19_...`, `test_p1_03_explicit_v2_to_v3_migration_and_refusal` | **FIXED** |
| **`P1-04`** | Active `"default"`, `"cli_user"`, `"cli_default"`, `"ui_default"` fallbacks | Disallowed `"default"` in `MemoryScope.validate()` and `ConversationRequest.validate()`; added `generate_ephemeral_identity()` for anonymous sessions across `contracts.py`, `pipeline.py`, `main.py`, `app.py`, `rag.py` | [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py), [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), [main.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/main.py), [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py), [rag.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/rag.py) | `test_p1_04_disallows_shared_default_identity` | **FIXED** |
| **`P1-05`** | `idempotency_ops` PK omitted `operation` and payload hash | Changed PK to `(user_id, profile_id, operation, op_id)` with `target_scope` + `payload_hash`; conflicting payload raises `MemoryVersionConflictError` | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) | `test_p1_05_operation_and_payload_scoped_idempotency`, `test_14_...` | **FIXED** |
| **`Task 8`** | `conversation_checkpoints` uniqueness omitted `project_id`/`doc_id` | Expanded uniqueness and index to `(user_id, profile_id, project_id, doc_id, conversation_id)` and updated save/restore SQL predicates | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) | `test_task8_checkpoint_project_and_doc_scope_isolation` | **FIXED** |
| **`P2-01`** | `rag.py:21` imported unused `SessionMemory` at runtime | Guarded under `if TYPE_CHECKING:` | [rag.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/rag.py) | Full import & compile check | **FIXED** |
| **`P2-02`** | `pipeline.py` queried `get_memories()` then `render_prompt_block()` (double query) | Added `format_memory_prompt_block(mems)` and call it directly on the single authorized fetch | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py), [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) | Full pipeline suite | **FIXED** |
| **`P2-03`** | `app.py` used `require_consent=False` and random profile ID | Switched `app.py` to `require_consent=True, request_permission=True` with unique `session_profile_id` | [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py) | `test_22_...` + compile check | **FIXED** |
| **`P2-04`** | `PRAGMA journal_mode = WAL` executed on every `_connect()` | Moved `PRAGMA journal_mode = WAL` to run once inside `_init_db()` on DB creation/migration | [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) | Benchmark + concurrency suite | **FIXED** |

> **Note on real `data/memory.db`:** As documented in Phase 05, `data/memory.db` was migrated from an empty v1 DB (`12,288` B, `0` rows) to v2 (`106,496` B, `0` rows) prior to Phase 05.1. During Phase 05.1 it was **never modified or migrated to v3** (SHA-256 identical before and after: `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8`).

---

## 2. Consent Truth Table (Enforced at `MemoryStore` Boundary)

| DB Consent (`allow_facts`) | Request Permission (`request.memory_consent`) | Result |
|---|---|---|
| `False` | `False` | **DENIED** |
| `False` | `True` | **DENIED** *(P0-01 fixed)* |
| `True` | `False` | **DENIED** *(P0-01 fixed)* |
| `True` | `True` | **ALLOWED** (only when identity & scope are valid) |

An ordinary request flag never mutates authoritative consent in SQLite. Persistent consent is changed only via explicit `MemoryStore.set_consent()`. Conversation transcript persistence (`allow_messages`) is separated from personal-fact/checkpoint consent (`allow_facts`, `allow_checkpoints`).

---

## 3. Raw Benchmark Artifacts (`eval/results/phase05_1/storage_benchmark_v3.json`)

| Metric | `n=100` (Schema v3) | `n=1000` (Schema v3) |
|---|---:|---:|
| SQLite / Python | `3.46.1` / `3.14.4` | `3.46.1` / `3.14.4` |
| Write Total (ms) | `41.31` | `510.86` |
| Write Median / p95 (ms) | `0.3982` / `0.5592` | `0.4489` / `0.9712` |
| Idempotent Replay Median (ms) | `0.2499` | `0.2811` |
| Read Median / p95 (ms) | `0.2400` / `0.3819` | `0.4032` / `0.5863` |
| Auth Check Median / p95 (ms) | `0.1419` / `0.2541` | `0.1366` / `0.2088` |
| Concurrency `8×25` (ms / errors) | `553.45` / **`0`** | `462.02` / **`0`** |
| Isolation / Restart Verified | `True` / `True` | `True` / `True` |
| Disk DB / WAL (KB) | `308.0` / `0.0` | `800.0` / `0.0` |

*Note: Each operation opens/closes a scoped connection with `BEGIN IMMEDIATE` + FK checks + SHA-256 payload hashing + explicit consent check (fail-closed safety prioritized over raw micro-benchmark speed). Reproduce via `.venv/bin/python eval/results/phase05_1/run_storage_benchmark.py`.*

---

## 4. Verification Results

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Full regression suite:** `.venv/bin/python -m unittest discover -s tests -q` → **`108/108 OK`** (`4.220s`)
- **Legacy profile memory tests:** `.venv/bin/python -m unittest test_profile_memory.py -q` → **`13/13 OK`** (`0.004s`)
- **Total unit tests:** **`121/121 OK`**
- **Runtime doctor:** `.venv/bin/python -m jvh.doctor` → **`OK`** (`qwen3:1.7b`, `8f68893c685c`, `Q4_K_M`, `ctx_max=40960`, temp DB used)
- **Bounded actual-model smoke test:** `qwen3:1.7b`, `latency_ms=1041.9`, `sentinel_leaked=False` (temp DB, `DB=OFF, req=True`)
- **Real `data/memory.db` SHA-256:** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` (unchanged)

---

## 5. Remaining Limitations & Readiness for Independent Re-Review

- Returning opted-in users in Streamlit (`app.py`) do not yet have a UI profile-selection/restore control (anonymous sessions remain safely isolated with unique ephemeral IDs).
- Full cascading deletion & derived-state invalidation remain scoped to **Phase 07**.
- Write-intent extraction & automatic `ADD/UPDATE/SUPERSEDE/INVALIDATE` transitions remain scoped to **Phase 06**.

**All Phase 05.1 acceptance gates are satisfied. Ready for independent re-review before starting Phase 06.**

