# Phase 15 Report — Dynamic Prompt Assembly & Total-Context Budget

**Phase:** `15` (`GAP-D4-004`, `GAP-029`, `GAP-CHAT-030`, `FEAT-025`..`026`, `FEAT-029`..`033`)  
**Date:** `2026-12-31`  
**Status:** `IMPLEMENTED_VERIFIED` *(deterministic, privacy, overflow, pairing, evidence allocation, and regression gates verified; live `qwen3:1.7b` inference unrun due to absent `ollama` Python package in `/usr/bin/python3`)*  
**Source Fingerprint (`jvh/*.py`):** `17b61e7fe3a26481` *(matches [phase15_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase15/phase15_experiments.json))*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 1. Context Pipeline Audit & Reproduced Baseline Failures (Task 1)

Audit of `jvh/config.py`, `jvh/memory.py`, `jvh/prompts.py`, `jvh/behaviour_spec.py`, and `jvh/pipeline.py` confirmed:

1. **Fragmented, uncoordinated token budgets:** `CONTEXT_TOKEN_BUDGET = 2800` only capped conversation history; `RAG_MAX_CONTEXT_TOKENS = 900` was **completely unused** across `jvh/`; `system + history + RAG + user + template + num_predict` was never summed against `num_ctx` (`4096`). Direct arithmetic reproduction: `450 + 2800 + 1500 + 300 + 512 = 5562 > 4096`.
2. **Half-turn & oversized-message bugs in `trim_history_to_budget()`:**
   - Iterated message-by-message from newest backward, risking orphaned assistant replies without preceding user turns.
   - Early instructions (e.g. `ALPHA-99`) were dropped (`early_instr_kept=False`).
   - A single newest message exceeding the budget bypassed the cap completely (`6750 > 500` reproduced).
3. **Unconditional memory dump:** `format_memory_prompt_block()` injected every approved fact alphabetically even on simple greetings (`310` wasted tokens on `"Hi!"` with 25 facts).
4. **Uncapped corrective retry prompts:** `_guarded_dispatch(..., is_retry=True)` appended a retry system message without rechecking `num_ctx`.
5. **Uncalibrated token estimation & no template/non-think accounting:** `estimate_tokens()` was never calibrated against Ollama `prompt_eval_count` and omitted ChatML / Qwen3 `<think>\n\n</think>` wrapper overhead.
6. **Note on `jvh/config.py:16`:** Default `MODEL_NAME` in code falls back to `"qwen3:14b"` unless `JVH_MODEL` env var is set (verified `qwen3:1.7b` in Phase 01; unchanged here per scope discipline).

---

## 2. Research Findings Applied (Task 2)

All choices favor zero-dependency, CPU-friendly pure Python suitable for `qwen3:1.7b` on limited RAM:

| Source / Technique | Applicable Gap | Decision | Overhead / Privacy |
|---|---|---|---|
| **Lost in the Middle** (Liu et al., 2023, arXiv:2307.03172) | Relevant passages buried in middle of RAG context | Adopted `_reorder_lost_in_middle()` for `>= 3` passages (best at start & end) | `O(k)` sorting; zero extra deps |
| **LongLLMLingua / LLMLingua / LLMLingua-2** (Microsoft Research, EMNLP 2023 / ACL 2024) | Prompt bloat, question-aware budgeting | Adopted question-aware relevance budgeting & reordering concepts; **rejected** extra compressor models (GPT-2/BERT/LLaMA-7B) due to RAM/CPU cost | Zero extra model RAM |
| **Ollama / llama.cpp prefix reuse** (`prompt_eval_cached_count`, `keep_alive`) | Repeated prefill latency on shared static policy | Adopted static non-personal prefix cache key (`build_static_prefix_cache_key`) strictly excluding private user data | Zero cross-user leakage |
| **Qwen3 ChatML & non-thinking template** (`<|im_start|>`, `<think>\n\n</think>`) | Uncounted template overhead | Added `QWEN3_MSG_OVERHEAD_TOKENS=5`, `QWEN3_NON_THINK_PREFILL_TOKENS=6`, `QWEN3_THINK_RESERVATION_TOKENS=256` | Conservative safety margin |

---

## 3. Architecture & Changed Files

