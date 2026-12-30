# Phase 02 Report — Unified Pipeline, Contracts, Dependencies & CI

**Date:** `2026-12-30`  
**Phase:** `02` (One active pipeline, typed request/response contracts, legacy module audit, reproducible setup, doctor & CI)  
**Status:** `IMPLEMENTED_VERIFIED`  
**Git HEAD:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`main`, scoped uncommitted changes only; zero commits/pushes, zero model downloads, zero fine-tuning, zero new heavy frameworks)  
**Artifacts Referenced:**
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_01_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_01_REPORT.md)
- [PHASE_01_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_01_INDEPENDENT_REVIEW.md)

---

## 1. Architecture Before vs. After

### Before Phase 02
- `app.py` ran legacy `conversation_style.route_message()` and `multilingual.detect_language()`, then branched to `rag.answer_book_metadata()` (bypassing the pipeline completely), `rag.ask_book()` (omitting `writing_coach`), or `rag.chat_general()`.
- `rag.py` ignored `state: ContinuationState` and `memory: SessionMemory`, held a mutable `_PIPELINE_SINGLETON` pinned to `user_id="default", profile_id="default"`, and retained unused `MODEL_NAME, OLLAMA_HOST` imports.
- `jvh/pipeline.py` ran `jvh.router.route_message()` a **second time** with no typed request/response contract, skipped `validate_runtime_config()` in `__init__` (`P1-03`), and left `enable_selective_thinking` unused (`P2-01`).
- Chat-bar PDF uploads in `app.py` did not clear prior `messages` (`IND-08`).
- `README.md` was empty (`0 B`), `requirements.txt` listed only 12 packages, `.gitignore` lacked private-data rules (`data/`, `*.db`, `*.faiss`, `*.pdf`), and no `.github/workflows/ci.yml` or `doctor` utility existed (`IND-10`).

### After Phase 02
All active entry points (`main.py`, `app.py`, `rag.py`, `eval/eval_suite.py`) execute **one authoritative orchestration path**:

```
main.py (CLI)              ──┐
app.py  (Streamlit UI)     ──┼──► ConversationRequest ──► ConversationalPipeline.handle() ──► ConversationResponse
rag.py  (compat facade)    ──┤                                  │
eval/eval_suite.py (eval)  ──┘                                  ├── Single-pass jvh.router.route_message()
                                                                ├── Deterministic tools & PDF metadata hook
                                                                ├── Conditional RAG (retrieve_fn)
                                                                ├── Per-request user_id / profile_id / consent
                                                                └── RuntimeConfig-validated Ollama call
```

- **Typed contracts** in [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py): `ConversationRequest`, `RoutingSummary`, `EvidenceProvenance`, `ConversationResponse` (with backward-compatible `.to_dict()`).
- **Zero double-routing** across `app.py` → `rag.handle_request()` → `ConversationalPipeline.handle()`.
- **Per-request identity isolation** (`user_id`, `profile_id`, `conversation_id`, `memory_consent`, `book_hash`, `book_name`, `interaction_mode`) passed explicitly on every turn.
- **PDF metadata queries** routed *inside* the pipeline via injectable `metadata_fn` (defaulting to `rag.answer_book_metadata`).
- **Chat-bar PDF switch fix (`IND-08`)**: clears `st.session_state["messages"]` and rotates `conversation_id`.
- **Phase 01 review follow-ups resolved**: `P1-03` (`validate_runtime_config` in `__init__`), `P1-04` (`eval_suite.py` reads `pipe.config`), `P2-01` (`enable_selective_thinking` wired), `P2-02` (`timeout`/`unavailable` unit-tested), `P2-03` (`closing()` in `jvh/memory.py`, zero `ResourceWarning`), `P2-04` (removed unused imports in `rag.py`), `P2-05` (`_parse_bool_env` raises `RuntimeConfigError`).

---

## 2. Architecture Alternatives Considered

