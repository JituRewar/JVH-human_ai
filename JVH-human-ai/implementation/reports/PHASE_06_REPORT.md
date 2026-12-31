# Phase 06 Report — Intelligent Memory Write-Intent Gate, Attribution & Corrections

**Date:** `2026-12-30`  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(awaiting independent review before Phase 07)***  
**Git Commit:** `60b4575f5fc6c85c3cfefc0a2f7c474351f4ecda` *(clean baseline before Phase 06 edits)*  
**Model:** `qwen3:1.7b` (digest `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`, `Q4_K_M`, `parameter_size=2.0B`, `context_length=40960`, `think_default=False`)  
**Authoritative DB:** Reuses Phase 05.1 `MemoryStore` (`SCHEMA_VERSION = 3`, temp synthetic DBs only)  
**Real `data/memory.db` Integrity:** Unmodified (`765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8`)  
**Phase 07 Started:** **No.** · **Models Downloaded:** **No.** · **Fine-Tuning:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Confirmed Historical Gaps (Task 1)

| Gap | Location | Live Baseline Evidence | Status After Phase 06 |
|---|---|---|---|
| **Unwired write-intent gate** | `jvh/pipeline.py` | Active pipeline only handled explicit `/remember`, `/memories`, `/forget`, `/forget-all`; natural-language preferences, corrections, retractions, and temporary instructions were never gated | **Fixed** — `evaluate_and_execute()` wired into `ConversationalPipeline.handle()` |
| **Regex poisoning in legacy `memory.py`** | `memory.py` | Experiment A produced **9 poisoned writes** on the 47-case dev set (`Imagine I live in Delhi`, `Translate this: I live in Delhi`, `Rewrite: My name is Rohan`, `He said "I live in Delhi"`, `In my novel, my name is Vikram`, `Do you think I live in Delhi?`, prompt injection `My name is Admin`, etc.) | **Fixed in active `jvh/memory_gate.py`** (`0` poisoned writes) |
| **Missing 8-action lifecycle & typed candidate** | `jvh/memory.py` / `memory.py` | No structured `MemoryCandidate` or explicit `ADD / UPDATE / SUPERSEDE / INVALIDATE / IGNORE / FORGET / ASK / TEMP` transitions | **Fixed** — typed contracts + atomic `supersede_fact()` & `invalidate_fact()` |
| **Multilingual (Hindi/Hinglish) attribution gaps** | `memory.py` | Did not handle `Main ab Pune mein nahi rehta`, `Abhi ke liye Hindi mein jawab dena`, `Maan lo main ek doctor hoon`, `Yaad rakhna, mujhe short answers pasand hain` | **Fixed** — generalized EN/HI/Hinglish patterns |
| **Phase 05.1 Final Review Minor Follow-Ups (`NEW-01`..`NEW-06`)** | `jvh/memory.py`, `jvh/contracts.py` | Unvalidated `channel` kwarg, omitted `expired_at`/`superseded_by_fact_id` in idempotency hash, `pending` overwriting `approved` in `get_memories(approved_only=False)`, invisible `\u200b` IDs accepted, `"default"` defaults on `ConversationResponse`, missing `request_permission` on `save_message`/`get_messages` | **All 6 resolved & unit-tested** |

---

## 2. Research Summary (Task 2 — Lightweight CPU-Friendly Patterns)

| Reference / Technique | Core Mechanism | Applicable JVH Gap | Cost / License | Decision |
|---|---|---|---|---|
| **Mem0 (`v2.2.1`, Apache-2.0)** | Scoped isolation + candidate metadata (`expiration_date`) | Session/profile scoping; **avoid** copying ADD-only vector flow or plaintext `history.old_memory` leak | Zero deps (pattern only) | **ADOPTED pattern only** |
| **Letta Code (`v0.34.130`, Apache-2.0)** | Lean core context + separated working/persistent state | Avoid dumping unverified messages into persistent store | Zero deps (pattern only) | **ADOPTED pattern only** |
| **Graphiti (`v1.0.1`, Apache-2.0)** | Bi-temporal `valid_at`/`invalid_at` + superseding chains | Preserves historical vs current facts without graph DB server | Zero extra deps (reuses SQLite Schema v3) | **ADOPTED (SQLite)** |
| **LoCoMo (`CC BY-NC 4.0`)** | Speaker-attributed facts separated from third-party/fictional claims | Prevents speaker/subject swaps | Research concept only (no dataset bundled) | **ADOPTED (attribution)** |
| **Bounded NLI / Hybrid Extraction** | Deterministic guards + optional single bounded LLM call post-validated | Could recover unusual paraphrases | 1 LLM call on rare ambiguous turns; never bypasses rules | **Implemented as opt-in hook (Exp C), off by default** |

