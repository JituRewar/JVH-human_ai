# Phase 00 Report — Audit, Traceability & Baseline Freeze

**Date:** `2026-12-30`  
**Phase:** `00` (Audit, research-to-code reconciliation, traceability matrix, freeze starting point)  
**Status:** `IMPLEMENTED_VERIFIED` *(planning/audit phase only — zero application source files modified, zero commits, zero pushes, zero model downloads, zero fine-tuning)*  
**Git HEAD:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`main`, clean tracked tree; untracked prompt pack `JVH_Phase_Wise_Implementation_Prompts.md`)  
**Artifacts Created:**
- [BASELINE_MANIFEST.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/BASELINE_MANIFEST.json)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_00_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_00_REPORT.md)

---

## 1. Executive Summary

Phase 00 reconciled the Day 4 master research (`vijay_day4_improvemtn.md`), the earlier roadmap (`day4_improvement.md`), the 14B migration audit (`JVH_PHASE_01_14B_MIGRATION_AUDIT.md`), the gap handbooks (`skill_chat_gap.md` = 48 `GAP-CHAT` IDs, `skill_rag_gpa.md` = 44 `GAP-RAG` IDs), and all independent-review findings directly against the live codebase at **`b1827b7`**.

### Critical Host/Environment Discovery (Supersedes Historical Reports)
Live inspection on this machine proved that **runtime hardware and installed Ollama models differ materially** from `vijay_day4_improvemtn.md`:
- **CPU:** `13th Gen Intel(R) Core(TM) i7-1360P` (12 cores / 16 threads) — not `i7-12700` (12c/20t).
- **RAM / Swap:** `14Gi` total (`8.7Gi` available at audit), `4.0Gi` swap (`0B` used).
- **Python Environment:** `.venv` uses **Python `3.14.4`** with `ollama`, `streamlit==1.69.0`, `faiss-cpu==1.16.1`, `numpy==2.5.5`, `pymupdf==2.3`, `sentence-transformers==6.3.0`, `torch==2.16.0+cu132` (`pytest` is **not** installed; `unittest` works).
- **Installed Ollama Models (`0.40.26`):** **ONLY `qwen3:1.7b` (`8f68893c685c`, `1.4 GB`, `Q4_K_M`, `go_template`, `thinking` default `true`, Apache 2.0)**. None of `qwen3:14b`, `qwen3.6:35b`, `jvh-35b-2bit:latest`, `hf.co/unsloth/Qwen3.6-35B-A3B-GGUF:UD-IQ2_XXS`, or `llama3:latest` are installed on this host.
- **Implication for Phase 01:** `jvh/config.py:15` default `"qwen3:1.7b"` actually **matches** this host, though it is missing on Vijay's host. Any 14B or 35B model comparison in Phase 01 will be **`BLOCKED_ENV`** on this host unless weights are explicitly authorized/installed or run on the host that has them.

---

## 2. Stale Claims vs Live State at `b1827b7`

| Historical Claim (from `db0f86e` / prior reports) | Live State at `b1827b7` | Evidence |
|---|---|---|
| `app.py` fails with `SyntaxError` at L273 | **RESOLVED** (parses cleanly) | `ast.parse` = `31 OK, 0 FAIL` |
| `main.py` has duplicate `def main()` | **RESOLVED** (89 lines, single `def main()`) | Direct read of `main.py` |
| `rag.py` has 299+ lines of unreachable dead code | **RESOLVED** (`472` lines, delegates cleanly to `jvh.pipeline`) | Direct read of `rag.py` |
| `jvh/pipeline.py` drops 100% of book hits due to RRF vs cosine | **PARTIALLY RESOLVED** (`_dense_score()` added, **but** `IND-01` weak-top and `IND-02` sparse-only bugs remain!) | Direct repro below |
| `eval/eval_suite.py --mode baseline` measures legacy baseline | **INVALID** (calls `rag.ask_book` / `chat_general`, which now wrap `ConversationalPipeline`) | `eval/eval_suite.py:4,510-517` |
| `heldout_test_leakage_count: 0` in `validation_summary.json` | **UNVERIFIED / FAIL-OPEN** (both locked files are missing on disk!) | `datasets/documentation/validate_dataset.py:74` |
| `qwen3:1.7b` is absent locally | **FALSE ON THIS HOST** (`qwen3:1.7b` IS the only installed model here) | `ollama list` |

---

## 3. Classification of Verified Findings

### A. Confirmed Bugs (Reproduced Live at `b1827b7`)