| Criterion | A. Existing Wrappers | **B. Typed Contract + Unified Orchestrator (Selected)** | C. Heavy Framework (LangGraph / Agents SDK / Letta) |
|---|---|---|---|
| **Maintainability** | Low (duplicate routing/state) | **High** (1 dataclass contract, 1 `handle()`) | Medium (framework upgrade churn) |
| **Modularity** | Low | **High** (small cohesive `jvh/*` modules) | High (over-engineered for local CPU) |
| **Extensibility** | Poor | **High** (clean DI hooks for P03–P25) | High |
| **Runtime overhead** | Low | **Negligible** (pure stdlib dataclasses) | Higher (extra deps, abstraction layers) |
| **Testability** | Fragile | **High** (mocked/offline DI without Ollama) | Medium |
| **Backward compatibility** | Preserved | **Preserved** (`respond()`, `rag.chat_general`, `rag.ask_book`) | Breaking |
| **Future state/memory/RAG** | Blocked | **Ready** (explicit scope & consent fields) | Ready |

**Decision:** Selected **Option B** — lightweight pure-Python typed contracts (`ConversationRequest` / `ConversationResponse`) over `ConversationalPipeline.handle()`, inspired by explicit state/run-context boundaries from LangGraph, OpenAI Agents SDK, and Letta **without** installing any heavy frameworks.

---

## 3. Legacy Module Investigation & Classification

| Module | Classification | Rationale / Current Status |
|---|---|---|
| `memory.py` (`SessionMemory`) | **`PARTIALLY_CONNECTED`** | Used by `app.py` sidebar UI for session-only opt-in toggle & display; ignored by `rag.py` until unified SQLite store (Phase 05/07). Tested by `test_profile_memory.py` (13/13 OK). |
| `conversation_style.py` | **`DUPLICATED`** | Superseded by `jvh/router.py` (removed from `app.py`). Retained on disk for historical verification script compatibility (`verification/`). |
| `multilingual.py` | **`DUPLICATED`** | Superseded by `jvh/language.py` (removed from `app.py`). Still imported by `continuation.py`. |
| `policy.py` | **`PARTIALLY_CONNECTED`** | Core guards live in `jvh/validators.py` and `jvh/prompts.py`; retained for `test_profile_memory.py` and Phase 11 grief-safety migration reference. |
| `continuation.py` | **`DEFERRED`** | Instantiated in `app.py` session state; ignored by `rag.py`. Full continuation/cancellation integration is scheduled for **Phase 21**. |
| `book_intelligence.py` | **`PARTIALLY_CONNECTED`** | `build_book_profile()` is imported and exposed via `rag.get_book_profile()`; full chapter/timeline/literary wiring scheduled for **Phase 19**. |

No legacy modules were deleted prematurely.

---

## 4. Confirmed Gaps Reproduced Before Changing Code

1. `rag.chat_general()` / `rag.ask_book()` silently ignored `state` and `memory` parameters.
2. `rag._get_pipeline()` used a global singleton pinned to `user_id="default", profile_id="default"`.
3. `ConversationalPipeline.__init__` accepted invalid `RuntimeConfig(num_ctx=99999, repeat_penalty=0.0, request_timeout_s=-5.0)` (`P1-03`).
4. `rag.py` kept unused `MODEL_NAME, OLLAMA_HOST` imports (`P2-04`).
5. Duplicate `route_message` (`conversation_style.py` + `jvh/router.py`) and `detect_language` (`multilingual.py` + `jvh/language.py`) active simultaneously in `app.py`.
6. `_parse_bool_env("JVH_THINK", False)` silently coerced `"maybe"` to `False` (`P2-05`).
7. `app.py` chat-bar PDF uploader did not clear `messages` (`IND-08`), and `ask_book()` omitted `writing_coach`.

---

## 5. Changed & Added Files

### Added
- [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py)
- [jvh/doctor.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/doctor.py)
- [tests/test_unified_pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_unified_pipeline.py)
- [.env.example](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/.env.example)
- [.github/workflows/ci.yml](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/.github/workflows/ci.yml)
- [implementation/reports/PHASE_02_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_02_REPORT.md)

