# Phase 15 Independent Review — Dynamic Prompt Assembly & Total-Context Budget

**Reviewer Role:** Skeptical Independent LLM Context-Engineering Researcher, Inference Optimization Specialist, AI Privacy Architect & Senior Python Code Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md) (Phase 15)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_15_REPORT.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_15_REPORT.md)
- [PHASE_14_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_14_INDEPENDENT_REVIEW.md)
- [PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md)
- [jvh/context_budget.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/context_budget.py), [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), [jvh/config.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/config.py), [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py)
- [run_phase15_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase15/run_phase15_experiments.py), [phase15_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase15/phase15_experiments.json)
- [test_phase15_context_budget.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase15_context_budget.py)

**Verified Source Fingerprint (`jvh/*.py`):** `17b61e7fe3a26481` *(matches `phase15_experiments.json` and `PHASE_15_REPORT.md`)*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source code modified, zero real databases modified, zero model downloads, Phase 16 not started.  
**Environment Note:** `/usr/bin/python3` lacks `ollama` and `faiss`. Live `qwen3:1.7b` TTFT, prompt evaluation time, RAM/swap, and live `prompt_eval_count` calibration could not be executed in this environment; all reported experiment token counts are honestly labeled `"estimated"`.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 15 achieves its core engineering objectives with **zero P0 or P1 blockers**:
- One authoritative `ContextBudgetManager` is wired into the active pipeline path.
- `RAG_MAX_CONTEXT_TOKENS = 900` is genuinely enforced and oversized top-1 hits no longer starve strong secondary evidence.
- Required writing sources and mandatory policy instructions are never silently truncated (explicit overflow refusal verified).
- Paired-turn history integrity, early Hinglish instruction retention, correction chronology, duplicate removal, and cross-user isolation all pass independent adversarial probes.
- Single `_call_ollama()` call site strictly behind Phase 07.4 `_guarded_dispatch()`, with `50/50 OK` (`0` `ResourceWarning`s) across Phase 07, 07.4, and 15 suites.

Four minor **P2** follow-ups are documented below (none block Phase 16).

---

## 1. Independent Probe Results

Verification script: [verify_phase15_independent.py](file:///home/vijay/.gemini/antigravity/brain/e5673b20-bf1f-4144-9130-2419d1061881/scratch/verify_phase15_independent.py)

| Probe | Status | Observed Evidence |
|---|---|---|
| Source fingerprint parity (`jvh/*.py` vs artifact) | **PASS** | `17b61e7fe3a26481 == 17b61e7fe3a26481` |
| Active call-site audit | **PASS** | `single_call_ollama_site: true`, `trim_history_to_budget_called_in_pipeline: false`, `allocate_document_evidence` active |
| Multilingual / code / JSON / emoji estimator | **PASS** | `english: 3.61`, `hindi_devanagari: 1.49`, `hinglish: 3.74`, `code: 3.76`, `json: 3.65`, `emoji_mixed: 3.33`, `unbroken_long: 3.79` chars/tok (`src: "estimated"`) |
| Early Hinglish instruction retention (`BETA-88`) | **PASS** | `kept_beta_88: true`, `half_turn: false`, `pairs_kept: 1` |
| Correction chronology (`NEW-CODE-99` after `OLD-CODE-11`) | **PASS** | `has_new_code: true`, `new_is_after_old: true` |
| Oversized top-1 hit does not starve secondary evidence | **PASS** | `pages_kept: [5, 9]`, `dropped_pages: [1]`, `tokens_used: 39` |
| All-huge RAG hits fail safely to empty | **PASS** | `hits_kept: 0`, `dropped_pages: [3]` |
| Tight `num_ctx=1024` + strict RAG + `writing_coach` overflow | **PASS** | `overflow_detected: true`, `llm_calls: 0`, `sys_tok: 543`, `user_tok: 11` (zero silent truncation) |
| Cross-user isolation & static-prefix cache key | **PASS** | `alice_has_bob: false`, `bob_has_alice: false`, `alice_has_own: true`, `bob_has_own: true`, `same_static_prefix_key: true` |
| Phase 07 + 07.4 + 15 tests (`-W always::ResourceWarning`) | **PASS** | **`50/50 OK`** (`1.864s`), **`0` `ResourceWarning`s** |
| Real `data/memory.db` SHA-256 unchanged | **PASS** | `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` |

---

## 2. Findings (P0 / P1 / P2)

### No P0 or P1 Findings

### `P15-01` — P2: Unused Import `trim_history_to_budget` in `jvh/pipeline.py`
- **Location:** `jvh/pipeline.py` imports section (`trim_history_to_budget`)
- **Observed:** Imported in `jvh/pipeline.py` though all history selection now routes through `select_relevant_history()`.
- **Expected:** Remove unused import from `jvh/pipeline.py` (keep `trim_history_to_budget` in `jvh/memory.py` for backward compatibility).
- **Severity:** **P2** (code hygiene)

### `P15-02` — P2: Hardcoded `512`-Token System Estimate Before `allocate_document_evidence()`
- **Location:** `jvh/pipeline.py` (`handle()`, pre-RAG `ev_avail = max(128, pre_budget - 512 - raw_tok)`)
- **Observed:** When the actual system prompt exceeds `512` tokens (e.g., strict book + `writing_coach` = `543` tokens), `ev_avail` slightly overestimates RAG headroom. `_build_prompt_bundle()` subsequently catches the overshoot via `overflow_detected=True` and refuses dispatch (`llm_calls=0`), so **no silent truncation occurs**, though tight-context RAG calls could keep fewer hits cleanly rather than refusing.
- **Expected:** Compute actual `system_prompt` tokens before RAG allocation or tighten `ev_avail` using the measured system prompt cost.
- **Severity:** **P2** (efficiency on tight `num_ctx`)

### `P15-03` — P2: Live `qwen3:1.7b` Telemetry & Calibration Unrun in This Environment
- **Location:** Environment (`/usr/bin/python3` lacks `ollama` and `faiss`)
- **Observed:** Actual `prompt_eval_count`, TTFT, total latency, peak RAM/swap, and end-to-end quality comparisons on live `qwen3:1.7b` remain unrun. `PHASE_15_REPORT.md` discloses this honestly and fabricates no telemetry.
- **Expected:** Run live A/B/C verification on a host with `ollama` and `qwen3:1.7b` installed before claiming production latency gains (tracked through Phase 24).
- **Severity:** **P2** (environment verification gap)

### `P15-04` — P2: Minor Artifact Link Typo in Handoff Summary
- **Location:** Implementation handoff summary (`.json` vs `.py` link label for `run_phase15_experiments.py`)
- **Observed:** Files on disk in `eval/results/phase15/` are properly `run_phase15_experiments.py` and `phase15_experiments.json`; `PHASE_15_REPORT.md` references both accurately.
- **Severity:** **P2** (documentation)

---

## 3. Phase 16 Gate

**`APPROVED_WITH_MINOR_FOLLOWUPS`** — Safe to proceed to **Phase 16** (Temporal memory, explicit-year math & deterministic tool correctness).