| ID | Bug | Location | Exact Reproduced Output | Target Phase |
|---|---|---|---|---|
| `IND-01` | `book_maybe` drops strong secondary evidence when top-1 fused RRF hit has low `dense_score` | `jvh/pipeline.py:181-185` | `hit[0]=0.15, hit[1]=0.62` → `kept=0, pages=[], used=False` | **P04** |
| `IND-02` | `book_explicit` drops sparse-only exact-entity hits with low `dense_score` | `jvh/pipeline.py:188` | `bm25_score=8.5, dense_score=0.10` → `kept=0, used=True` | **P04** |
| `IND-03` | Missing locked held-out files silently skipped (fail-open leakage report) | `datasets/documentation/validate_dataset.py:74` | Both locked JSONLs `exists=False`, yet reports `leakage=0` | **P03** |
| `IND-04` | Empty `valid_pages` skips `strip_invalid_citations()`; retry `answer2` is unvalidated | `jvh/pipeline.py:372-394` | `strip_invalid_citations("...[Page 42]...", [])` → leaves `[Page 42]` intact | **P04** |
| `IND-05` | Stale index schema (no `doc_id`, version, or source fingerprint in `chunks.json`) | `data/books/*/chunks.json` | Both books have `chunk0_keys=['page', 'text']` | **P19** |
| `IND-06` | Hardcoded `default_year=2025` & explicit years ignored in date diff | `jvh/tools.py:92,135` | `Feb 28 -> Mar 1` → `1 days`; `Feb 28, 2024 -> Mar 1, 2024` → `None` | **P16** |
| `IND-07` | Quoted/instructional prompts trigger deterministic tool false positives | `jvh/tools.py:100-185` | `"Don't solve it, just explain what is 2+2"` → `math_eval: '4'` | **P16** |
| `IND-08` | Chat-bar PDF switch (`📎`) omits clearing `st.session_state["messages"]` | `app.py:257-268` vs `:111` | Sidebar clears `messages`; chat-bar uploader leaks prior chat | **P07/P19** |
| `IND-09` | UI consent checkbox & Forget buttons mutate orphaned `SessionMemory`, ignored by `rag.py` | `app.py:151-175` vs `rag.py:441,466` | `rag.py` executes `_ = (state, memory)` | **P05/P07** |
| `IND-10` | Empty `README.md` (0B), incomplete `requirements.txt` (12 pkgs), no CI, unignored `data/` | Repo root | No `.github/`; missing `streamlit`, `faiss-cpu`, `pymupdf`, `sentence-transformers`, `numpy` | **P02** |
| `GAP-005`/`NEW-006` | Short social replies (`ok`) unconditionally wipe history | `jvh/pipeline.py:332` | `route_message("ok")` → `acknowledgment, is_short_social=True` | **P09** |
| `GAP-006` | Hinglish active listening misrouted to `casual` | `jvh/router.py` | `"bas sun"`, `"bhai bas sun lo..."`, `"advice nahi chahiye"` → `casual` | **P12** |
| `NEW-003` | Grief-in-history regression in `jvh/router.py` | `jvh/router.py` vs `policy.py` | Turn-2 `"tell me a joke"` after bereavement: `jvh.router=False`, `policy.is_grief_turn=True` | **P11** |
| `GAP-007..014` | Legacy `SessionMemory` poisoning (negated forget, translate, imagine, negation, quote, assistant echo) | `memory.py` | Repro confirmed: `"Don't forget my city"` deleted `city=None`; Translate saved `Rohan/Mumbai`; Imagine saved `IIT Bombay`; quote saved `Goa`; assistant echo survived `filter_history_for_forgotten` | **P06/P07** |
| `GAP-012`/`015` | Hinglish & phrasing corrections missed | `jvh/memory.py` | `"nahi bhai, KaviAI nahi KavyaAI hai"` → `{}`; `"company name changed to BetaTech"` → `{}` | **P06** |
| `GAP-025` | All 6 Hinglish state controls route to `casual`/`none` | `jvh/router.py` | `ruk`, `wait`, `nahi dusra`, `wahi wala`, `rehne de`, `continue` → `casual, none` | **P08/P09** |
| `GAP-027` | 7/7 tested Hinglish sentences misdetected as `english` | `jvh/language.py` | `interview postpone ho gaya`, `maine plan cancel kar diya`, etc. → `english` | **P10** |
| `GAP-029` | `trim_history_to_budget()` counts history only (ignores sys/memory/RAG/output) | `jvh/memory.py:153` | Confirmed by source read | **P15** |
| `GAP-030` | Split-brain memory stores (`memory.py` JSON vs `jvh/memory.py` SQLite) | `memory.py`, `jvh/memory.py` | Confirmed by source read | **P05/P07** |

### B. Partially Implemented Features
- Hybrid FAISS + BM25 + RRF retrieval (`rag.py`, `retrieval.py`), opening-scene early-page pool, PDF cleaner code (stale caches on disk).
- `jvh/validators.py` (whitespace normalizer, fake word-count strip, grief emoji strip, contradictory abstention cleanup, echo/loop/identity/capability/meaning-diff checks) — retry path not revalidated.
- `jvh/config.py` env overrides (`JVH_MODEL`, `OLLAMA_HOST`).
- `jvh/memory.py` SQLite isolation (`user_id/profile_id`) — lacks `project_id`, consent flag, provenance, auto-extraction, bi-temporal fields.

