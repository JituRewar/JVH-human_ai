# Phase 05 Report — Authoritative Local-First Memory Store, Consent & Session Checkpoints

**Date:** `2026-12-30`  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(P05.1 remediation complete; awaiting independent re-review — see [PHASE_05_1_REMEDIATION_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_05_1_REMEDIATION_REPORT.md))***  
**Git Commit:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`)  
**Model:** `qwen3:1.7b` (digest `8f68893c685c`, quantization `Q4_K_M`, `num_ctx=4096`, `think_default=False`)  
**SQLite Runtime:** `3.46.1` (`FTS5=True`, `JSON1=False`, `journal_mode=WAL`, `foreign_keys=ON`)  
**Phase 06 Started:** **No.** · **Models Downloaded:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Confirmed Historical Gaps (Task 1)

| Gap | Location | Live Evidence | Status After Phase 05 |
|---|---|---|---|
| **Split-brain persistence** | `memory.py` (JSON) vs `jvh/memory.py` (SQLite) | `app.py` mutated `SessionMemory` (`data/memory/<id>.json`), while `jvh/pipeline.py` used SQLite `MemoryStore` (`data/memory.db`) | **Fixed** — `app.py` and `main.py` now use authoritative SQLite `MemoryStore` |
| **UI consent disconnect (`IND-09`)** | `app.py:151-175` vs `jvh/pipeline.py` | Streamlit consent toggle & forget buttons never reached SQLite | **Fixed** — UI consent checkbox, forget, and forget-all call `MemoryStore` directly |
| **Un-gated passive reads** | `jvh/pipeline.py` | `render_prompt_block()` ran even when `request.memory_consent=False` | **Fixed** — passive prompt reads require `request.memory_consent` OR `consent.allow_facts` |
| **No checkpoints / idempotency / schema version** | `jvh/memory.py` | Legacy v1 schema had only 1 table (`memories`, 0 rows) with no `project_id`/`doc_id`, no consent table, no WAL, no FK enforcement | **Fixed** — Schema v2 with 8 normalized tables, WAL, FK, checksummed versioned checkpoints & `idempotency_ops` |
| **Missing identity validation** | `jvh/memory.py` | Empty or whitespace `user_id`/`profile_id` were accepted | **Fixed** — `MemoryScope.validate()` raises `MemoryIdentityError` on empty/placeholder IDs |

---

## 2. Research Summary (Task 2 — Lightweight Local-First Patterns)

| Technique / Reference | Useful Pattern Adopted | Cost / Overhead | License / Notes | Decision |
|---|---|---|---|---|
| **SQLite WAL + `busy_timeout`** | Concurrent readers alongside writers, 3.2× faster commits | ~44 KB overhead | Public domain (stdlib) | **ADOPTED** |
| **SQLite Foreign Keys + `CHECK` constraints** | Structural isolation & safe cascade semantics | Negligible | Public domain (stdlib) | **ADOPTED** |
| **SQLite FTS5** | Full-text lexical memory search | 2.3× slower writes, 13.8× slower simple scoped reads, +39% disk | Public domain (stdlib) | **DEFERRED to Phase 17** |
| **LangGraph Checkpointing** | Optimistic version check + scoped `conversation_id` + atomic save/restore | Pure-Python JSON + SHA-256 checksum | MIT pattern (no framework installed) | **ADOPTED (minimal)** |
| **Letta / Mem0** | Explicit provenance + lifecycle separation (working / session / persistent / checkpoint) | Zero extra deps | Apache-2.0 pattern | **ADOPTED (storage layer only; extraction deferred to Phase 06)** |
| **Graphiti / LoCoMo / LongMemEval** | Bi-temporal/observation metadata (`episodes` placeholder table) | Zero active overhead | Research patterns | **DEFERRED (Phases 16/18)** |

---

## 3. Storage Alternative Benchmarks (Task 3 — Synthetic, Real SQLite 3.46.1)

| Variant | Rows | Write Total (ms) | Write Med (ms) | Write p95 (ms) | Read Med (ms) | Read p95 (ms) | Concurrency Errors (4×25) | Disk (KB) | Peak RSS (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A: Plain SQLite** | 100 | 2.7 | 0.026 | 0.035 | 0.0080 | 0.0139 | 0 | 44.0 | 414.4 |
| **B: WAL + Scoped Indexes** | 100 | 6.5 | 0.050 | 0.067 | 0.0145 | 0.0498 | 0 | 56.0 | 414.4 |
| **C: WAL + FTS5** | 100 | 13.3 | 0.092 | 0.312 | 0.0799 | 0.1337 | 0 | 88.0 | 414.4 |
| **A: Plain SQLite** | 1000 | 47.5 | 0.033 | 0.086 | 0.0091 | 0.0117 | 0 | 180.0 | 414.4 |
| **B: WAL + Scoped Indexes** | 1000 | **14.7** | **0.013** | **0.021** | **0.0077** | 0.0121 | **0** | 224.0 | 414.4 |
| **C: WAL + FTS5** | 1000 | 33.9 | 0.028 | 0.084 | 0.1064 | 0.1503 | 0 | 312.0 | 414.4 |

**Winner: Experiment B (WAL + FK + Scoped Indexes).** At `n=1000`, B is **3.2× faster** on writes than A and **13.8× faster** on scoped reads than C, with zero concurrency errors and modest disk usage.

---

## 4. Authoritative Schema v2 Diagram

```mermaid
erDiagram
    users_profiles ||--o| memory_consent : "has consent"
    users_profiles ||--o{ memory_facts : "owns scoped facts"
    users_profiles ||--o{ conversation_checkpoints : "owns checkpoints"
    users_profiles ||--o{ persisted_messages : "owns messages"
    users_profiles ||--o{ episodes : "owns episodes"
    users_profiles ||--o{ idempotency_ops : "tracks op_id"

    users_profiles {
        TEXT user_id PK
        TEXT profile_id PK
        TEXT display_label
        TEXT created_at
        TEXT updated_at
    }
    memory_consent {
        TEXT user_id PK
        TEXT profile_id PK
        INT allow_facts
        INT allow_checkpoints
        INT allow_messages
        INT consent_version
    }
    memory_facts {
        INT fact_id PK
        TEXT user_id FK
        TEXT profile_id FK
        TEXT project_id
        TEXT doc_id
        TEXT key
        TEXT value
        TEXT status
        INT version
        TEXT source_type
    }
    conversation_checkpoints {
        TEXT checkpoint_id PK
        TEXT user_id FK
        TEXT profile_id FK
        TEXT conversation_id
        INT version
        TEXT state_json
        TEXT checksum
    }
    persisted_messages {
        TEXT message_id PK
        TEXT user_id FK
        TEXT profile_id FK
        TEXT conversation_id
        INT position
        TEXT role
        TEXT content
    }
    idempotency_ops {
        TEXT op_id PK
        TEXT user_id PK
        TEXT profile_id PK
        TEXT operation
        TEXT status
    }
```

---

## 5. Lifecycle, Consent & Migration Policy

### Lifecycle Separation
1. **Working memory:** per-request prompt context, never persisted.
2. **Session memory:** in-memory conversation history during the active session.
3. **Persistent memory:** consent-gated `memory_facts` (`allow_facts=True` required; `status='approved'`).
4. **Session checkpoints:** consent-gated, SHA-256 checksummed, optimistic-versioned `conversation_checkpoints` (`allow_checkpoints=True` required).

### Safe v1 → v2 Migration & Rollback
- Atomic `BEGIN IMMEDIATE` transaction.
- Preserves legacy `memories` table intact as **`memories_legacy_v1_backup`**.
- Migrates legacy rows with **`status='pending'`** (never auto-approved) and defaults consent flags to `0`.
- Rejects future incompatible schema versions (`MemorySchemaError`) and supports `auto_migrate=False`.
- **Rollback:** Rename `memories_legacy_v1_backup` back to `memories` and restore prior code revision.

> [!NOTE]
> **Disclosure on `data/memory.db`:** Prior to Phase 05, `data/memory.db` was an empty v1 database (`12,288` bytes, `0` rows). During the full `unittest discover -s tests` run, an existing test instantiated `ConversationalPipeline()` without injecting a temp `memory_store`, which ran the v1 → v2 migration on that empty DB (`106,496` bytes, `0` rows in all user/memory/legacy-backup tables, `schema_migrations=[(2, ...)]`). Zero user data was modified or lost.

---

## 6. Changed Files & Verification Results

| File | Change Summary | Linked IDs |
|---|---|---|
| [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) | Authoritative SQLite WAL store, typed contracts, error hierarchy, Schema v2, safe v1→v2 migration, consent gates, checksummed versioned checkpoints, idempotency | `GAP-D4-004`, `GAP-002`, `GAP-020`, `IND-09` |
| [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py) | Added optional `project_id: str = ""` to `ConversationRequest` | `FEAT-051` |
| [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) | Consent-gated passive memory reads (`request.memory_consent` or `consent.allow_facts`), `MemoryScope` scoping | `IND-09`, `FEAT-035`, `FEAT-051` |
| [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py) | Replaced split-brain `SessionMemory` JSON calls with authoritative SQLite `MemoryStore` consent/forget/forget-all controls | `IND-09` |
| [main.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/main.py) | Added `/consent on|off` command wired to authoritative `MemoryStore` | `IND-09` |
| [tests/test_phase05_memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase05_memory.py) | 18 test methods covering all 22 required Phase 05 scenarios | All Phase 05 gates |

### Commands Executed
- `.venv/bin/python -m compileall -q jvh main.py app.py rag.py tests` → **PASS (exit 0)**
- `.venv/bin/python -m unittest discover -s tests -q` → **`101/101 OK`** (`2.933s`)
- `.venv/bin/python -m unittest test_profile_memory.py -q` → **`13/13 OK`** (`0.002s`)
- **Total unit tests:** **`114/114 OK`**
- `.venv/bin/python -m jvh.doctor` → **OK** (`qwen3:1.7b`, `8f68893c685c`, `Q4_K_M`, `ctx_max=40960`)

---

## 7. Remaining Limitations & Phase 06 Readiness

1. **Legacy `memory.py` retained for `test_profile_memory.py`:** No longer imported by `app.py` or `jvh/pipeline.py`.
2. **Advanced extraction / write-intent gate / `ADD|UPDATE|SUPERSEDE`:** Intentionally deferred to **Phase 06**.
3. **Full cascading deletion & derived-state invalidation:** Intentionally deferred to **Phase 07**.
4. **FTS5 / semantic memory search:** Intentionally deferred to **Phase 17**.
5. **Follow-up:** Ensure all existing unit tests inject a temp `MemoryStore` so none touch `data/memory.db` by default (consider defaulting `auto_migrate=False` on `MEMORY_DB_PATH`).

**Readiness:** Phase 05 acceptance gates are satisfied. Ready for independent review before beginning **Phase 06**.

