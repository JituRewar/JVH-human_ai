# Phase 02 Independent Review — Unified Pipeline, Contracts, Dependencies & CI

**Reviewer Role:** Independent Senior AI Systems Architect & Software Reviewer  
**Date:** `2026-12-30`  
**Phase Reviewed:** `02` (claimed `IMPLEMENTED_VERIFIED` in `PHASE_02_REPORT.md` and `JVH_IMPLEMENTATION_TRACKER.md`)  
**Git HEAD:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`main`, uncommitted Phase 01+02 working-tree diff: 11 modified files, `+949 / -217` lines, plus untracked `jvh/contracts.py`, `jvh/doctor.py`, `tests/test_runtime_config.py`, `tests/test_unified_pipeline.py`, `.env.example`, `.github/workflows/ci.yml`, `implementation/`, `JVH_Phase_Wise_Implementation_Prompts.md`)  
**Constraints Respected:** Read-only review + independent tests & bounded reproductions only. Zero application source edits, zero model downloads, zero commits/pushes, Phase 03 not started.

---

## Final Decision

**`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 02's core architectural objective is **independently verified**: all active entry points (`main.py`, `app.py`, `rag.py`, and `eval/eval_suite.py`) execute a **single authoritative orchestration path** (`ConversationalPipeline.handle(ConversationRequest) -> ConversationResponse`), duplicate legacy routing in `app.py` is removed, backward compatibility is preserved, `51/51` unit tests pass with `0` warnings, `compileall` passes, and `python -m jvh.doctor` reports `OK` both offline and live against Ollama.

There are **0 P0 blockers** for proceeding to **Phase 03** (reproducible evaluation). However, independent verification reproduced **6 P1** and **7 P2** findings—including an unused `config_override` contract field, `memory_consent` echoed but not enforced on `/remember` or prompt reads (plus `app.py` UI split-brain), `eval_suite.py --mode baseline` still delegating to the unified pipeline, incomplete sidebar/`Remove PDF` state resets in `app.py`, dependency/CI drift (not locked or clean-venv verified), and `enable_selective_thinking` silently inactive when `diagnose_runtime()` hasn't been called. Two pre-existing P0 trust issues remain open by roadmap design (forged citations on empty pages -> **Phase 04**; authoritative memory consent/store -> **Phase 05/07**).

---

## 1. Independent Verification Matrix

| # | Verification Area | Verdict | Evidence |
|---|---|---|---|
| **1** | Single authoritative execution pipeline | **PASS** | `main.py:82`, `app.py:334` (via `rag.handle_request`), `rag.py:464,501`, and `eval/eval_suite.py:556` all invoke `ConversationalPipeline.handle()`. Spy test confirms `jvh.router.route_message` executes exactly once per request. PDF metadata queries now route inside `handle()` via `metadata_fn`. |
| **2** | CLI, Streamlit, RAG, and evaluation parity | **PASS** *(caveats)* | All four entry points construct `ConversationRequest` and share `RuntimeConfig`. **Caveats:** (a) `eval/eval_suite.py --mode baseline` still calls `rag.ask_book`/`rag.chat_general`, which now delegate to `ConversationalPipeline` (`P1-03`); (b) `rag._get_pipeline()` and `eval_suite.py` never call `diagnose_runtime()`, so `enable_selective_thinking` silently stays off there (`P2-06`); (c) `app.py` sidebar PDF upload & `Remove PDF` don't match chat-bar upload's `conversation_id` rotation / message clearing (`P1-04`). |
| **3** | User, conversation, and document identity propagation | **PASS** *(minor gap)* | `user_id`, `profile_id`, `conversation_id`, `book_hash`, `book_name`, and `interaction_mode` propagate from `ConversationRequest` to `ConversationResponse` and `.to_dict()`, and `/remember` + `/memories` isolate by `(user_id, profile_id)`. **Gap:** `interaction_mode="chat"` with a non-null `book_hash` still triggers retrieval (`P2-01`), and `app.py` sidebar upload / `Remove PDF` omit `conversation_id` rotation (`P1-04`). |
| **4** | Memory consent propagation | **PARTIAL (`P1-01`)** | `memory_consent` is faithfully echoed on `ConversationResponse` and `.to_dict()`, **but is not enforced**: `/remember` writes to SQLite and prompt injection reads from SQLite even when `memory_consent=False`. `app.py`'s sidebar opt-in checkbox controls legacy `memory.SessionMemory`, not `jvh.memory.MemoryStore`. `main.py` calls `save_conversation_jsonl()` unconditionally on `/exit` despite sending `memory_consent=False`. |
| **5** | Preservation of Phase 01 runtime improvements | **PASS** *(partial `P1-04`)* | `RuntimeConfig` validation now runs in `ConversationalPipeline.__init__` (`P1-03` fixed), `_parse_bool_env` raises `RuntimeConfigError` (`P2-05` fixed), `timeout`/`unavailable` have unit tests (`P2-02` fixed), `jvh/memory.py` uses `closing()` with 0 `ResourceWarning` (`P2-03` fixed), and unused `MODEL_NAME, OLLAMA_HOST` imports removed from `rag.py` (`P2-04` fixed). **Still open:** `digest` and `quantization` are absent from `ConversationResponse.metrics` and `eval_suite.py` (`P1-03`/`P2-05`). |
| **6** | Backward compatibility | **PASS** | `pipeline.respond()`, `rag.chat_general()`, and `rag.ask_book()` remain callable with original positional parameters (plus keyword-only identity/consent args). `test_profile_memory.py` passes `13/13`. |
| **7** | Dependency declarations and reproducible installation | **PARTIAL (`P1-05`)** | `requirements.txt` now covers core + UI + RAG deps, `.env.example`, `.gitignore`, `README.md`, and `jvh/doctor.py` exist. **Gaps:** loose ranges (`sentence-transformers>=3.0,<7.0`, `pymupdf>=1.24,<3.0`) with no lockfile; `.github/workflows/ci.yml` duplicates core deps inline rather than referencing a shared requirements file; clean-venv installation not yet executed/verified; host runs Python `3.14.4` while CI targets `3.11`. |
| **8** | CI and regression test correctness | **PASS** *(minor caveats)* | `.github/workflows/ci.yml` runs `compileall`, `jvh.doctor --offline`, `tests/`, and `test_profile_memory.py`. All `51/51` tests pass with `0` warnings. **Caveat:** `test_unified_pipeline.py:224-232` uses brittle string-split assertions on `app.py` and missed the sidebar/`Remove PDF` gap (`P2-07`). |
| **9** | Remaining duplicate, legacy, or disconnected execution paths | **PARTIAL** | Correctly inventoried and no longer called in `app.py`: `conversation_style.py`, `multilingual.py`, `policy.py`, `continuation.py`, `memory.py`, `book_intelligence.py`. Remaining disconnected items: `ConversationRequest.config_override` (`P1-02`), `rag.py` unused type-hint imports for ignored `state`/`memory` (`P2-02`), and `eval_suite.py --mode baseline` (`P1-03`). |
| **10** | Potential regressions introduced by architectural changes | **PASS** *(1 contract gap)* | No functional regressions found in CLI, UI, RAG, or existing tests. New contract/hygiene gaps: `config_override` declared but ignored (`P1-02`); `retrieve_fn`/`metadata_fn` exceptions propagate unhandled in `handle()` (`P2-04`). |

---

## 2. Independent Commands & Live Reproductions Executed

| Check | Result |
|---|---|
| `.venv/bin/python -m compileall -q jvh main.py app.py rag.py eval/eval_suite.py tests` | **PASS** (exit 0) |
| `.venv/bin/python -m jvh.doctor --offline` | **OK** (`Python 3.14.4`, all core/UI/RAG deps `True`) |
| `.venv/bin/python -m jvh.doctor` (live Ollama) | **OK** (`qwen3:1.7b`, `digest=8f68893c685c`, `quant=Q4_K_M`, `ctx_max=40960`, `thinking=True`) |
| `.venv/bin/python -m unittest discover -s tests -v` | **38/38 OK** (`2.247s`, **0 warnings**) |
| `.venv/bin/python -m unittest test_profile_memory.py -v` | **13/13 OK** (`0.003s`) |
| `[REPRO 1]` `ConversationRequest(config_override=RuntimeConfig(model_name="other-model:1b", num_ctx=1024))` | `requested=other-model:1b/1024`, `actual=qwen3:1.7b/4096` (**ignored**) |
| `[REPRO 2]` `/remember secret=abc123` with `memory_consent=False` | Returned `'Saved: secret = abc123'`, stored `{'secret': 'abc123'}`, echoed `consent_echo=False` |
| `[REPRO 3]` Prompt read with `memory_consent=False` | `leaked_into_system_prompt=True` (`'abc123'` injected into system prompt) |
| `[REPRO 4]` Forged `[Page 5]` citation when `retrieve_fn` returns `[]` | Returned `'According to [Page 5], this happened.'` with `warnings=[]` |
| `[REPRO 7]` `app.py` sidebar upload / `Remove PDF` checks | Sidebar upload rotates `conversation_id`: `False`; `Remove PDF` clears `messages` / rotates `conversation_id`: `False / False` |
| `[REPRO 9]` `interaction_mode="chat"` with `book_hash="doc_1"` | Triggered retrieval: `True` (`[('doc_1', 'What happens in chapter 2 of this book?', 5)]`) |
| `[REPRO 10]` `ConversationResponse.metrics` keys | `['done_reason', 'eval_tokens', 'extra_calls', 'latency_ms', 'model', 'num_ctx', 'prompt_tokens', 'retrieval_ms', 'think', 'tok_s']` (no `digest` or `quantization`) |

---

## 3. Findings Classified by Severity

### P0 — Blockers (for Phase 03)
*None.* Pre-existing P0 trust/privacy gaps (empty-page forged citations and authoritative memory consent/store) are tracked below as **P1** relative to the Phase 02 gate because they were not introduced by Phase 02 and are explicitly scheduled for **Phase 04** and **Phase 05/07**.

### P1 — Important Follow-Ups
1. **`P1-01` — `memory_consent` is echoed but not enforced across persistence paths** ([jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L424-L489), [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L157-L326), [main.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/main.py#L60-L63)):
   - Verified via `[REPRO 2]` & `[REPRO 3]`: `memory_consent=False` still permits `/remember` SQLite writes and prompt injection of previously saved facts.
   - `app.py`'s opt-in checkbox mutates legacy `SessionMemory.persistent_enabled`, which is disconnected from `jvh.memory.MemoryStore`.
   - `main.py` saves full transcripts via `save_conversation_jsonl()` on `/exit` unconditionally even though requests carry `memory_consent=False`.
   - *Target:* **Phase 05 / Phase 07** (explicitly clarify/gate `/remember` vs consent toggle and unify persistence under one store).
2. **`P1-02` — `ConversationRequest.config_override` is declared but silently ignored** ([jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py#L33), [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L386-L600)):
   - Verified via `[REPRO 1]`. Remove the unused field or implement validated per-request override handling before Phase 03 relies on it.
3. **`P1-03` — `eval/eval_suite.py --mode baseline` compares identical pipelines; `digest`/`quantization` missing from provenance** ([eval/eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/eval_suite.py#L517-L536), [eval/eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/eval_suite.py#L627-L649)):
   - `--mode baseline` calls `rag.ask_book`/`rag.chat_general`, which now delegate to `ConversationalPipeline.handle()`.
   - `ConversationResponse.metrics` and `eval_suite.py` summary/runtime provenance record `model` tag string only, omitting `digest` and `quantization` (`[REPRO 10]`).
   - *Target:* **Phase 03** (frozen baseline + digest/quantization provenance).
4. **`P1-04` — Incomplete PDF-switch / removal session isolation in `app.py`** ([app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L108-L117), [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L143-L151)):
   - Verified via `[REPRO 7]`: sidebar PDF upload clears `messages` without rotating `conversation_id`, and `Remove PDF` neither clears `messages` nor rotates `conversation_id`.
   - *Target:* **Phase 07 / Phase 19** (quick parity fix matching chat-bar upload).
5. **`P1-05` — Dependency declaration & CI drift; no clean-venv verification** ([requirements.txt](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/requirements.txt), [.github/workflows/ci.yml](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/.github/workflows/ci.yml)):
   - `requirements.txt` uses broad ranges with no lockfile, and `.github/workflows/ci.yml` duplicates the 5 core packages inline instead of installing from a shared file (`requirements-core.txt`).
   - Installation was not verified in a clean venv or on CI's Python `3.11` (host `.venv` is Python `3.14.4`).
   - *Target:* **Phase 02 follow-up / Phase 03**.
6. **`P1-06` — Pre-existing forged `[Page N]` citations pass when retrieved pages are empty** ([jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L591-L596)):
   - Verified via `[REPRO 4]`: `if pages:` skips `strip_invalid_citations()` when `hits=[]`.
   - *Target:* **Phase 04** (`IND-03` / `FEAT-115`).

### P2 — Minor Improvements & Hygiene
1. **`P2-01` — `interaction_mode="chat"` does not suppress retrieval when `book_hash` is set** ([jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L396)): Verified via `[REPRO 9]`. Only `writing_coach` is actively read from `interaction_mode`. Enforce or explicitly document contract semantics.
2. **`P2-02` — Lingering legacy imports in `rag.py`** ([rag.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/rag.py#L20-L21)): `ContinuationState` and `SessionMemory` remain imported solely for type annotations of ignored params (`_ = (state, memory)`).
3. **`P2-03` — Unguarded numeric env casts in `get_runtime_config()`** ([jvh/config.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/config.py#L141-L148)): Invalid `JVH_NUM_CTX`, `JVH_TIMEOUT_S`, etc. raise bare `ValueError` instead of `RuntimeConfigError`.
4. **`P2-04` — Uncaught `retrieve_fn` / `metadata_fn` exceptions in `handle()`** ([jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L249-L250)): Unlike `_call_ollama()`, exceptions from retrieval/metadata hooks propagate unhandled instead of returning a structured error/warning response.
5. **`P2-05` — Overstated resolution of Phase 01 `P1-04` & unarchived Phase 01 raw artifact** ([PHASE_02_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_02_REPORT.md#L45)): `eval_suite.py` reads `pipe.config` (good), but `digest` and `quantization` remain unrecorded (`P1-03`). Phase 01's raw JSON (`P1-05`) is still in an ephemeral scratch dir outside the repo.
6. **`P2-06` — `enable_selective_thinking` silently inactive when `self._capabilities is None`** ([jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L278-L286)): `main.py` calls `diagnose_runtime()`, but `rag._get_pipeline()` and `eval_suite.py` do **not**, so `JVH_SELECTIVE_THINK=true` silently does nothing in Streamlit UI and evaluation runs.
7. **`P2-07` — Brittle string-split test for `app.py` upload behavior** ([tests/test_unified_pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_unified_pipeline.py#L224-L232)): Only inspects the chat-bar upload block via `split()`, missing the sidebar upload and `Remove PDF` gaps (`P1-04`).

---

## 4. Readiness Statement

- **Phase 02 Verdict:** **`APPROVED_WITH_MINOR_FOLLOWUPS`**
- **Phase 03 Entry:** **UNBLOCKED.** Address `P1-03` (true frozen baseline + `digest`/`quantization` provenance) directly in Phase 03, and fold `P1-02`/`P1-04`/`P1-05` into quick follow-up hygiene or their assigned foundation phases (**Phase 04/05/07**).
- **14B/35B & Fine-Tuning Gates:** Remain unchanged (`BLOCKED_ENV` / `BLOCKED_DATA`).