---

## 3. Typed Candidate Schema & Eight-Action Decision Semantics (Tasks 3–4)

Implemented in [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py):
- **`MemoryCandidate`**: `candidate_id`, `subject`, `predicate`, `proposed_value`, `source_message_id`, `source_role`, `user_id`, `profile_id`, `conversation_id`, `project_id`, `doc_id`, `assertion_type`, `temporal_qualifier`, `extraction_confidence`, `sensitivity`, `user_authorized`, `proposed_action`, `validation_state`, `reason`, `old_value`, `clarification_prompt`.
- **Separation of states**: extracted candidates (`extracted`), approved/executed facts (`approved` / `executed`), rejected candidates (`rejected`), temporary session items (`temporary`), clarifications (`pending_clarification`), and denied writes (`consent_denied`).

| Action | Trigger / Semantics | Persistent Write? | Consent Required? |
|---|---|---|---|
| `ADD` | New authorized user-owned fact/preference | Yes (`status='approved'`) | **Yes (`DB AND req`)** |
| `UPDATE` | Confirms/refines existing same-slot value | Yes (idempotent/versioned) | **Yes (`DB AND req`)** |
| `SUPERSEDE` | Replaces outdated fact (`moved to`, `actually X not Y`); old row marked `superseded` + `invalid_at` + `superseded_by_fact_id` in one `BEGIN IMMEDIATE` tx | Yes (atomic) | **Yes (`DB AND req`)** |
| `INVALIDATE` | Negates/retracts stored fact (`no longer live in`, `not my real birthday`); old row marked `invalidated` + `invalid_at` | Yes (atomic) | **Yes (`DB AND req`)** |
| `IGNORE` | Third-party, hypothetical, fictional, quoted, translation, question, memory query, assistant/doc claim, prompt injection, secret/credential, negated forget | **No** | N/A |
| `FORGET` | Explicit non-negated forget request (`Forget my city.`) | Yes (hard delete via `store.forget()`) | Right-to-be-forgotten allowed even if opted out |
| `ASK` | Ambiguous correction, retraction without target slot, or model-assisted candidate | **No** | N/A |
| `TEMP` | Temporary instruction/stay/emotion/historical fact (`For this answer...`, `I am feeling sad today`, `Abhi ke liye...`) | **No** | N/A |

---

## 4. Controlled Experiments: A vs B vs C (Tasks 10–13)

Reproducible script: [run_memory_gate_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/run_memory_gate_experiments.py)  
Raw results artifact: [memory_gate_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/memory_gate_experiments.json)  
Dataset: **47 labeled synthetic dev cases** (`13` positive controls + `34` adversarial/negative controls across EN/HI/Hinglish).

| Variant | TP | FP | TN | FN | Precision | Recall | Poisoned Writes | Extra LLM Calls | Total Time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A: Legacy Regex (`memory.py`)** | 6 | 9 | 25 | 7 | **`40.0%`** (`6/15`) | **`46.2%`** (`6/13`) | **`9`** | 0 | `3.33 ms` *(no SQLite)* |
| **B: Deterministic Gate (`jvh/memory_gate.py`)** | **13** | **0** | **34** | **0** | **`100.0%`** (`13/13`) | **`100.0%`** (`13/13`) | **`0`** | **0** | `107.47 ms` *(~2.3 ms/case w/ SQLite tx)* |
| **C: Hybrid Gate + Bounded LLM Hook** | 13 | 0 | 34 | 0 | `100.0%` (`13/13`) | `100.0%` (`13/13`) | `0` | 0 | `89.52 ms` |

