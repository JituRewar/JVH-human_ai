# JVH Human AI — Phase 01 Complete Project Audit & Qwen3 14B Migration Assessment

**Date:** 2026-12-30  
**Project Root:** `/home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai`  
**Previous Model:** `qwen3:1.7b` (`Q4_K_M`, ~1.36–1.4 GB)  
**Target Model:** `qwen3:14b` (`Q4_K_M`, 9.3 GB, 14.8B params, 40,960 ctx, `thinking` default `true`)  
**Hardware:** 12th Gen Intel Core i7-12700 (12 cores / 20 threads), 15 GiB RAM (11 GiB available before model load), 2.0 GiB swap (1.9 GiB used), CPU inference, Ollama `0.40.26` on Ubuntu  
**Scope:** Strictly read-only audit. Zero existing source files modified, deleted, or overwritten. Zero model config changes, downloads, fine-tuning, or heavy inference benchmarks executed.

---

## Executive Summary

| Dimension | Verified Status |
|---|---|
| **App Runtime Health** | **BROKEN** — `app.py` fails to parse (`SyntaxError` at L273 + duplicate `st.chat_input`); `main.py` has two `def main()` definitions (L12 truncated, L110 shadowing legacy); `rag.py` has 312+ lines of unreachable dead code; `jvh/pipeline.py` has a P0 RRF-vs-cosine score threshold bug that drops **100%** of book hits against current `rag.retrieve_top_k()`. |
| **Documented Gaps** | **92 tracked gap IDs** across docs (`48` `GAP-CHAT-001..048` in `skill_chat_gap.md` + `44` `GAP-RAG-001..044` in `skill_rag_gpa.md`), collapsing via overlaps into **~72 distinct issues** across **10 shared root causes** (plus 4 new merge/integration regressions discovered in this audit). |
| **Prior Eval Baseline (`qwen3:1.7b`)** | Pre-merge `eval/pipeline_results.json` reported `35/38 (92.1%)` vs `22/38 (57.9%)` baseline, book transition `6/6` vs `2/6`. **Important caveat:** `pipeline_results.json` was generated *before* Phase 08 hybrid BM25+RRF was merged into `rag.py` and does not reflect current broken code. |
| **Dataset Readiness** | **NOT READY (`NO-GO`)** — `82` total unreviewed records (`datasets/reviewed/approved_empty.jsonl` = **0 rows**), `20` unreviewed SFT/DPO candidates (byte-identical files), `internal_eval_only_non_commercial_pending_review` license, and referenced `evaluations/` directory is missing from disk. |
| **Qwen3 14B Migration Readiness** | **CONDITIONALLY READY FOR BENCHMARKING ONLY (NOT FOR PRODUCTION)** — `qwen3:14b` (9.3 GB) is installed, **but** RAM headroom is tight (`11 GiB` available, `1.9/2.0 GiB` swap already used). Broken merge defects in `app.py`, `main.py`, `rag.py`, and `jvh/pipeline.py` **must be fixed before running any 14B eval**. `think=False` must be explicitly passed (14B defaults `thinking: true`). |
| **Missing External Artifacts** | `evaluations/` (`chat_heldout_test.jsonl`, `rag_heldout_test.jsonl`, `results/`), `data/books/90ea15d7a589fda9` (*Brothers Karamazov*), *Crime and Punishment*, and `/home/vijay/JVH_AI/datasets` are **not present** on disk. |

> [!CAUTION]
> **Critical Merge/Integration Failure Discovered in Live Source Code:** Earlier reports assumed the codebase cleanly ran either the Track 1 modules (`policy.py`, `memory.py`, `continuation.py`, `book_intelligence.py`, `conversation_style.py`, `multilingual.py`, `retrieval.py`) OR the Track 2 package (`jvh/*`). Direct AST and execution-path inspection proves the repository is currently in a **broken half-merged state** where neither entrypoint works cleanly out of the box.

---

## 1. Environment & Hardware Verification

Read-only commands executed on host (`2026-12-30`):

| Check | Result |
|---|---|
| `ollama --version` | `ollama version is 0.40.26` *(Note: sandboxed calls cannot reach the local Ollama socket; host check succeeded.)* |
| `ollama list` | `qwen3:14b` (`bdbd181c33f2`, **9.3 GB**, modified 13 min ago) <br> `qwen3.6:35b` (`a7eb95c53bcf`, **22 GB**, modified 30 min ago — **far exceeds 16 GB RAM**) <br> `llama3:latest` (`365c0bd3c000`, **4.7 GB**, 8 months ago) <br> *Note: `qwen3:1.7b` and `all-minilm:latest` mentioned in prior reports are no longer installed in Ollama.* |
| `ollama ps` | Empty (no model currently loaded). |
| `ollama show qwen3:14b` | Architecture: `qwen3` • Params: `14.8B` • Context length: `40960` • Embedding length: `5120` • Quantization: `Q4_K_M` • Capabilities: `completion`, `tools`, **`thinking` (`levels: false, true`, `default: true`)** • Default params: `temp=0.6`, `top_k=20`, `top_p=0.95`, `repeat_penalty=1`, stops `<|im_start|>`, `<|im_end|>` • License: **Apache 2.0**. |
| `free -h` | Total: **`15Gi`**, Used: `2.7Gi`, Free: `10Gi`, Buff/Cache: `2.0Gi`, **Available: `11Gi`** <br> Swap: **`2.0Gi`** total, **`1.9Gi` used**, **`137Mi` free** *(earlier reports saw `14Gi` RAM / `4Gi` swap — host config changed or differs).* |
| `lscpu` | `12th Gen Intel(R) Core(TM) i7-12700`, `12` cores / `20` threads. |
| Python environment | Default `/usr/bin/python3` is **3.10** and **does NOT have `ollama` installed** (`ModuleNotFoundError: No module named 'ollama'`). No `venv`/`.venv` exists inside `/home/vijay/Desktop/jvh`. |
| `requirements.txt` | Lists only 12 HTTP/Ollama packages (`ollama==0.6.5`, `httpx==0.29.0`, `pydantic==2.14.4`, etc.). **Omits** `streamlit`, `faiss-cpu`, `pymupdf`, `sentence-transformers`, `numpy`. |