### New Files
- [jvh/context_budget.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/context_budget.py):
  - `ContextComponentType` (all 13 required types), `ContextPriority`, `ContextComponent` (with provenance, scope, fence/consent versions, dependencies, truncation/compression flags).
  - `TokenEstimator` (optional real tokenizer hook, conservative pure-Python ASCII + Devanagari estimator, bounded Ollama `prompt_eval_count` calibration, explicit `source_label`).
  - `ContextBudgetManager` & `BudgetBreakdown` enforcing `num_ctx - num_predict - template_overhead - think_reservation - safety_margin`.
  - `classify_context_mode()` mapping routes/writing contracts to the 10 task-specific context modes.
  - `select_relevant_history()` (paired user/assistant turns, zero half-turns, early-instruction/correction bonus, pending-question anchor, exact deduplication, chronological restoration).
  - `select_relevant_memories()` (zero memory on greetings/tools/external drafts; bounded relevance ranking for other modes; clean interface for Phase 17).
  - `allocate_document_evidence()` (enforces `min(budget, RAG_MAX_CONTEXT_TOKENS)`, page diversity pass, Lost-in-the-Middle reordering).
  - `compress_text_extractive()` (optional opt-in extractive compression protecting digits, dates, negations, commitments, and case-sensitive proper names).
  - `build_static_prefix_cache_key()` (immutable non-personal policy prefix only).
- [tests/test_phase15_context_budget.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase15_context_budget.py) (`11` unit & pipeline integration tests)
- [eval/results/phase15/run_phase15_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase15/run_phase15_experiments.py)
- [eval/results/phase15/phase15_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase15/phase15_experiments.json)

### Modified Files
- [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py):
  - Instantiates `self.budget_manager = ContextBudgetManager()`.
  - Calibrates `self.budget_manager.estimator` from Ollama `prompt_eval_count` when `> 0`.
  - Computes `num_predict` before prompt assembly and allocates RAG hits via `allocate_document_evidence()`.
  - Replaces unconditional memory dump + `trim_history_to_budget()` in `_build_prompt_bundle()` with `select_relevant_memories()` + `select_relevant_history()`.
  - Returns explicit honest overflow message (zero silent truncation of writing sources!) when required content exceeds `available_input_tokens`.
  - Trims oldest **paired** history turns inside `_guarded_dispatch(..., is_retry=True)` if retry instructions push effective tokens past `num_ctx`.
  - Exposes privacy-safe `metrics["context_budget"]` alongside `metrics["behavioral_spec"]`.

---

## 4. Controlled Experiments A / B / C / D (Tasks 15 & 19)

From [phase15_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase15/phase15_experiments.json) (`token_count_source: "estimated"`, `runtime: 26.694 ms`, `peak: 108.34 KB`):

| Experiment | Avg Input Tokens (est.) | Median | P95 | Reduction vs A | Overflow | Expected Retained | Forbidden Absent | Half-Turns |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **A (Baseline)** | `1386.0` | `883` | `3398` | `0.0%` | `0` | `8/8` | `1/8` | `0` |
| **B (Central Budget)** | `977.8` | `605` | `2544` | **`-29.5%`** | `0` | `8/8` | **`8/8`** | `0` |
| **C (Selected: B + Relevance)** | **`436.9`** | **`406`** | **`1204`** | **`-68.5%`** | `0` | **`8/8`** | **`8/8`** | `0` |
| **D (C + Extractive Compression)** | `436.9` | `406` | `1204` | `-68.5%` | `0` | `8/8` | `8/8` | `0` |

**Selection Rationale:** **Experiment C** is enabled by default. It achieved **`-68.5%`** estimated input-token reduction on bloated scenarios while keeping `8/8` expected context, `8/8` forbidden-secret exclusion, `0` overflows, and `0` half-turns with zero extra LLM calls. Extractive compression (Exp D) produced no further savings on these inputs because Exp C already fit cleanly; it remains available as an opt-in helper.

---

## 5. Verification Results

- **Compile check:** `python3 -m compileall -q jvh main.py app.py rag.py retrieval.py tests` → **`COMPILE_OK`**
- **Phase 15 suite (`tests/test_phase15_context_budget.py`):** **`11/11 OK`** (`0.166s`)
- **Adjacent regression suites (Phases 07, 07.4, 08, 09, 10, 11, 12, 13, 14, 15):** **`131/131 OK`** (`test_phase14_writing.py` verified standalone **`10/10 OK`**)
- **Real `data/memory.db` SHA-256:** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 6. Remaining Limitations & Phase 16 Readiness

- **Live `qwen3:1.7b` telemetry:** TTFT, prompt evaluation time, RAM/swap, and live `prompt_eval_count` calibration were **not run** here because `/usr/bin/python3` lacks `ollama` and `faiss`. All reported experiment token counts are honestly labeled `"estimated"`.
- **Phase 17 / 19 / 24 boundaries respected:** Semantic memory ranking remains bounded lexical overlap (Phase 17); multi-hop / versioned hybrid RAG remains Phase 19–20; full host CPU/RAM tuning remains Phase 24.
- **Phase 16 Readiness:** Ready for **independent review of Phase 15**, then Phase 16 (Temporal memory, explicit-year math & deterministic tool correctness).