### C. Unverified Hypotheses (Require Live Eval / Phase 03+)
- Live 14B/35B quality improvements on repetition (`GAP-017`), unnecessary questions (`GAP-018`), sycophancy (`GAP-019`), and creative writing (`FEAT-008`).
- `FEAT-108` 2-hop observation-expanded RRF gain on JVH's own books (Day 4 numbers are from external LoCoMo dataset, not JVH books).
- `FEAT-098` selective `think=True` latency/quality trade-off.

### D. Blocked Items
- **Original locked held-out test files:** `evaluations/datasets/chat_heldout_test.jsonl` (50 rows, `203e622528862647`) and `evaluations/datasets/rag_heldout_test.jsonl` (50 rows, `30b297b9b971bc1d`) are **MISSING** on disk (`BLOCKED_MISSING`).
- **Fine-tuning / SFT / DPO (`FEAT-162`):** **`NO-GO / BLOCKED_DATA`** (`0` human-approved records in `datasets/reviewed/`).
- **14B/35B local model benchmarks (`FEAT-139`):** **`BLOCKED_ENV`** on this host (only `qwen3:1.7b` is installed).

---

## 4. Verification Commands & Results Executed

| Check | Command | Result |
|---|---|---|
| Git state | `git rev-parse HEAD && git status -s` | `b1827b7019dfc942bb55aeecec0b16d2abc05d1c`, only `?? JVH_Phase_Wise_Implementation_Prompts.md` |
| AST syntax check | `ast.parse` across all 31 `.py` files | **`31 OK, 0 FAIL`** |
| Bytecode compile | `.venv/bin/python -m compileall -q ...` | **`PASS` (exit 0)** |
| Legacy unit tests | `.venv/bin/python -m unittest test_profile_memory.py -v` | **`13/13 OK` (`0.003 s`)** *(tests orphaned `memory.py`/`policy.py`)* |
| Active pipeline tests | `.venv/bin/python -m unittest tests/test_jvh_pipeline.py -v` | **`18/18 OK` (`0.019 s`)** *(mocked/unit)* |
| Isolated gap probes | Custom inline Python probe script via `.venv/bin/python` | All P0/P1 bugs reproduced verbatim (see Section 3A) |
| Source immutability | No application source files edited | Verified |

---

## 5. Prioritized Dependency Order & Readiness for Phase 01

1. **P0 Foundation (Phases 01–07):**
   - **P01:** Runtime model config verification & safe baseline on available `qwen3:1.7b` (`8f68893c685c`); record 14B/35B explicitly as `BLOCKED_ENV` on this host.
   - **P02:** One active pipeline contract, pin full `requirements.txt`, README, `.gitignore` for `data/`, CI workflow (`IND-10`, `NEW-007`).
   - **P03:** Fix fail-closed eval/dataset gates (`IND-03`), fix invalid `baseline` mode wrapper, record model digest provenance (`FEAT-156`).
   - **P04:** Fix `IND-01` (weak-top), `IND-02` (sparse-only), `IND-04` (empty-page citation strip + retry revalidation).
   - **P05–P07:** Unify SQLite store, wire UI consent (`IND-09`), add write-intent gate (`GAP-007..015`), cascading deletion + chat-bar doc-switch clear (`IND-08`, `GAP-011/030`).
2. **P0/P1 Human Intelligence (Phases 08–16):** State machine (`P08`), short-reply context (`P09`), Hinglish (`P10`), grief-in-history (`P11` — note: eligible for early targeted fix), active listening (`P12`), behavior spec (`P13`), writing fidelity (`P14`), total token budgets (`P15`), temporal/tool fixes (`P16`: `IND-06`, `IND-07`).
3. **Retrieval & Operations (Phases 17–24):** Semantic recall (`P17`), observations (`P18`), versioned hybrid RAG (`P19`: `IND-05`), multi-hop (`P20`), streaming/continuation (`P21`), background (`P22`), local observability (`P23`), CPU/RAM tuning (`P24`).
4. **Release / FT Gate (Phase 25):** Remains **`BLOCKED_DATA`** until real human-approved data and locked held-out suite exist.

### Phase 00 Gate Verification
- [x] All **162 `FEAT` IDs** mapped to a phase or explicit defer/block rationale in `implementation/JVH_IMPLEMENTATION_TRACKER.md`.
- [x] Overlapping `GAP-D4`, `GAP-001..030`, `NEW-001..008`, `GAP-CHAT`, `GAP-RAG`, and `IND-01..10` consolidated without double-counting.
- [x] 100% of known P0 issues have a concrete test plan.
- [x] Zero application source code modifications, commits, pushes, downloads, or training runs.
- [x] Missing locked eval files recorded as `BLOCKED_MISSING`, not `0` leakage.

**Readiness for Phase 01:** **READY** (pending independent review of Phase 00).