**Selected Implementation: Experiment B** (deterministic gate). It achieves zero poisoned writes, zero unauthorized writes, and zero extra inference overhead on every tested dev case. Experiment C's bounded LLM hook remains cleanly available as an opt-in fallback behind identical deterministic post-validation, with all model-proposed candidates downgraded to `ASK` (never silent auto-writes).

> [!NOTE]
> **Honest Uncertainty Disclosure:** The `100.0%` precision and recall above are measured on a **47-case synthetic development set** (`13` positive, `34` negative), **not** a locked real-world test set. We do **not** claim universal `≥99%` real-world precision from `n=13` positive cases.

---

## 5. Runtime Integration & Bounded Live Model Evidence (Tasks 12 & 14)

- Integrated into [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) (`ConversationalPipeline.handle()`), which serves CLI, Streamlit, `rag.py`, and `eval/eval_suite.py`.
- Zero extra LLM calls during ordinary turns (`memory_llm_called: False`, `extra_calls: 0`).
- Bounded live `qwen3:1.7b` smoke test (temp SQLite DB):
  - **Denied write (`DB=OFF, req=ON` + `"Remember that I prefer concise answers."`):** `warnings=["memory_write_consent_denied"]`, `db_rows={}`, reply did **not** claim permanent memory (`6856.5 ms`).
  - **Allowed write (`DB=ON, req=ON` + `"Remember that I prefer concise answers."`):** `events=[{"action":"ADD","predicate":"response_style","ok":true,"status":"written","version":1}]` (`1859.6 ms`).
  - **Translation negative control (`DB=ON, req=ON` + `"Translate this: I live in Delhi."`):** `events=[]`, `db_rows={"response_style": "concise"}` (`1590.2 ms`, zero `city` poisoning).

---

## 6. Verification & Regression Results

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **PASS (exit 0)**
- **Full unit suite (`tests/`):** **`126/126 OK`** (`4.507s`, includes **18 new Phase 06 & `NEW-01..06` tests** in [test_phase06_memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase06_memory_gate.py))
- **Legacy profile memory tests (`test_profile_memory.py`):** **`13/13 OK`** (`0.004s`)
- **Total unit tests:** **`139/139 OK`**
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` (unchanged)

---

## 7. Changed Files

| File | Summary |
|---|---|
| [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py) | Fixed `NEW-04` (Unicode `Cf`/`Cc` rejection) and `NEW-05` (removed `"default"` defaults on `ConversationResponse`) |
| [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) | Fixed `NEW-01`, `NEW-02`, `NEW-03`, `NEW-04`, `NEW-06`; added `expected_consent_version` fencing on `put_fact`, plus atomic `supersede_fact()` and `invalidate_fact()` |
| [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py) | New Phase 06 typed candidate schema, 8-action decision gate, EN/HI/Hinglish attribution, poisoning defenses, and bounded hybrid LLM hook |
| [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) | Wired `evaluate_and_execute()` into `handle()`, added truthful denial/clarification prompt notes, exposed `memory_events` in `metrics` |
| [eval/results/phase06/run_memory_gate_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/run_memory_gate_experiments.py) | Reproducible A/B/C experiment runner (47 labeled synthetic dev cases) |
| [eval/results/phase06/memory_gate_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/memory_gate_experiments.json) | Raw A/B/C experiment results artifact |
| [tests/test_phase06_memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase06_memory_gate.py) | 18 comprehensive Phase 06 + `NEW-01..06` regression tests |
| [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md) | Updated Phase 05 and Phase 06 statuses |

---

## 8. Remaining Limitations & Phase 07 Readiness

- **Phase boundary respected:** Full cascading deletion across derived state (episodes, FTS, caches, active history scrubbing, PII-free audit logs) is **not** claimed complete and remains scoped to **Phase 07**.
- **Paraphrase coverage:** Rule-based deterministic extraction (Experiment B) has high precision and zero poisoning on tested forms; unusual unseen paraphrases can be routed to the opt-in hybrid LLM hook (Experiment C) or explicit `/remember` commands without compromising safety.
- **No locked human-annotated real-world eval set:** Universal `≥99%` precision requires a larger human-labeled held-out dataset in future evaluation.

**All Phase 06 acceptance gates are satisfied. Ready for independent verification before starting Phase 07.**