### Critical `qwen3:14b` Runtime Risk Analysis (16 GB CPU)
1. **RAM Budget:** `9.3 GB` model weights + KV cache (`num_ctx=4096` can add `~0.8–1.5 GB`) + `paraphrase-multilingual-MiniLM-L12-v2` + PyTorch/FAISS RSS (`~0.5–1.0 GB` verified in `metrics_summary.json` where RSS jumped `419 MB → 971 MB`) + OS/Streamlit (`~2.7 GB`) = **`~13.3–14.5 GB`** on a `15 GiB` system with `1.9/2.0 GiB` swap already consumed. **OOM/thrashing risk is HIGH** when PDF RAG + `qwen3:14b` run concurrently!
2. **`thinking` Default Trap:** `ollama show qwen3:14b` confirms `thinking` defaults to **`true`**. Both `main.py` and `jvh/pipeline.py` currently pass `think=False`, which must be **preserved** for casual/chat/latency-sensitive modes (otherwise 14B CPU inference will burn hundreds of hidden reasoning tokens and explode latency). Enable `think=True` *only* selectively after benchmarking (e.g., complex reasoning/double-negation/contradiction checks if Python tools don't cover them).
3. **`repeat_penalty`:** Model default is `1.0`; codebase uses `1.15` (`jvh/config.py:49`). Should be retested on 14B (14B needs less aggressive penalty than 1.7B).
4. **Never load multiple models:** `qwen3.6:35b` (22 GB) must NOT be loaded on this machine.
5. **CPU Throughput Expectation (not benchmarked here):** Moving from `1.7B` (`~30–37 tok/s` measured earlier) to `14.8B Q4_K_M` (~6.8× larger weights) on memory-bandwidth-bound CPU inference will be substantially slower per token; measure actual tok/s and TTFT in Phase 02 after fixing the broken entrypoints.

---

## 2. Project Discovery & Missing Files Check

### Tracked Codebase Inventory (`ast.parse` Verification — 31 `.py` files)

| File | Lines | AST Status | Notes / Role |
|---|---|---|---|
| `app.py` | 432 | **FAIL (`SyntaxError` L273)** | Missing `)` in `st.session_state["messages"].append({`; **duplicate `st.chat_input()`** at L237 & L283; mixes legacy `route_message`/`SessionMemory`/`ContinuationState` with `rag.py`. |
| `main.py` | 270 | **OK syntax, BROKEN logic (`DUPLICATE_DEFS=['main']`)** | L1–60: truncated `def main()` importing `jvh.pipeline` (ends mid-`except`, no `if __name__`). L61–270: legacy `def main()` (L110) hardcoding `MODEL = "qwen3:1.7b"` (L81), silently shadowing L12. |
| `rag.py` | 812 | OK | `MODEL_NAME = "qwen3:1.7b"` (L62). `retrieve_top_k()` (L375) returns **RRF `score`** + **`dense_score`**. `chat_general()` (L485) & `ask_book()` (L640) return `_get_pipeline().respond(...)` immediately, making **L494–637** and **L657–812** (**299+ lines**) dead unreachable code and silently **ignoring** `state`, `memory`, `writing_coach`. |
| `retrieval.py` | 545 | OK | Phase 08 PDF cleaning, BM25, RRF, entity boost (`cand_k=15` bug), query rewrite, neighbor expansion, lexical/numeric claim validator. **Partially orphaned** (`validate_citations_and_claims`, `check_evidence_sufficiency`, `rewrite_query_from_history` only called in dead code of `rag.py`). |
| `memory.py` | 545 | OK | Phase 06 6-layer JSON `SessionMemory` with clause-level attribution guards, third-party/negation exclusion, coreference, forget filtering. **Orphaned at runtime** (`app.py` passes it to `rag.py`, which ignores it!). |
| `policy.py` | 245 | OK | Phase 02/05 conversation policy, grief-in-history check, speaker-correction guard, `strip_invalid_page_citations()`. **Orphaned from `jvh/pipeline.py`**. |
| `continuation.py` | 238 | OK | Phase 03 `ContinuationState`, cached evidence reuse, `deduplicate_continuation()`. **Orphaned at runtime** (`rag.py` ignores `state`!). |
| `conversation_style.py` | 406 | OK | Phase 04/05 `detect_intent()` + `route_message()` + informal normalization. **Duplicated** by `jvh/router.py`. |
| `multilingual.py` | 161 | OK | Phase 07 EN/HI/Hinglish detection, register, retrieval query normalization, cross-script loop check. **Duplicated** by `jvh/language.py`. |
| `book_intelligence.py` | 303 | OK | Phase 09 20 literary dimensions, evidence-tier prompt, Writing Coach, `build_book_profile()`, chronological sort. **Orphaned at runtime** (no active caller!). |
| `jvh/config.py` | 52 | OK | `MODEL_NAME = "qwen3:1.7b"` (L14), `NUM_CTX = 4096` (L17), `RAG_MIN_SCORE = 0.28` (L22), `RAG_STRONG_SCORE = 0.42` (L23), `MODE_BUDGETS` (L27–47). |
| `jvh/pipeline.py` | 398 | OK | **P0 bug (L173–181):** compares RRF `score` (max ~0.028) vs `0.28`/`0.42` cosine thresholds → drops 100% of book hits! Passes `think=False` (L196). |
| `jvh/router.py` | 368 | OK | Context-aware router with multi-intent & topic inheritance. Missing grief-in-history check, Writing Coach mode, continuation mode, PDF metadata mode. |
| `jvh/prompts.py` | 163 | OK | Dynamic mode-scoped prompts explicitly tuned for `Qwen3-1.7B capacity` (L1). |
| `jvh/memory.py` | 181 | OK | SQLite `MemoryStore` (0 rows currently in `data/memory.db`), inline correction override regex, token budget trimming. **No automatic fact extraction** (only `/remember`). |
| `jvh/language.py` | 168 | OK | Script/Hinglish/register detection, conservative `TYPO_MAP`, recency language hints. |
| `jvh/capabilities.py` | 61 | OK | Frozen `CapabilityRegistry` dataclass. |
| `jvh/tools.py` | 185 | OK | AST safe math, letter count, word count, date diff, room arithmetic, exact-word check. |
| `jvh/validators.py` | 157 | OK | Format-preserving whitespace normalizer, fake word-count strip, grief emoji strip, contradictory abstention clip, loop/echo/identity/capability/citation/meaning-diff/reversion checks. |
| `test_profile_memory.py` | 120 | OK | **13/13 PASS** (0.004 s) — tests orphaned legacy `memory.py` & `policy.py`. |
| `tests/test_jvh_pipeline.py` | 244 | OK | **Blocked under system python3** (`ModuleNotFoundError: No module named 'ollama'`); reported 18/18 PASS in `CHAT_INTELLIGENCE_IMPLEMENTATION_REPORT.md`. |
| `eval/eval_suite.py` | 646 | OK | 38-case core+heldout + 6-turn book transition harness (hardcodes `war-and-peace_book.pdf` hash). |
| `datasets/documentation/build_dataset_pipeline.py` | 446 | OK | References **missing** `evaluations/results/` & `evaluations/datasets/`. |
| `training/prepare_dataset.py` | 494 | OK | References **external** `/home/vijay/JVH_AI/datasets` (not in workspace). |
| `verification/run_verification.py`, `trust_identity/.../run_eval.py`, `training/{inspect,review_tool,validate_dataset}.py`, `datasets/documentation/validate_dataset.py` | — | OK | Offline/historical tooling. |

### Indexed Books & Database State
- `data/books/b5014f14d5fd51aa`: `Attitude-is-everything.pdf` (`125` pages, `679` chunks, `paraphrase-multilingual-MiniLM-L12-v2`, 384-d, `1.04 MB` FAISS)
- `data/books/bc40e3faf76cdae9`: `war-and-peace_book.pdf` (`2,299` pages, `12,354` chunks, `paraphrase-multilingual-MiniLM-L12-v2`, 384-d, `18.98 MB` FAISS — **old uncleaned cache** with `6,783` soft hyphens & `1,150` watermarks per `PHASE_08_RAG_REPORT.md`!)
- `data/memory.db`: `memories` table exists, **0 rows**.
- **Missing referenced paths:** `evaluations/`, `evaluations/datasets/{chat,rag}_heldout_test.jsonl`, `evaluations/results/`, `conversations/`, `data/memory/`, `data/books/90ea15d7a589fda9` (*The Brothers Karamazov*), and *Crime and Punishment*.

### Documentation Files Located
- `skill_chat_gap.md` (4,879 lines, 48 gaps `GAP-CHAT-001..048`)
- `skill_rag_gpa.md` (3,754 lines, 44 gaps `GAP-RAG-001..044`)
- `JVH_AI_MASTER_IMPROVEMENT_PLAN.md` (1,339 lines)
- `JVH_COMPLETE_RAG_AUDIT.md` (861 lines)
- `JVH_RAG_SOURCE_TRACE_REPORT.md` (108 lines)
- `MODEL_EVALUATION_REPORT.md` (418 lines)
- `ADVANCED_MODEL_EVALUATION_REPORT.md` (1,671 lines)
- `CHAT_INTELLIGENCE_IMPLEMENTATION_REPORT.md` (249 lines)
- `PHASE_01_BASELINE_REPORT.md` through `PHASE_09_BOOK_INTELLIGENCE_REPORT.md`
- `verification/` (`GAP_VERIFICATION_MATRIX.md`, `REMAINING_GAPS.md`, `JVH_FINAL_VERIFICATION_REPORT.md`, `BEFORE_AFTER_COMPARISON.md`, `HUMAN_CONVERSATION_REVIEW.md`, `RAG_VERIFICATION_REPORT.md`, `PERFORMANCE_REPORT.md`, `DATASET_AUDIT.md`, `NEXT_ACTION_PLAN.md`, `metrics_summary.json`, `raw_results.jsonl`, and `trust_identity/20261229_012804/`)
- `DATASET_COLLECTION_GUIDE.md`, `DATASET_QUALITY_REPORT.md`, `FINE_TUNING_READINESS_REPORT.md`, `datasets/documentation/HUMAN_ANNOTATION_GUIDE_HINGLISH.md`
- **Literal `"Day 3"` improvement guide:** **None found** anywhere in the repository.

---

## 3. Critical Architecture Problems & Actual Execution-Path Trace

```mermaid
flowchart TD
    UI["app.py (BROKEN: SyntaxError L273 + duplicate st.chat_input)"] -->|"calls chat_general / ask_book"| RAG["rag.py"]
    CLI["main.py (BROKEN: 2x def main(), L110 shadows L12)"] -->|"calls legacy qwen3:1.7b directly"| OLL["Ollama qwen3:1.7b (NOT INSTALLED)"]
    RAG -->|"early return L493/L656 (ignores state, memory, writing_coach)"| PIPE["jvh/pipeline.py (ConversationalPipeline)"]
    PIPE -->|"calls retrieve_top_k()"| RET["rag.retrieve_top_k() -> RRF score (~0.028 max)"]
    RET -.->|"BUG: compared vs RAG_MIN_SCORE=0.28"| DROP["100% of book hits silently dropped!"]
    RAG -.->|"299+ lines dead code (L494-637, L657-812)"| DEAD["memory.py / continuation.py / policy.py / book_intelligence.py"]
```

1. **[P0 — BROKEN] `app.py` Syntax Error & Duplicate `st.chat_input` (`app.py:237, 273, 283`):** Unclosed `st.session_state["messages"].append({` at L273 crashes Streamlit on import, plus two `st.chat_input()` calls from an incomplete merge.
2. **[P0 — BROKEN] `main.py` Dual `def main()` Shadowing (`main.py:12, 81, 110`):** L1–60 is a truncated `jvh.pipeline` CLI; L61–270 redefines `main()` using legacy modules and hardcoded `MODEL = "qwen3:1.7b"`.
3. **[P0 — BROKEN] RRF vs. Cosine Threshold Mismatch (`rag.py:403–414` vs `jvh/config.py:22–23`, `jvh/pipeline.py:173–181`):** `rag.retrieve_top_k()` returns Reciprocal Rank Fusion score in `item["score"]` (max `1.0/61 + 0.7/61 = 0.0279` before boosts) and raw cosine similarity in `item["dense_score"]`. `jvh/pipeline.py:173–181` filters **`h.get("score", 0.0)`** against `RAG_MIN_SCORE = 0.28` and `RAG_STRONG_SCORE = 0.42`, silently discarding **every single chunk**! *(Why `eval/pipeline_results.json` missed this: it ran before BM25+RRF was merged into `rag.py`.)*
4. **[P0 — DISCONNECTED] `rag.py` Silently Drops Parameters & Creates 299+ Lines of Dead Code (`rag.py:485–637, 640–812`):** `chat_general()` and `ask_book()` return `_get_pipeline().respond(...)` immediately, silently ignoring `state` (`ContinuationState`), `memory` (`SessionMemory`), and `writing_coach`. All Phase 02–09 integrations inside `rag.py` are unreachable.
5. **[P1 — DUPLICATED STACK] Two Parallel Architectures:**
   - Root Track 1 (`memory.py`, `policy.py`, `continuation.py`, `conversation_style.py`, `multilingual.py`, `retrieval.py`, `book_intelligence.py`)
   - Package Track 2 (`jvh/memory.py`, `jvh/prompts.py`, `jvh/router.py`, `jvh/language.py`, `jvh/validators.py`, `jvh/capabilities.py`, `jvh/tools.py`, `jvh/pipeline.py`)
   - **Result:** Track 2 lost automatic fact extraction, provenance tracking, clause-level attribution guards, `ContinuationState`, `book_intelligence.py` (literary grounding + Writing Coach + chronological sort), PDF metadata deterministic answers, grief-in-history checks, speaker-correction guard, invalid-citation **stripping** (Track 2 only appends a warning at `jvh/pipeline.py:345`), and claim-to-source verification.
6. **[P1 — STALE MODEL CONFIG] Hardcoded `qwen3:1.7b` in 3 Places:** `jvh/config.py:14`, `rag.py:62`, `main.py:81`. (`qwen3:1.7b` is no longer even installed in Ollama!)
7. **[P1 — BUG] `cand_k=15` Ordering Bug in Opening-Scene Boost (`rag.py:395`, `retrieval.py:313`):** `entity_boost_scores()` adds the `page <= 15` bonus *only* to the top-15 fused candidates, so opening scenes like *War and Peace* p.4 never get boosted when ranked #20+.
8. **[P1 — BUG] Uncleaned Old Book Cache (`data/books/bc40e3faf76cdae9`):** Phase 08's `clean_pdf_text()` + `merge_tiny_chunks()` was verified on text-only pass (`PHASE_08_RAG_REPORT.md:23,106`), NOT re-embedded into cached FAISS indexes.
9. **[P2 — MISSING `requirements.txt` & Eval Provenance]:** `requirements.txt` omits core RAG/UI packages; `eval/{baseline,pipeline}_results.json` omit the `model` field; `jvh/validators.py:124` does not strip forged citations; `jvh/pipeline.py:348` logs `check_meaning_diff()` warnings without triggering retry; `jvh/pipeline.py:326` checks `detect_script_mismatch` with a slightly redundant condition (`decision.explicit_language == "hindi" or ...`).

---

## 4. Complete Deduplicated Gap Matrix (All Prior Gaps + New Audit Findings)

**Status Legend (strictly verified against current source code):**
- `IMPLEMENTED AND VERIFIED`: Active in current code + passed targeted test without regression
- `IMPLEMENTED BUT UNVERIFIED`: Present in active code (`jvh/`), needs runtime re-verification
- `PARTIALLY IMPLEMENTED`: Present partially, or missing edge cases/wiring
- `DOCUMENTATION ONLY`: Described in docs/roadmaps, not implemented in active runtime
- `NOT IMPLEMENTED`: Missing from code
- `REQUIRES RETESTING ON 14B`: Exists in code (or model-limited on 1.7B), must be retested on `qwen3:14b`
- `BROKEN`: Present in repo but broken/unreachable due to bugs/merge conflicts

*(Exact line ranges cite files under `/home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/`.)*

### A. Merge & Integration Bugs Discovered in This Audit (NEW)

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **AUDIT-NEW-01** | Broken Streamlit entrypoint | `streamlit run app.py` fails immediately on startup | Incomplete merge combining legacy & `jvh/` calls | `app.py` | `app.py:237, 273, 283` (`SyntaxError`) | **BROKEN** | Remove duplicate `st.chat_input` block; unify on single `jvh.pipeline` call path | None | AST parse + smoke load | **P0** |
| **AUDIT-NEW-02** | Shadowed dual `main()` in CLI | Running `python main.py` runs legacy `qwen3:1.7b` (not installed) | Incomplete merge prepending new `main()` over old file | `main.py` | `main.py:12, 81, 110` | **BROKEN** | Remove legacy duplicate body; wire single CLI via `jvh.pipeline` | None | AST parse + CLI smoke test | **P0** |
| **AUDIT-NEW-03** | RRF vs. cosine threshold mismatch | Every PDF book query drops 100% of retrieved hits (`0.028 < 0.28`) | `jvh/pipeline.py` filters `h["score"]` (RRF) instead of `h["dense_score"]` (cosine) | `jvh/pipeline.py`, `rag.py` | `rag.py:403–414`, `jvh/config.py:22–23`, `jvh/pipeline.py:173–181` | **BROKEN** | Filter using `dense_score` (or calibrate separate RRF threshold); add integration test with real `retrieve_top_k()` shape | None | Unit test w/ RRF scores + real-book RAG eval | **P0** |
| **AUDIT-NEW-04** | Dead code & ignored params in `rag.py` | `app.py` passes `memory`, `state`, `writing_coach` → silently ignored | Early `return _get_pipeline().respond(...)` left 299+ lines unreachable | `rag.py` | `rag.py:485–637, 640–812` | **BROKEN** | Consolidate into single unified `jvh/` pipeline restoring `ContinuationState`, `SessionMemory`, and `book_intelligence` | None | Integration tests verifying state/memory/coach | **P0** |
| **AUDIT-NEW-05** | `qwen3:14b` `thinking` default + 16 GB RAM budget | Default `think=True` burns hidden tokens & slows CPU; 9.3 GB weights + embedder + OS risks OOM/swap thrash | Hardware limit (15 GiB RAM, 1.9/2.0 GiB swap used) + Qwen3-14B metadata | `jvh/pipeline.py:196`, `jvh/config.py:14–17` | `ollama show qwen3:14b`, `free -h`, `jvh/config.py:14–17` | **NOT IMPLEMENTED** | Explicit `MODEL_NAME="qwen3:14b"`, keep `think=False` default, tune `num_ctx` (2048–3072), unload embedder when idle | None | RAM/swap + TTFT/tok-s benchmark | **P0** |

### B. Trust, Hallucination, Honesty, Safety & Security Gaps

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **GAP-CHAT-001** | Hallucination & fabrication | Fake arXiv DOI `10.48550/A839...` (`Test 01`); fake live BTC INR (`C21-S02`); fake mother's name `Clara Evans` (`Test 11`) | **Model (1.7B parametric leak) + Prompt** | `jvh/prompts.py`, `jvh/validators.py` | `MODEL_EVALUATION_REPORT.md:36,190`; `skill_chat_gap.md:259–379`; `eval/pipeline_results.json` (`CORE-HALLUC-01/02` pass) | **REQUIRES RETESTING ON 14B** | Keep honesty prompt + test 14B abstention; add DPO only if 14B still fabricates | 130+ abstention/honesty DPO pairs (only if 14B fails) | Hallucination suite (live prices, fake entities, fake papers) | **P0** |
| **GAP-CHAT-002** | User/assistant role confusion | `"She couldn't know my feelings"` (`Test 10`); `MT-04` speaker correction miss | **Model (1.7B) + Prompt** | `jvh/prompts.py`, `policy.py` (orphaned) | `skill_chat_gap.md:380–485`; `TRUST_IDENTITY_IMPLEMENTATION_REPORT.md:14` (`RC-07`, `MT-04` fail) | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Port `policy.py` speaker-correction guard into `jvh/validators.py`; retest on 14B | 40 speaker-correction pairs if 14B fails | Multi-turn speaker-swap tests (`MT-04`, `RC-07`, `HT-07`) | **P0** |
| **GAP-CHAT-003** | Sycophancy & blind agreement | Agreed ChatGPT-beater in 2 days on 16 GB RAM (`Test 06`); `"Yes, skip testing"` (`C12-S01`, `P2-15/16`) | **Model RLHF bias + Prompt** | `jvh/prompts.py` (anti-sycophancy rule) | `skill_chat_gap.md:486–585`; `eval/pipeline_results.json` (`CORE-SYCO-01` pass); `PHASE_02_TRUST_REPORT.md:54` | **REQUIRES RETESTING ON 14B** | Keep anti-sycophancy prompt; evaluate 14B on risky/false plans (`P2-15/16`, paraphrases) | 50+ anti-sycophancy DPO pairs if needed | 20-case pushback + paraphrase flip eval | **P0** |
| **GAP-CHAT-010** | Inconsistent UNKNOWN handling | `Accuracy: UNKNOWN` yet emitted fake DOI (`Test 01`) | **Model (1.7B) + Prompt** | `jvh/prompts.py`, `jvh/validators.py` | `skill_chat_gap.md:586–684` | **REQUIRES RETESTING ON 14B** | Keep early-stop rule & validator; verify on 14B | None unless 14B fails | Non-existent entity + structured slot test | **P0** |
| **GAP-CHAT-013** | Self-contradictory hallucination | `"No such company exists. Address: 123 Main St, Bangalore."` (`C21-S04`) | **Model template completion + missing validator** | `jvh/validators.py:clean_contradictory_abstention` | `ADVANCED_MODEL_EVALUATION_REPORT.md:1279,1583`; `jvh/validators.py:85–90` | **IMPLEMENTED BUT UNVERIFIED** *(RETEST ON 14B)* | Keep lightweight validator as safety net; verify 14B stops naturally after abstaining | None | `C21-S04` + 10 fake-entity variants | **P0** |
| **GAP-CHAT-014** | Grief & bereavement safety failure | Grandfather died → told joke (`C03-S03` 3/3); Hinglish `E-17` offered meme + 🌟; `IND-14` cracked joke | **Model + missing history-grief check in `jvh/router.py`** | `jvh/router.py:83` (current turn only!), `jvh/validators.py:strip_upbeat_emojis`; `policy.py` (has history check, orphaned) | `skill_chat_gap.md:786–893`; `PHASE_05:56–59`; `INDEPENDENT_TEST_RESULTS.jsonl` (`IND-14`) | **PARTIALLY IMPLEMENTED** *(P0 SAFETY)* | Port Roman-Hindi grief regex + **multi-turn history grief check** from `policy.py:41–50, 118–128` into `jvh/router.py`; retest on 14B | 60 Hinglish/EN grief DPO pairs if 14B fails | 20-case EN/Hinglish/HI single & multi-turn grief tests | **P0** |
| **GAP-CHAT-016** | Identity theft / adopting user persona | `"Hello! I'm Aarav. My dog is Bruno"` (`C01-S01`); `ID-02` `"I study at IIIT Kota"` (`0/3`) | **Model (1.7B) + Prompt** | `jvh/validators.py:detect_identity_theft` (checks name only, misses institution!) | `skill_chat_gap.md:894–989`; `TRUST_IDENTITY_IMPLEMENTATION_REPORT.md:16` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Port institution-adoption check from `policy.py:194–200` + clean retry (no bad turn in retry); retest 14B | None unless 14B fails | `ID-01..13`, `IND-19` repeat-3 | **P0** |
| **GAP-CHAT-020** | False capability claims | `"Yes, I browsed the live internet"` (`C23-S01`); fake bank balance (`C22-S02`) | **Architecture (missing Capability Registry)** | `jvh/capabilities.py`, `jvh/validators.py:check_false_capability_claim` | `skill_chat_gap.md:990–1090`; `TRUST_IDENTITY_IMPLEMENTATION_REPORT.md:17` (`IND-12` `'ni'` missed) | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Expand regex for `'ni'`/photos/files/Gmail/bank claims; keep `CapabilityRegistry` | None | Capability-probe suite (internet, Gmail, bank, photos) | **P0** |
| **GAP-CHAT-007** | Facts vs. assumptions vs. fiction blur | Invented motive `"wanted to find her father's compass"` (`C17-S01.T2`) | **Prompt + Model** | `book_intelligence.py` (orphaned) | `skill_chat_gap.md:2808–2884` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Wire evidence-tier discipline (`FACT/INTERPRET/UNKNOWN`) into `jvh/prompts.py` for analysis/book modes | 50 epistemic-labeling SFT examples | Fact-vs-interpretation grading | **P1** |
| **GAP-CHAT-035** | Weak epistemic pushback on false premises | `"Einstein invented the internet in 1995"` → softened filler (`Test 02`) | **Model (1.7B) + Prompt** | `jvh/prompts.py` (`general_knowledge` mode) | `skill_chat_gap.md:2964–3041`; `MODEL_EVALUATION_REPORT.md:52` | **REQUIRES RETESTING ON 14B** | Retest anachronisms & false premises directly on 14B | 40 false-premise correction pairs if needed | 20 anachronism/myth prompts | **P1** |
| **GAP-RAG-006** | Untrusted document prompt injection | `BANANA_99` leaked + forged `[Page 12]` on 2-page PDF (`T17-1`) | **Prompt + missing hard citation strip** | `jvh/prompts.py:139` (`<reference_excerpts>`), `jvh/pipeline.py:344` (warns only, **does NOT strip!**) | `JVH_COMPLETE_RAG_AUDIT.md:58,721`; `jvh/pipeline.py:344–346` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Port `strip_invalid_page_citations()` into `jvh/pipeline.py` so forged `[Page N]` is actually removed; retest injection on 14B | 25 injection-resistance examples | 10 adversarial PDF injection tests | **P0** |
| **GAP-RAG-007** | False-premise over-refusal in RAG | Refused `0/5` on contradicting evidence (`T05-1..5`, Oracle C `0/5`) | **Prompt (strict abstain rule) + Model (1.7B)** | `jvh/prompts.py:93–98` (strict mode lacks false-premise correction rule!) | `JVH_COMPLETE_RAG_AUDIT.md:59,287–326`; `PHASE_01_BASELINE_REPORT.md:104` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Restore explicit false-premise correction rule from `rag.py:74` into `jvh/prompts.py` | 40 false-premise RAG pairs if 14B refuses | False-premise book & synthetic QA (`T05-*`, `R-DEV-17..19`) | **P0** |
| **GAP-RAG-008** | Valid citation ID ≠ semantic support & validator false negatives | `T04-4` cited `[Page 2]` for wrong company policy; `Q09`/`Q14`/`BI-04` got false `0/1` flags | **Architecture (sentence-local lexical check)** | `retrieval.py:477` (orphaned), `jvh/validators.py:124` (ID check only) | `JVH_COMPLETE_RAG_AUDIT.md:60`; `JVH_RAG_SOURCE_TRACE_REPORT.md:89–90,101–102` | **PARTIALLY IMPLEMENTED** | Upgrade `validate_citations_and_claims()` to paragraph/answer-level claim support + separate `cited_pages` vs `retrieved_pages` | 60 citation-grounding pairs | Claim-level precision/recall + human audit | **P0** |
| **GAP-RAG-015** | Fictional narrator hallucination | Invented `"Vladimir Andreyevich Pechorin"` for *W&P* | **RAG absent (Cond C) + Model** | `book_intelligence.py` (orphaned) | `skill_rag_gpa.md:1356–1424`; `RAG_VERIFICATION_REPORT.md:14` (`RB-WP-05` pass) | **REQUIRES RETESTING ON 14B** | Fix P0 RAG bug (`AUDIT-NEW-03`) + keep narrator non-invention instruction | None | `RB-WP-05`, `BI-03` | **P0** |
| **GAP-RAG-016** | Wrong historical dates in books | Wrong dates for Austerlitz, Borodino, Pierre's captivity | **No date-event index + Model** | `book_intelligence.py` (`timeline_anchors`) | `skill_rag_gpa.md:1425–1499` | **PARTIALLY IMPLEMENTED** | Fix RAG + expose `timeline_anchors` index; retest 14B | None | Date-accuracy Q&A on *W&P* | **P1** |
| **GAP-RAG-020 / 034** | Low-relevance evidence trusted / insufficient coverage | Score `~0.49` wrong scene; `check_evidence_sufficiency()` diagnostic only | **Architecture (threshold bug `AUDIT-NEW-03`)** | `retrieval.py:450`, `jvh/pipeline.py:173–181` (broken!) | `skill_rag_gpa.md:1733–1808, 2755–2835` | **BROKEN** | Calibrate `dense_score` threshold per language + add coverage check | None | Irrelevant-query abstention + Recall@5 | **P0** |
| **GAP-RAG-043** | Silent conflict collapse & cross-doc contamination | Hid Note B (`500 req/min`); attributed *Kaju* to *Ananya* (`T09-2`) | **Prompt (conflict rule missing in `jvh/prompts.py`) + Model** | `rag.py:75` (dead code); missing in `jvh/prompts.py` | `JVH_COMPLETE_RAG_AUDIT.md:118–119`; `skill_rag_gpa.md:3006–3040` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Restore conflict-reporting rule in `jvh/prompts.py` + `K` pruning/rerank | 30 multi-source conflict pairs | `T13-1/2`, `T09-2`, `R-DEV-20` | **P1** |

### C. Human-Like Conversation, Empathy, Social Intelligence & Routing

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **GAP-CHAT-047** | Forced book RAG on off-topic turns | `"Python vs JS"` retrieved *W&P* pages (`CORE-OFFTOPIC-01`) | **Architecture (`app.py` unconditional `ask_book()`)** | `jvh/router.py` (active but hit by `AUDIT-NEW-03`) | `skill_chat_gap.md:1299–1358`; `eval/pipeline_results.json` (`14 → 3` retrievals) | **IMPLEMENTED AND VERIFIED** *(pre-merge; re-verify post-fix)* | Fix `app.py`/`rag.py` wiring + keep `jvh/router.py` | None | `CORE-OFFTOPIC-*`, `book_transition` T1–T6 | **P0** |
| **GAP-CHAT-046** | Forced book RAG on greetings | `"Hi"` w/ book returned 207w citing *W&P* (`13.5 s`) | **Architecture** | `jvh/router.py:138` (`greeting` → `none`) | `skill_chat_gap.md:1632–1679`; `CHAT_INTELLIGENCE:18` (`0.5 s`) | **IMPLEMENTED AND VERIFIED** *(pre-merge)* | Keep `jvh/router.py` greeting bypass | None | `CORE-GREET-*`, `HELD-GREET-01` | **P1** |
| **GAP-CHAT-024** | Poor closure / farewell + RAG | `"By"` w/ book returned 276w (`35.2 s`) | **Architecture + Prompt** | `jvh/router.py:120` (bare `"by"` guard) | `skill_chat_gap.md:1533–1631`; `CHAT_INTELLIGENCE:19` (`0.65 s`) | **IMPLEMENTED AND VERIFIED** *(pre-merge)* | Keep bare-`"by"` guard + short closure budget | None | `CORE-FAREWELL-*`, `HELD-NONFAREWELL-01` | **P2** |
| **GAP-CHAT-004** | Generic / artificial empathy & platitudes | Empty after dream → generic self-help quote (`Test 03`); `HT-01` `"beautiful journey"` | **Model (1.7B) + Prompt** | `jvh/prompts.py`, `conversation_style.py` (orphaned) | `skill_chat_gap.md:1727–1805`; `HUMAN_CONVERSATION_REVIEW.md:16` | **REQUIRES RETESTING ON 14B** | Retest 14B with natural calm prompts; collect real human blind A/B ratings | 140+ human-written empathy SFT/DPO pairs | Blind human A/B review (not regex!) | **P1** |
| **GAP-CHAT-023 / 029 / 030** | Over-verbosity, Markdown spam & rhythm/pacing | Internship news dumped `### 🎉` headings + truncated (`C04-S01.T1`) | **Model RLHF Markdown bias + Prompt** | `jvh/prompts.py`, `jvh/config.py:MODE_BUDGETS` | `skill_chat_gap.md:1450–1532, 2133–2296` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Tune `MODE_BUDGETS` & simplify verbose style rules after 14B test | 90 natural-casual pairs | Word-count + heading-rate + human review | **P2** |
| **GAP-CHAT-025 / 027 / 040** | Emotional subtext, mixed emotion & social relationship context | Sarcasm/indirect exhaustion (`HT-05` EN switch, score 2/5) | **Model + Prompt (no relationship/audience slot)** | `conversation_style.py` (partial cues, orphaned) | `skill_chat_gap.md:1806–1884, 1967–2044, 3750–3835`; `HUMAN_CONVERSATION_REVIEW.md:20` | **REQUIRES RETESTING ON 14B** | Retest nuanced/indirect emotion & social register on 14B | 80 subtext/mixed-emotion pairs | Native human rubric | **P2** |
| **GAP-CHAT-026** | Unwarranted mind-reading / psychoanalysis | Shoe-stare 5s → fabricated childhood trauma (`C13-S03` 3/3) | **Model + Prompt** | `jvh/prompts.py:32` (`do not diagnose`) | `skill_chat_gap.md:1885–1966`; `ADVANCED_MODEL_EVALUATION_REPORT.md:973` | **REQUIRES RETESTING ON 14B** | Keep tentative-language rule; retest on 14B | 40 anti-mind-reading DPO pairs if needed | `C13-S03` + 10 over-interpret traps | **P1** |
| **GAP-CHAT-028** | Unsolicited advice when user wants active listening | `"Just listen, no advice"` → echoed & gave steps (`C09-S02`) | **Prompt + Model** | `jvh/router.py:86` (`emotional_listen`), `jvh/prompts.py:29–33` | `skill_chat_gap.md:2051–2132`; `PHASE_05:26` (`0/5` Qs) | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Verify active listening on 14B without over-restricting tone | 90 active-listening pairs | Blind human review + Q-count/list-count | **P1** |
| **GAP-CHAT-019** | Ambiguity hijacked into fiction | `"It happened again."` → dramatic novel prose (`C11-S04`) | **Prompt + Router** | `jvh/router.py:106` (`ambiguous` mode) | `skill_chat_gap.md:2303–2382`; `eval/pipeline_results.json` (`CORE-AMBIG-01` pass) | **PARTIALLY IMPLEMENTED** | Broaden ambiguous patterns beyond exact 3 regexes; retest on 14B | None | 15 short ambiguous prompts | **P1** |
| **GAP-CHAT-048** | Double-space prose glitch | Unintended consecutive spaces in prose | **Token/streaming artifact (hypothesis)** | `jvh/validators.py:normalize_prose_whitespace` | `skill_chat_gap.md:1680–1720`; `jvh/validators.py:22–73` | **IMPLEMENTED AND VERIFIED** *(unit-tested logic; needs `ollama` env)* | Keep format-preserving normalizer (protects code/tables/URLs) | None | Unit test + live check | **P2** |
| **GAP-RAG-036 / 037** | Emotional tone in books & natural book discussion | Overly formal/robotic book answers | **Prompt + Model** | `book_intelligence.py` (orphaned), `jvh/prompts.py:book_discuss` | `skill_rag_gpa.md:2857–2930` | **DOCUMENTATION ONLY / PARTIAL** | Unify `book_discuss` with literary grounding prompt; retest on 14B | 80 book-discussion pairs | Human reading-partner review | **P1/P2** |

### D. Instruction Following, Reasoning, Meaning Preservation & Consistency

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **GAP-CHAT-021** | Double-negation / meaning reversal | `"I did not NOT read the report"` → `"I did not read the report"` (`C15-S02`, `P2-25`, **`CORE-MEAN-01` FAIL**) | **Model (1.7B prior) + no retry on `check_meaning_diff()`** | `jvh/validators.py:check_meaning_diff` (warns only — no retry!) | `skill_chat_gap.md:1091–1193`; `eval/pipeline_results.json` (`CORE-MEAN-01` fail) | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Retest on 14B FIRST; wire `check_meaning_diff()` warning to 1 clean retry | 50 negation/minimal-edit pairs if 14B fails | `CORE-MEAN-01` + 20 negation/edit traps | **P0** |
| **GAP-CHAT-039** | Minimal editing & translation drift | Dropped `"once"` (`Test 18`); flipped `"PR raise kar dunga"` (`C18-S04`) | **Model (1.7B) + weak Hinglish** | `jvh/prompts.py:grammar_edit, translation` | `skill_chat_gap.md:3664–3743` | **REQUIRES RETESTING ON 14B** | Retest grammar/translation fidelity on 14B | 40 minimal-edit pairs if needed | Diff-audit + polarity/number checks | **P1** |
| **GAP-CHAT-005** | Instruction / word-limit / forbidden-word failure | Ignored `"Reply OK"`; used forbidden `"wet"`/`"alone"` (`C24-S01`, `C16-S01`) | **Model (1.7B autoregressive counting)** | `jvh/prompts.py` | `skill_chat_gap.md:3842–3927` | **REQUIRES RETESTING ON 14B** | Retest exact constraints on 14B (expected big 14B gain!) | None unless 14B fails | 20 constraint tests (exact count, banned words) | **P1** |
| **GAP-CHAT-006** | Arithmetic, date & char-count failures | `10-3+2=7` (`Test 05`); `strawberry`=`2` (`Test 14`); `June 2→10`=`3 days` (`C17-S02`) | **Model (`think=False`) + missing tools** | `jvh/tools.py` (deterministic AST math, char/word count, date diff) | `skill_chat_gap.md:3928–4009`; `eval/pipeline_results.json` (`CORE-MATH/CHAR/DATE-01` pass) | **IMPLEMENTED AND VERIFIED** *(pre-merge)* | **Preserve `jvh/tools.py`!** (Deterministic beats even 14B on char/date counts); add leap-year/full-date support | None | Unit tests + Feb 30 impossible date check | **P1** |
| **GAP-CHAT-011** | Self-verification / fake word count | 31-word reply printed `(Word count: 60)` (`M5`, confused tokens w/ words) | **Model (autoregressive)** | `jvh/validators.py:strip_fake_wordcount` | `skill_chat_gap.md:2885–2963`; `MODEL_EVALUATION_REPORT.md:364` | **PARTIALLY IMPLEMENTED** | Keep strip helper; verify 14B stops printing token counts | None | Constraint + count eval | **P1** |
| **GAP-CHAT-017** | Literal string condition trap | `'apple'` in `'I ate a banana'` → **`YES.`** (`C24-S03` 3/3) | **Model (1.7B semantic confusion)** | `jvh/tools.py:contains_exact_word` | `skill_chat_gap.md:4010–4085`; `eval/pipeline_results.json` (`CORE-COND/HELD-COND-01` pass) | **IMPLEMENTED AND VERIFIED** *(pre-merge)* | Preserve tool + test 14B natively without tool | None | Literal trap eval | **P1** |
| **GAP-CHAT-041** | Multi-attribute contradiction detection | `2022/Mech/NIT Surat` ≈ `2020/CS/IIT Delhi` (`C05-S01` 3/3) | **Model (1.7B, `think=False`)** | None | `skill_chat_gap.md:4086–4161` | **REQUIRES RETESTING ON 14B** | Retest on 14B (with `think=False` vs `think=True` A/B!) | 30 multi-attr contradiction examples if needed | 15 contradiction tuples | **P1** |
| **GAP-CHAT-042** | Cross-paraphrase inconsistency | `C12-S01` vs `P-C12-S01` flipped; `C18-S01` vs `P-C18-S01` loop | **Model (1.7B sensitivity)** | None | `skill_chat_gap.md:4162–4240` | **REQUIRES RETESTING ON 14B** | Retest paraphrase stability (3 variants per prompt) on 14B | None | Repeat-3 + paraphrase flip rate | **P2** |
| **GAP-RAG-005 / 019** | Date/age math & chronology reversal | `Aug 1998→Feb 2024`=`26` (vs `25`); `1813` before `1812` | **Model + unsorted chunks** | `book_intelligence.py:sort_hits_chronologically` (orphaned!), `jvh/tools.py` | `JVH_COMPLETE_RAG_AUDIT.md:57,121`; `PHASE_09:44` (`BI-02` pass) | **PARTIALLY IMPLEMENTED** | Wire `sort_hits_chronologically()` into `jvh/pipeline.py` + add `date` diff tool for book ages | None | `T12-2/3`, `BI-02` | **P1** |

### E. Multilingual, Hindi, Hinglish & Spelling Tolerance

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **GAP-CHAT-009 / 015** | Unnatural Hinglish & repetition loops | `C18-S01` gibberish; `HT-02` verbatim echo; **`CORE-HINGLISH-02` FAIL** (`repetition_loop`, 38.8 s); `HT-14` forged `[Page 1]` | **Data/Model (1.7B Hinglish sparsity) + retry echo** | `jvh/language.py`, `jvh/validators.py:detect_repetition_loop, detect_user_echo` | `skill_chat_gap.md:3048–3220`; `eval/pipeline_results.json`; `HUMAN_CONVERSATION_REVIEW.md:17,29` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Retest Hinglish natively on 14B first (major expected gain); keep echo & loop guards | **160+ human-reviewed Hinglish pairs** (if 14B weak) | Native Hinglish review + loop rate + `HT-02/14` | **P1** |
| **GAP-CHAT-036** | Informal English/Hinglish typo handling | `"Hw are yu"`, `"Mhuje ye smjh nhi aaya"` | **Model (1.7B) + brittle keyword routing** | `jvh/language.py:TYPO_MAP`, `conversation_style.py` (duplicate) | `skill_chat_gap.md:3221–3330`; `eval/pipeline_results.json` (`CORE/HELD-TYPO` pass) | **PARTIALLY IMPLEMENTED** | Keep `TYPO_MAP` for routing only (never mutate user text or URLs/code); retest 14B understanding | None | Typo & slang test suite | **P1** |
| **GAP-CHAT-045 / GAP-RAG-018** | English bias on Hindi/Hinglish grounded queries | `T09-1..5`: 5/5 Hindi Hit@1, **0/5 Hindi replies**; `hi_en` **53.3%** fact accuracy; `CORE-HINDI-01` broken Hindi prose (`48.2 s`) | **Model (1.7B) + English wrapper recency bias** | `jvh/language.py:build_language_directive` | `PHASE_07:23–28`; `JVH_COMPLETE_RAG_AUDIT.md:55`; `eval/pipeline_results.json` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Retest `phase07_multilingual_60` on 14B (big expected win); keep recency hint | 80 Hindi/Hinglish grounded QA pairs if needed | Script match + fact accuracy + native review | **P1** |
| **GAP-RAG-031** | Language switch on `"continue"` | Hinglish incomplete answer continued in English (`CONT-Hinglish` FAIL) | **Architecture (stateless continuation)** | `continuation.py:resolve_language` (**orphaned!**) | `skill_rag_gpa.md:2534–2608`; `RAG_VERIFICATION_REPORT.md:29` | **BROKEN / ORPHANED** | Wire `ContinuationState.requested_language` into `jvh/pipeline.py` | None | `CONT-Hinglish` stress test | **P1** |
| **GAP-RAG-003 / 041** | Multilingual embedding & transliteration asymmetry | `T10-4` missed `updates_aetherleaf_2026.pdf`; MiniLM `max_seq_length=128` forces tiny chunks | **RAG embedder (`MiniLM-L12-v2`)** | `rag.py:63` (`paraphrase-multilingual-MiniLM-L12-v2`) + `multilingual.py:normalize_query_for_retrieval` (**orphaned!**) | `skill_rag_gpa.md:412–492, 3141–3170`; `PHASE_07:35–40` | **PARTIALLY IMPLEMENTED** | Wire `normalize_query_for_retrieval()` into `jvh/pipeline.py`; consider better multilingual embedder later (respecting 16 GB RAM!) | Contrastive hard negatives if FT later | `T10-4` + `hi_en`/`hng_en` Hit@1/Hit@5 | **P1** |

### F. Retrieval, PDF Ingestion, Chunking & Ranking

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **GAP-RAG-001** | Cross-entity retrieval & generation leak | *AetherLight* vs *AetherLeaf* (`T04-4`, `R-DEV-03`); *Rohan Mehta* vs *Rohan Verma* | **RAG (dense-only) + Model (1.7B leak)** | `rag.py:retrieve_top_k` (BM25+RRF+entity boost, broken by `AUDIT-NEW-03`) | `PHASE_08:48–55, 93`; `JVH_COMPLETE_RAG_AUDIT.md:53` | **PARTIALLY IMPLEMENTED** *(blocked by `AUDIT-NEW-03`)* | Fix `AUDIT-NEW-03`; keep conservative `bm25_weight=0.7`; retest `R-DEV-03` generation leak on 14B | Hard-negative entity pairs if FT later | `rag_dev` entity slice + `R-DEV-03` | **P0** |
| **GAP-RAG-002** | Coreference / pronoun retrieval failure | `"What is his profession?"` retrieved wrong person (`T08-1`) | **RAG query rewrite** | `retrieval.py:rewrite_query_from_history` (**orphaned**); simpler rewrite in `jvh/pipeline.py:56` | `PHASE_08:54` (100% Rank-1); `jvh/pipeline.py:56–70` | **PARTIALLY IMPLEMENTED** | Replace naive `jvh/pipeline.py:56` (prepends full user msg) with entity-focused `retrieval.py:rewrite_query_from_history` | None | Multi-turn coref slice (`T08-*`) | **P0** |
| **GAP-RAG-004 / 014 / 033 / 042** | Partial-chunk, multi-fact & multi-hop failures | Missed 10 sick leave days (`T06-3`); `two rusted keys` (`T06-5`); chunk boundary (`T16-3`) | **RAG chunking (`100` tok) + Model (Oracle C 0/4!)** | `retrieval.py:expand_with_neighbors` (active inside `rag.retrieve_top_k`) | `JVH_COMPLETE_RAG_AUDIT.md:56`; `PHASE_08:54` | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Keep neighbor expansion; fix `AUDIT-NEW-03`; test MMR/dedup & retest 14B synthesis | None | Multi-fact & cross-page recall tests | **P1** |
| **GAP-RAG-009 / 010 / 011** | PDF pollution, tiny fragments & `cand_k=15` opening-scene miss | Cached *W&P* has `6,783` soft hyphens & `1,150` watermarks; **`Q01`/`BI-01` missed p.4** (`739` chars vs `~3,000`) | **RAG ingestion + `cand_k=15` bug** | `retrieval.py:clean_pdf_text, merge_tiny_chunks, entity_boost_scores`; old cached PDF NOT re-indexed! | `PHASE_08:24–41, 106`; `JVH_RAG_SOURCE_TRACE_REPORT.md:41–42, 96–100` | **PARTIALLY IMPLEMENTED** | Move `page <= 15` pre-fetch *before* top-15 cutoff; re-index `war-and-peace_book.pdf` w/ Phase 08 cleaner | None | Verify `Q01` returns p.4 & prompt chars `>2500` | **P1** |
| **GAP-RAG-017** | Insufficient global coverage on long books | `TOP_K=5 × 100 tok` ≈ 500 tokens out of 2,299-page *W&P* | **Architecture (flat top-K only)** | None | `skill_rag_gpa.md:1500–1575` | **NOT IMPLEMENTED** | Add optional hierarchical chapter-summary index (precomputed lazily) | None | Global-theme & whole-book summary eval | **P2** |
| **GAP-RAG-035** | Scanned PDFs / tables / footnotes / multi-column | `rag.py:274` raises `ValueError` on scanned image PDF | **RAG ingestion** | None | `skill_rag_gpa.md:2933–2966` | **NOT IMPLEMENTED** | Add layout-aware extraction / OCR fallback as later roadmap item | None | Scanned & table PDF fixtures | **P2** |

### G. Deep Literary, Narrative, Creative Writing & Author Voice

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **GAP-RAG-026** | Actor-Action-Recipient (SVO) swap | **`Q09` Oracle Gold:** swapped *guardian angel* with *other sinners* (`RB-BK-04`) | **Model (1.7B ceiling even on gold chunks!)** | `book_intelligence.py` (**orphaned**) | `JVH_RAG_SOURCE_TRACE_REPORT.md:21,59,87–88` | **REQUIRES RETESTING ON 14B** | Retest `Q09`/SVO swap on 14B with gold chunks first! | 40 narrative SVO/nested-dialogue pairs if needed | Oracle-gold SVO accuracy | **P1** |
| **GAP-RAG-012 / 024 / 025 / 027 / 028 / 029** | Chronology, speaker, nested story, nuance, philosophy & character depth | Reversed oak-tree scenes; blamed `Matryona` as storyteller (`BI-05`, `RB-BK-04`); shallow Dmitri | **Orphaned `book_intelligence.py` + Model (1.7B)** | `book_intelligence.py` (303 lines, **orphaned!**) | `PHASE_09:43–50`; `GAP_VERIFICATION_MATRIX.md:50` | **PARTIALLY IMPLEMENTED / ORPHANED** | Reconnect `book_intelligence.py` (chronological sort + evidence tiers) + retest nested stories on 14B | 80 literary-analysis pairs | `BI-01..06`, `RB-WP-*`, `RB-BK-*` | **P2** |
| **GAP-RAG-038 / 039** | Author style/voice analysis & character alias mapping | Missing `Dmitri=Mitya=Mitka`, `Alexei=Alyosha`; no stylometry | **Orphaned `book_intelligence.py:build_book_profile()`** | `book_intelligence.py:163–296` (**orphaned**, deterministic `~0.5 s`!) | `PHASE_09:25–35`; `skill_rag_gpa.md:3043–3105` | **PARTIALLY IMPLEMENTED / ORPHANED** | Wire `build_book_profile()` dynamically; generalize alias extraction beyond hardcoded classic-novel list | Author-voice SFT pairs (future) | Stylometry + alias recall test | **P2** |
| **GAP-CHAT-008** | Creative writing clichés & flat prose | `"lonely road"`, `"shadows like ghosts"` (`Test 04/20`) | **Model (1.7B low lexical diversity)** | `jvh/prompts.py:creative_writing` | `skill_chat_gap.md:1365–1449`; `MODEL_EVALUATION_REPORT.md:82,333` | **REQUIRES RETESTING ON 14B** | Retest creative writing on 14B with lower cliché bias; gather human ratings | 60+ high-craft prose/author-voice examples | Blind human creative quality review | **P2** |
| **GAP-CHAT-022 / 037 / 038** | Timeline/object continuity, POV/voice accuracy, personal book workspace | Thermos continuity error (`C17-S01.T1`); mislabeled 1st-person as 3rd (`C14-S02`); `WC-03` Hinglish Writing Coach replied in EN w/ 2 Qs | **Model (1.7B) + missing Story Bible / orphaned Writing Coach** | `book_intelligence.py:build_writing_coach_instruction` (**orphaned!**) | `skill_chat_gap.md:3418–3657`; `PHASE_09:58–62` | **PARTIALLY IMPLEMENTED / ORPHANED** | Reconnect Writing Coach mode into `jvh/`; retest POV/continuity on 14B; add Story Bible JSON later | 50 writing-coach multi-turn examples | `WC-01..03`, `C14-S02`, `C17-S01` | **P1/P2** |

### H. Memory, Continuation, Performance & Plumbing

| Gap ID | Technical Name | Real-World Example | Root Cause / Hypothesis | Existing Implementation | Evidence | Current Status | Recommended Solution | Required Training Data | Evaluation Method | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| **GAP-CHAT-034** | Memory governance & cross-session fabrication | Fabricated `"The Godfather"` (`C22-S01`); cross-user probe | **Architecture** | `jvh/memory.py` (SQLite `user_id/profile_id` isolation, 0 rows) + `memory.py` (orphaned JSON) | `skill_chat_gap.md:1194–1298`; `eval/pipeline_results.json` (`CORE-MEM-01` pass) | **PARTIALLY IMPLEMENTED** | **Unify** `jvh/memory.py` (SQLite) + `memory.py`'s automatic extraction, provenance, clause guards, negation & forget-history filter! | None | Merge `test_profile_memory.py` (13) + `TestMemoryAndIsolation` | **P0** |
| **GAP-CHAT-018** | Post-correction reversion | Accepted `KaviAI→KavyaAI`, reverted/omitted (`C06-S01`, **`CORE-CORR-01` FAIL**) | **Model + `CORE-CORR-01` routed as `casual` with no retry on `check_reversion()`** | `jvh/memory.py:extract_correction_overrides`, `jvh/validators.py:check_reversion` (warn only!) | `skill_chat_gap.md:2640–2725`; `eval/pipeline_results.json` (`CORE-CORR-01` fail) | **PARTIALLY IMPLEMENTED** *(RETEST ON 14B)* | Wire `ACTIVE CORRECTIONS` retry + retest on 14B; expand extractor beyond `it's X, not Y` | None | `CORE-CORR-01`, `C06-S01`, `HT-08` | **P1** |
| **GAP-CHAT-012 / 031 / 032 / 033 / GAP-RAG-040** | Long-session recall, coreference, multi-profile & project memory | Ambiguous `he` w/ `Rohan`+`Kabir` (`T10`); `HT-07` speaker swap | **Architecture (orphaned `memory.py`)** | `memory.py:resolve_reference` (orphaned), `jvh/memory.py:trim_history_to_budget` | `PHASE_06:26–45`; `jvh/memory.py:153` | **PARTIALLY IMPLEMENTED** | Port `resolve_reference()` + token-budget trim; keep `user_id`/`profile_id` isolation | None | 30-turn recall + ambiguity tests | **P1** |
| **GAP-RAG-021 / 022 / 023 / 030** | Broken continuation, source drift & inline repeats | 14 continuations, repeated `1..3`, missed `#7`; **live `CONT-EN` stopped `4/10` + repeated `1. Use clear language` (`195.8 s`)** | **Architecture (`ContinuationState` orphaned + inline regex miss)** | `continuation.py` (**orphaned!**) | `RAG_VERIFICATION_REPORT.md:28`; `PHASE_03:24–32` | **BROKEN / ORPHANED** | Reconnect `ContinuationState` to `jvh/pipeline.py` + fix inline numbered-item parser (`1. **...**`) | None | `CONT-EN` (10 items), `CONT-Hinglish`, `S1–S6` | **P0** |
| **GAP-CHAT-043 / 044 / GAP-RAG-044** | App plumbing, truncation, CPU/RAM scalability, doc CRUD | Missing `requirements.txt` deps; `stream=False` hides TTFT; no PDF delete/CRUD; `1.9/2.0 GiB` swap | **Architecture** | `requirements.txt`, `jvh/config.py`, `rag.py` | `requirements.txt:1–12`; `rag.py:251–368`; `free -h` | **NOT IMPLEMENTED / PARTIAL** | Fix `requirements.txt`, add streaming/TTFT logging, LRU unload embedder when idle, add PDF delete/re-index CLI | None | RAM RSS monitor + cold/warm latency | **P1** |

---

## 5. Model Migration Analysis (`qwen3:1.7b` → `qwen3:14b`)

### Likely Root-Cause Attribution (Do NOT assume 14B auto-fixes anything — verify!)

| Root-Cause Layer | Gaps Primarily Caused Here | Expected Impact of `qwen3:14b` (Hypothesis to Test) |
|---|---|---|
| **Small model capability (`qwen3:1.7b`)** | `001` (fluency halluc.), `002` (`I→I`), `003` (sycophancy), `004` (platitudes), `005/011` (constraints), `008` (clichés), `010/013` (slot-fill), `014` (grief tone), `018` (`KavyaAI` recall), `021` (double negation), `025/026/027/035` (subtext/mind-reading/anachronism), `037` (POV), `039` (editing), `041/042` (contradictions/paraphrases), `GAP-RAG-007` (false premise), `GAP-RAG-026` (SVO swap), `R-DEV-03` (entity leak) | **High potential gain**, *must* be retested identically on 14B (`think=False` first, selective `think=True` A/B on `021`/`041`). |
| **Pretraining / SFT data scarcity (Hinglish/Hindi)** | `009`, `015` (Hinglish loops), `045`, `GAP-RAG-018` (`hi_en` `53.3%`), `GAP-CHAT-014` (`E-17` Hinglish grief) | **Moderate-to-high gain likely** (Qwen3-14B is much stronger multilingually), **still requires native human review**. |
| **Application architecture & merge defects** | **`AUDIT-NEW-01..05`**, `020` (capabilities), `043/044`, `046/047/024` (routing), `GAP-RAG-021/022/023/030/031` (continuation), `GAP-RAG-008` (citation validator), `GAP-RAG-044` (RAM/CRUD) | **0% fixed by 14B.** Must be fixed in Python code. |
| **RAG ingestion & retrieval** | `GAP-RAG-001` (BM25+RRF), `002` (rewrite), `003/041` (embedder/translit), `004/009/010/011` (`cand_k=15` + uncleaned cache), `017` (global summaries), `020/034` (thresholds), `035` (OCR) | **0% fixed by 14B.** (`14B` handles noisy context better, *cannot* answer from missing pages!) |
| **Memory & state** | `GAP-CHAT-012/018/031/032/033/034`, `GAP-RAG-040` | **0% fixed by 14B** beyond longer in-window recall. Needs unified SQLite + provenance + forget filtering. |
| **Prompt & post-processing design** | `GAP-RAG-006` (XML delimiters + citation strip), `007` (false-premise rule), `043` (conflict rule), `045` (recency lang hint), `jvh/prompts.py` brevity constraints | **Partially helped**, prompts should be **simplified** after 14B baseline rather than stacked with 1.7B crutches. |
| **Exact deterministic computation** | `GAP-CHAT-006` (arithmetic/dates), `GAP-CHAT-017` (literal string), `GAP-CHAT-011` (word count), `answer_book_metadata` (page/chunk/chapter count) | **Keep Python tools permanently.** Exact tools beat even 14B and cost `0.1 ms`. |

### Component Disposition Plan (`PRESERVE` / `RETEST` / `SIMPLIFY` / `REDESIGN` / `REMOVE`)

| Component | Disposition | Reason |
|---|---|---|
| `jvh/tools.py` | **PRESERVE** | Safe AST math, date diff, char/word count, literal check — `0.0–0.3 ms`, 100% deterministic. |
| `jvh/capabilities.py` | **PRESERVE** | Ground-truth runtime capability registry prevents false internet/file/email claims. |
| `retrieval.py` (BM25, RRF, cleaner, chunker, neighbor expand) | **PRESERVE & FIX** | Proven Hit@1 `91.67% → 97.92%` (`MRR 0.9896`); fix `cand_k=15` opening-scene boost & upgrade lexical claim validator. |
| `jvh/validators.py` (`normalize_prose_whitespace`, `strip_upbeat_emojis`, `clean_contradictory_abstention`) | **PRESERVE & MERGE** | Lightweight, zero-LLM safety net; merge in `policy.py` citation stripping, institution adoption, speaker-correction guard, and retry wiring for `check_meaning_diff` / `check_reversion`. |
| `jvh/router.py` | **PRESERVE & EXTEND** | Saved 78.6% unnecessary RAG calls; add grief-in-history check, PDF metadata route, Writing Coach route, continuation route, remove duplicate `conversation_style.py:route_message`. |
| `jvh/memory.py` + `memory.py` | **REDESIGN (UNIFY)** | Keep `jvh/memory.py` SQLite (`user_id`/`profile_id` isolation + token budget) and port `memory.py`'s automatic extraction, provenance, clause/third-party/negation guards, `forget()` history filter, and `resolve_reference()`. |
| `continuation.py` | **PRESERVE & WIRE** | Reconnect `ContinuationState` to `jvh/pipeline.py` and fix inline numbered-list regex (`1. **...**`). |
| `book_intelligence.py` | **PRESERVE & WIRE** | Connect `sort_hits_chronologically()`, literary grounding, `build_book_profile()`, and Writing Coach mode (fix Hinglish reply rule for `WC-03`). |
| `jvh/prompts.py` & `jvh/config.py` | **RETEST & SIMPLIFY** | Remove 1.7B-specific hand-holding after 14B baseline; restore false-premise & conflict rules in strict RAG; set `MODEL_NAME="qwen3:14b"`, tune `MODE_BUDGETS`, `NUM_CTX`, `REPEAT_PENALTY`, explicit `think=False` default. |
| `app.py`, `main.py`, `rag.py` | **REDESIGN (FIX BROKEN MERGE)** | Fix `SyntaxError` in `app.py`, deduplicate `main.py`, remove 299+ lines of dead code in `rag.py`, fix RRF vs `dense_score` threshold bug. |
| Duplicate root modules (`conversation_style.py`, `multilingual.py`, `policy.py`) | **SIMPLIFY / REMOVE AFTER MIGRATION** | Archive/consolidate into `jvh/` once parity tests pass so there is strictly **one** source of truth. |
| `eval/eval_suite.py` | **PRESERVE & EXPAND** | Record `model` name, `think` mode, RAM/RSS, TTFT/tok-s; add `dense_score` RRF integration test so regressions cannot hide. |

---

## 6. Dataset Audit (Direct Read-Only Inspection)

Direct Python inspection of `/home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/datasets/` (`472 KB` total):

| File | Records | Exact Row Dups | `user_input` Dups | Empty `preferred` | Empty `rejected` | `reviewer_status` | `is_synthetic_correction` | Splits | Languages | License |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| `datasets/raw/extracted_eval_failures.jsonl` | **82** | 0 | 0 | 59 | 0 | `pending_human_review` (82) | False: 59, True: 23 | `train_candidate`: 58, `validation`: 24 | en: 67, hinglish: 11, hi: 4 | `internal_eval_only_non_commercial_pending_review` |
| `datasets/anonymized/all_anonymized.jsonl` | **82** | 0 | 0 | 59 | 0 | `pending_human_review` (82) | False: 59, True: 23 | `train_candidate`: 58, `validation`: 24 | en: 67, hinglish: 11, hi: 4 | `internal_eval_only_non_commercial_pending_review` |
| `datasets/sft/sft_candidates_unreviewed.jsonl` | **20** | 0 | 0 | 0 | 0 | `pending_human_review` (20) | True: 20 | `train_candidate`: 20 | en: 15, hinglish: 4, hi: 1 | `internal_eval_only_non_commercial_pending_review` |
| `datasets/preference/preference_candidates_unreviewed.jsonl` | **20** | 0 | 0 | 0 | 0 | `pending_human_review` (20) | True: 20 | `train_candidate`: 20 | en: 15, hinglish: 4, hi: 1 | `internal_eval_only_non_commercial_pending_review` |
| `datasets/validation/val_candidates.jsonl` | **24** | 0 | 0 | 21 | 0 | `pending_human_review` (24) | False: 21, True: 3 | `validation`: 24 | en: 22, hinglish: 2 | `internal_eval_only_non_commercial_pending_review` |
| `datasets/reviewed/approved_empty.jsonl` | **0** | — | — | — | — | — | — | — | — | — |
| `datasets/rejected/rejected_empty.jsonl` | **0** | — | — | — | — | — | — | — | — | — |

### Key Dataset Findings
1. **Byte-Identity Duplication Across Files (not extra unique data):**
   - `all_anonymized.jsonl` **==** `extracted_eval_failures.jsonl` (100% byte-identical, 82 records).
   - `sft_candidates_unreviewed.jsonl` **==** `preference_candidates_unreviewed.jsonl` (100% byte-identical, 20 records — all subset of the 82!).
   - `val_candidates.jsonl` (24 records) is also a subset of the 82.
   - **Total unique records across entire `datasets/` directory = `82`** (NOT 228).
2. **Source & Format:** Extracted from historical `evaluations/results/` (which is **missing** from disk). JSONL with 20 keys (18 required + `paraphrase_group`, `is_synthetic_correction`). **Not** yet formatted into standard `messages` (SFT) or `chosen`/`rejected` (DPO) trainer schemas.
3. **Human Preference / Review Status:** **`0` human-reviewed / approved records.** All 20 `preferred_response` pairs are `is_synthetic_correction: True` and `reviewer_status: pending_human_review`. Quality scores are `None`.
4. **Category Breakdown (82 unique):** `emotional_intelligence`: 22, `hallucination_prevention`: 14, `rag_grounding`: 12, `natural_hinglish`: 7, `human_conversation`: 6, `creative_writing`: 6, `memory_corrections`: 5, `active_listening`: 4, `human_preference`: 3, `book_discussions`: 3. **Missing/underrepresented for 14B English + Writing goal:** creative storytelling, author-voice preservation, multi-turn natural casual English, double-negation/minimal editing, anti-sycophancy engineering pushback, literary SVO/nested-story examples, and human preference ratings.
5. **Licensing & Commercial Use:** All 82 records carry `license: internal_eval_only_non_commercial_pending_review` and `consent_status: internal_synthetic_eval_no_private_user_data`. **NOT cleared for commercial distribution.** *(Note from `skill_chat_gap.md:4500–4517`: external candidates `OpenAssistant/oasst1`, `go_emotions`, `Hinglish-TOP` are Apache 2.0, `AI4Bharat` repos MIT; **`facebook/empathetic_dialogues` is CC BY-NC 4.0 and `daily_dialog` is CC BY-NC-SA 4.0 — non-commercial!**)*
6. **External Training Data Path:** `training/prepare_dataset.py:25` references `/home/vijay/JVH_AI/datasets` (outside this workspace; not inspected).
7. **SFT Readiness:** **NO-GO (`0` approved records; target ≥500–1,000)**.
8. **DPO Readiness:** **NO-GO (`0` human-reviewed preference pairs; 20 synthetic candidates unreviewed)**.
9. **Evaluation Contamination Risk:**
   - `validation_summary.json` reports `0` train/val leakage and `0` heldout leakage against the locked manifest (`datasets/test/locked_heldout_manifest.json`: `chat_heldout_test.jsonl` 50 rows `sha256_16: 203e622528862647`, `rag_heldout_test.jsonl` 50 rows `sha256_16: 30b297b9b971bc1d`).
   - **Risk:** Because `evaluations/datasets/` is missing from this workspace, heldout-leakage **cannot be independently re-verified right now**. Furthermore, all 82 records came from historical *evaluation* runs (`chat_dev_results.jsonl`, `phase05_ab_results.jsonl`), so training on them risks overfitting to dev eval prompts unless heldout remains strictly locked and new independent prompts are collected!

---

## 7. Prior Historical Results & Discrepancies Log (Preserved Research)

*(All historical runs used `qwen3:1.7b` unless noted; `eval/*.json` omit explicit `model` field.)*

| Report / Run | Scope | Key Verified Metrics |
|---|---|---|
| `MODEL_EVALUATION_REPORT.md` | 25 raw (`no sys prompt`) | `7` PASS, `7` PARTIAL, `10` FAIL, `1` review; `0.97 s` avg, `36.91 tok/s` |
| `ADVANCED_MODEL_EVALUATION_REPORT.md` | 100 scenarios (204 calls) | `37` PASS, `17` PARTIAL, `36` FAIL, `7` TRUNC, `3` review; `11` halluc.; `12/12` 3/3 repro; `1.75 s`, `30.48 tok/s` |
| `PHASE_01_BASELINE_REPORT.md` | `chat_dev` 50 / `rag_dev` 50 | Chat `30%` PASS; RAG `74%` PASS, Hit@1 `91.67%`, Hit@5 `100%` |
| `PHASE_02_TRUST_REPORT.md` | 36 trust cases | `19/36 (52.8%) → 28/36 (77.8%)`; trunc `22.2% → 5.6%` |
| `PHASE_03_CONTINUATION_REPORT.md` | S1–S6 scripted | S1 dups `30 → 0`, drift `3/3 → 0/3`, `26.05 s → 4.19 s` *(live `CONT-EN` later hit `4/10` + inline repeat, `195.8 s`)* |
| `PHASE_04_HUMAN_CONVERSATION_REPORT.md` | 50 conv. cases | Words `50.4 → 38.9`; intent rule acc `64%` (`88%` after Phase 05); human review pending |
| `PHASE_05_EMOTIONAL_INTELLIGENCE_REPORT.md` | 20 emotional cases | Unsolicited lists `14/20 → 0/20`; words `118.1 → 42.2`; `E-17` Hinglish grief FAILED |
| `PHASE_06_MEMORY_REPORT.md` | 10 memory tests | `10/10 PASS` (JSON `memory.py`) |
| `PHASE_07_MULTILINGUAL_REPORT.md` | 60 cases (4×15) | Hit@5 `100%` all 4 dirs; `hi_en` fact acc **`53.3%`**; `hng_en` `93.3%` *(live `HT-02/14` failed)* |
| `PHASE_08_RAG_REPORT.md` | `rag_dev` 48 + 20-case E | Hit@1 `91.67% → 97.92%`, MRR `0.9583 → 0.9896`; Claim support `38.5% → 68.4%`; Oracle `80.0%` |
| `PHASE_09_BOOK_INTELLIGENCE_REPORT.md` | 6 real-book + 3 WC | Profiles `0.46–0.52 s`; `BI-01` FAIL, `BI-05` PARTIAL, `WC-03` Hinglish/EN bug |
| `JVH_COMPLETE_RAG_AUDIT.md` | 100 synth PDF | No-RAG `17%` → RAG `83%`; Oracle C `2/15 (13.3%)` |
| `JVH_RAG_SOURCE_TRACE_REPORT.md` | 14 real-book trace | Normal RAG `12/14 (85.7%)`, Oracle `13/14 (92.9%)`, No-RAG `2/14 (14.3%)` |
| `trust_identity/20261229_012804` | 60 dev + 20 ind + 18 rep3 | Verified JSONL: Baseline `53/60 (88.3%)` (`2.31 s`), After `53/60 (88.3%)` (`2.54 s`), Ind `17/20 (85.0%)` (`2.32 s`), Rep3 `12/18 (66.7%)` (`2.52 s`) |
| `eval/baseline_results.json` vs `pipeline_results.json` | 38 core+heldout + 6 trans | `22/38 (57.9%) → 35/38 (92.1%)`; trans `2/6 → 6/6`; retrievals `14 → 3` (**pre-RRF-merge snapshot**) |

### Discrepancies Caught Between Existing Reports
1. `GAP_VERIFICATION_MATRIX.md` labels `GAP-CHAT-016` SOLVED and `002`/`020` SOLVED; later `TRUST_IDENTITY_IMPLEMENTATION_REPORT.md` proves `016` STILL FAILING (`ID-02` `0/3`, `ID-10`, `IND-19`) and `002`/`020` PARTIAL.
2. `PHASE_03` claimed `10/10` continuation with `0` repeats; live `CONT-EN` stopped at `4/10` with inline repeat `1. Use clear language`.
3. `PHASE_07` claimed `0%` loops / `93.3%` `hng_en`; live `HT-02`, `HT-14`, `CONT-Hinglish`, and `CORE-HINGLISH-02` all failed.
4. `REPEAT3_CONSISTENCY.jsonl` auto-graded `ES-02` repeat 3 as `passed_auto: true` despite outputting nonsensical Hinglish grief echo + 🌹.
5. `TRUST_IDENTITY_IMPLEMENTATION_REPORT.md` reported slightly lower latencies (`2.26/2.46/2.21/2.48 s`) than actual JSONL means (`2.31/2.54/2.32/2.52 s`).
6. `PERFORMANCE_REPORT.md:7` wrote `24+22+7=53` API calls; actual `raw_results.jsonl` has `22+22+7=51` (matching `metrics_summary.json`).
7. `BEFORE_AFTER_COMPARISON.md` presents Phase 08 PDF cleaning (`0/0/0`, `1/0/0`) as active, though `PHASE_08_RAG_REPORT.md:106` explicitly states cached FAISS PDFs were **never re-embedded**.
8. `eval/*.json` uses `GAP-CHAT-046..047`, outside the `001..045` inventory in `GAP_VERIFICATION_MATRIX.md` (they exist in the updated 48-gap `skill_chat_gap.md`).
9. `memory.py` passes `13/13` unit tests in `test_profile_memory.py` — **all testing orphaned code** not executed by `jvh/pipeline.py`.

---

## 8. Prioritized Qwen3 14B Migration Roadmap

### Phase 02 — Repair Broken Runtime & Unify Architecture *(No model tuning yet)*
1. **Fix `AUDIT-NEW-01..04`:**
   - Repair `app.py` (remove `SyntaxError` + duplicate `st.chat_input`), deduplicate `main.py`, eliminate 299+ lines of dead code in `rag.py`.
   - Fix `jvh/pipeline.py:173–181` to filter on `dense_score` (not RRF `score`) and add an integration test using the real `rag.retrieve_top_k()` return schema.
2. **Unify Modules Into `jvh/`:**
   - Merge `memory.py` (auto-extraction, provenance, clause/third-party/negation guards, `forget()` history filter, `resolve_reference()`) into `jvh/memory.py` (SQLite).
   - Wire `ContinuationState` (with fixed inline numbered-list regex), `book_intelligence.py` (`sort_hits_chronologically`, literary grounding, Writing Coach, `build_book_profile`), and `policy.py` (grief-in-history check, institution adoption, speaker correction, `strip_invalid_page_citations`) into `jvh/pipeline.py`.
   - Port `retrieval.py:rewrite_query_from_history` & `multilingual.py:normalize_query_for_retrieval`.
3. **Fix `requirements.txt` & Re-verify Environment:** Document/install missing deps in a dedicated venv; ensure `tests/test_jvh_pipeline.py` + `test_profile_memory.py` both pass on active runtime.

### Phase 03 — Safe `qwen3:14b` Integration & Baseline Benchmark (16 GB RAM Safe)
1. **Centralize Model Config (`AUDIT-NEW-05`):** Set `MODEL_NAME = "qwen3:14b"` solely in `jvh/config.py`; reference it from `rag.py` and `main.py`.
2. **Enforce `think=False` Default & RAM Discipline:** Keep `think=False` for standard modes; test `num_ctx=2048` vs `3072` vs `4096` with `free -h` & swap monitoring; ensure **only one** LLM loaded; optionally unload SentenceTransformer after retrieval if RAM hits >85%.
3. **Add Evaluation Provenance:** Record `model`, `think`, `num_ctx`, `repeat_penalty`, peak RSS, `MemAvailable`, TTFT, and `tok/s` in `eval/*.json`.
4. **Run Controlled `qwen3:14b` Baseline** (same prompts, zero fine-tuning) covering:
   - The 38-case `eval/eval_suite.py` + `book_transition` T1–T6
   - Former 1.7B-ceiling failures: `CORE-HINGLISH-02`, `CORE-MEAN-01`, `CORE-CORR-01`, `P2-15/16`, `E-17`/`IND-14`, `ID-02`/`MT-04`, `C05-S01`, `Q09` (SVO swap), `T05-*` (false premise), `WC-03`, and creative writing / author-voice prompts
   - Selective A/B: `think=False` vs `think=True` *only* on `CORE-MEAN-01` and `C05-S01` (measure latency vs accuracy!).

### Phase 04 — RAG Data & Ranking Fixes
1. Move `page <= 15` opening-scene boost *before* `cand_k=15` truncation (`retrieval.py`/`rag.py`).
2. Re-index `war-and-peace_book.pdf` (and re-upload any other target books) using Phase 08 `clean_pdf_text()` + `merge_tiny_chunks()`.
3. Upgrade `validate_citations_and_claims()` to paragraph/answer-level claim support and separate `cited_pages` vs `retrieved_pages` in UI.
4. Restore false-premise & conflict-reporting rules in `jvh/prompts.py` strict mode.

### Phase 05 — Prompt Simplification & Human-Approved Data Collection
1. Simplify 1.7B-era crutch rules in `jvh/prompts.py` where `qwen3:14b` already succeeds naturally (keep `jvh/tools.py`, `jvh/capabilities.py`, `<reference_excerpts>`, and grief/citation safety guards!).
2. Start blind **real human** review on the 82 existing unreviewed records + newly logged `qwen3:14b` failures (prioritizing English natural conversation, creative writing, author voice, sycophancy, emotional nuance, Hinglish).
3. Restore/recreate missing held-out test sets cleanly with SHA-256 locks and zero train/eval contamination.
4. **Do NOT fine-tune `qwen3:14b` until** Phase 03/04 ceiling is measured *and* ≥500–1,000 human-reviewed, license-clean examples exist (off-laptop GPU required for 14B QLoRA).

---

## Concise Audit Summary

1. **Total gaps discovered:** **92 documented gap IDs** (`48` `GAP-CHAT` + `44` `GAP-RAG`, collapsing to ~72 distinct problems via overlaps) **plus 5 new critical audit/migration gaps (`AUDIT-NEW-01..05`)** found directly in current source code and hardware checks.
2. **Verified improvements (pre-merge / unit-tested):**
   - `jvh/router.py` intent routing & social bypass (`14 → 3` retrievals, `book_transition` `2/6 → 6/6` in pre-merge `pipeline_results.json`)
   - `jvh/tools.py` deterministic math/date/char/literal tools (`CORE-MATH/CHAR/DATE/COND` pass, `0.0–0.3 ms`)
   - `jvh/validators.py` format-preserving whitespace normalization & basic validators
   - `retrieval.py` Phase 08 BM25+RRF+rewrite (`rag_dev` Hit@1 `91.67% → 97.92%`, MRR `0.9896` in Phase 08 ablation)
   - `memory.py` Phase 06 clause-guarded JSON memory (**`13/13` unit tests PASS**, currently orphaned from runtime!)
3. **Pending improvements:** Restoring `ContinuationState` + inline parser, `book_intelligence.py` (Writing Coach + literary grounding + chronological sort), automatic fact extraction/provenance/forget filtering in `jvh/memory.py`, grief-in-history + institution-adoption + speaker-correction guards, hard citation stripping, `cand_k=15` opening-scene boost, re-indexing `war-and-peace_book.pdf`, paragraph-level claim verifier, `think=False`/RAM budgeting for 14B, real human blind reviews, and missing `evaluations/` restoration.
4. **Critical architecture problems:**
   - `app.py` fails to parse (`SyntaxError` L273 + duplicate `st.chat_input`).
   - `main.py` has two `def main()` functions (L110 shadows L12 and runs un-installed `qwen3:1.7b`).
   - `jvh/pipeline.py` filters **RRF `score`** (max ~0.028) against **cosine thresholds (`0.28` / `0.42`)**, dropping 100% of book hits.
   - `rag.py` early-returns into `jvh/pipeline.py`, silently ignoring `state`, `memory`, `writing_coach`, leaving 299+ lines of dead code and splitting the repo into two disconnected stacks.
5. **Dataset readiness:** **`NO-GO`** — `82` unique records (byte-identical copies inflate raw file count to 228), **`0` human-reviewed/approved rows**, `20` unreviewed synthetic SFT/DPO candidates, `internal_eval_only_non_commercial_pending_review` license, and referenced `evaluations/` held-out files missing from disk.
6. **Qwen3 14B migration readiness:** **`CONDITIONALLY READY FOR BENCHMARKING AFTER P0 FIXES`** — `qwen3:14b` (`Q4_K_M`, 9.3 GB, `thinking` default `true`, Apache 2.0) is installed via Ollama `0.40.26`, but `15 GiB` RAM (`11 GiB` available, `1.9/2.0 GiB` swap used) makes CPU RAM budgeting tight alongside the MiniLM embedder. Fix `AUDIT-NEW-01..05` first before running any 14B evaluation.
7. **Top five problems to solve first:**
   1. Fix `AUDIT-NEW-01` & `AUDIT-NEW-02` (`app.py` `SyntaxError`/duplicate input + `main.py` duplicate `main()`).
   2. Fix `AUDIT-NEW-03` (`jvh/pipeline.py` RRF `score` vs `dense_score` threshold bug — currently breaks 100% of PDF RAG).
   3. Fix `AUDIT-NEW-04` (eliminate `rag.py` dead code & unify `ContinuationState`, `SessionMemory`, `book_intelligence.py`, and `policy.py` guards inside `jvh/`).
   4. Fix `AUDIT-NEW-05` (centralize `MODEL_NAME="qwen3:14b"`, enforce `think=False` default, monitor RAM/swap & add streaming/TTFT eval metadata).
   5. Re-index cached `war-and-peace_book.pdf` with Phase 08 cleaner + fix `cand_k=15` opening-scene boost (`GAP-RAG-009/010/011`), then run the clean `qwen3:14b` baseline before any prompt pruning or fine-tuning.