### Modified
- [jvh/__init__.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/__init__.py) — Export contracts & pipeline
- [jvh/config.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/config.py) — Strict `_parse_bool_env()` (`P2-05`)
- [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) — Clean `contextlib.closing()` on SQLite connections (`P2-03`)
- [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) — `__init__` validation (`P1-03`), `handle(ConversationRequest) -> ConversationResponse`, `metadata_fn`, `enable_selective_thinking` (`P2-01`), thin `respond()` wrapper
- [main.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/main.py) — Uses `ConversationRequest` + `pipeline.handle()`
- [rag.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/rag.py) — Removed unused imports (`P2-04`), added `handle_request()`, wired `metadata_fn`, kept compatibility wrappers with explicit identity/consent kwargs
- [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py) — Removed legacy `conversation_style`/`multilingual` routing, sends `ConversationRequest` to `rag.handle_request()`, fixes `IND-08` chat-bar PDF switch history leak
- [eval/eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/eval_suite.py) — Uses `ConversationRequest` + `pipe.handle()`, reads provenance from `pipe.config` (`P1-04`)
- [requirements.txt](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/requirements.txt) — Core + optional UI/RAG dependencies with compatible bounds
- [.gitignore](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/.gitignore) — Protects `data/`, `*.db`, `*.sqlite*`, `*.faiss`, `*.pdf`, `datasets/private/`
- [README.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/README.md) — Setup, doctor, CLI/UI startup, tests & privacy instructions
- [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md) — Updated Phase 02, `IND-08`, `IND-10`

---

## 6. Verification Results (Mocked vs. Live Separated)

| Check | Type | Result |
|---|---|---|
| `.venv/bin/python -m compileall -q jvh main.py app.py rag.py eval/eval_suite.py tests` | Static | **PASS** (exit 0) |
| `.venv/bin/python -m jvh.doctor` | **Live Env + Ollama** | **`OK`** (Python `3.14.4`, `qwen3:1.7b`, `8f68893c685c`, `Q4_K_M`, `ctx_max=40960`, `thinking=True`, all core/UI/RAG deps `True`) |
| `unittest discover -s tests -v` | Unit / Mocked | **38/38 OK** (`2.338s`, **0 warnings**) |
| `unittest test_profile_memory.py -v` | Unit (legacy module) | **13/13 OK** (`0.003s`) |
| `rag.handle_request(ConversationRequest(message="Hi", ...))` | **Live Ollama (`qwen3:1.7b`)** | `greeting` · `602.8 ms` · `done_reason=stop` · `"Hello! I'm glad to meet you. How can I assist you today?"` |
| `rag.handle_request(ConversationRequest(message="What is 14 * 7 - 12?", ...))` | Deterministic tool | `deterministic_tool` · `math_eval` · `'86'` |
| `rag.handle_request(ConversationRequest(message="...rainy train station in Jaipur", interaction_mode="writing_coach", writing_coach=True))` | **Live Ollama (`qwen3:1.7b`)** | `writing_coach` · `2532.9 ms` · `done_reason=stop` |

---

## 7. Deferred Features, Remaining Risks & Phase 03 Readiness

- **Deferred (by design):** Full SQLite memory schema unification & UI consent store wiring (**Phase 05/07**), dialogue-state machine (**Phase 08**), `continuation.py` integration (**Phase 21**), `book_intelligence.py` full wiring (**Phase 19**), and clean-venv fresh `pip install` (existing `.venv` already validated; no external downloads performed).
- **Remaining risks:** `eval/eval_suite.py --mode baseline` still delegates to `ConversationalPipeline` (true frozen baseline scheduled for **Phase 03**); `jvh/pipeline.py` keeps lazy `rag.retrieve_top_k`/`answer_book_metadata` imports inside defaults (no circular import at module load time).
- **Note on Python version:** Host `.venv` runs Python `3.14.4`; CI uses `3.11` for broad wheel compatibility.

### Acceptance Gates
- [x] One authoritative runtime orchestration path (`ConversationalPipeline.handle`).
- [x] No conflicting duplicate execution paths across CLI, Streamlit, RAG, and evaluation.
- [x] Consistent model configuration across entry points (`RuntimeConfig` validated at `__init__`).
- [x] Explicit identity, consent, and document scope propagation (`ConversationRequest` / `ConversationResponse`).
- [x] Existing verified functionality preserved (`51/51` unit tests pass + live smoke tests).
- [x] Reproducible setup (`requirements.txt`, `README.md`, `.env.example`, `.gitignore`, `jvh.doctor`, CI workflow).
- [x] No unnecessary framework dependencies.

**Readiness for Phase 03:** **`READY`**.

