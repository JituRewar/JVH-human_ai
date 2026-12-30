# Phase 00 Independent Review — JVH Human AI

**Reviewer Role:** Independent AI Systems Architect & Senior Code Reviewer  
**Date:** `2026-12-30`  
**Reviewed Artifacts:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_00_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_00_REPORT.md)
- [BASELINE_MANIFEST.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/BASELINE_MANIFEST.json)
- [vijay_day4_improvemtn.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/vijay_day4_improvemtn.md)
- [day4_improvement.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/day4_improvement.md)
- [skill_chat_gap.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/skill_chat_gap.md)
- [skill_rag_gpa.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/skill_rag_gpa.md)
- [JVH_PHASE_01_14B_MIGRATION_AUDIT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/JVH_PHASE_01_14B_MIGRATION_AUDIT.md)
- Live source code, tests, data artifacts, and Git state at `b1827b7`

**Policy Compliance:** Zero application source files modified, zero commits, zero pushes, zero model downloads, Phase 01 NOT started.

---

## Final Decision

**`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 00 met its core audit/freeze objectives: zero application source files were modified, all 162 `FEAT` IDs are present and uniquely mapped, all 24 SHA-256 hashes in `BASELINE_MANIFEST.json` match the live tree, the host/Ollama environment discovery is accurate, blocked artifacts are honestly flagged, and the major P0 bugs reproduce live. The minor follow-ups below (tracker hygiene for empty `P18`, phrasing-sensitive repro precision, and additional P0/P1 sub-bugs spotted during review) can be logged into the tracker without blocking Phase 01.

---

## 1. Summary Findings Table (Classified)

| # | Verification Requirement | Classification | Evidence Summary |
|---|---|---|---|
| 1 | 162 original `FEAT` IDs mapped without missing/duplicates | **VERIFIED** *(minor follow-up: `P18` has 0 rows)* | `FEAT-001..162`: 162 rows, 162 unique, 0 missing, 0 duplicates; Sec 4 totals match exactly; `GAP-CHAT-001..048` and `GAP-RAG-001..044` all covered in Sec 1. |
| 2 | Independent reproduction of major confirmed bugs | **VERIFIED** *(with phrasing nuance on `GAP-027` & `Imagine`)* | Reproduced `IND-01`, `IND-02`, `IND-03`, `IND-04`, `IND-06`, `IND-07`, `IND-08`, `IND-09`, `IND-10`, `GAP-005`, `GAP-006`, `NEW-003`, `GAP-012`, `GAP-015`, `GAP-025`, `GAP-027`, `SessionMemory` poison/forget bugs. |
| 3 | Incorrect conclusions, stale findings & unsupported assumptions | **PARTIAL** | Phase 00 correctly retired stale `db0f86e` claims (`app.py` SyntaxError, `main.py` dup `def main()`, `rag.py` dead code, `qwen3:1.7b` absent). Minor imprecisions found in `GAP-027` count (5/7 in our run vs 7/7 claimed) and `"Imagine ..."` `SessionMemory` wording (did not reproduce verbatim). |
| 4 | Active runtime path verification | **VERIFIED** | Confirmed `app.py` → `rag.py` (`_ = (state, memory)`) → `jvh/pipeline.py`; confirmed `policy.py`, `memory.py`, `continuation.py`, `book_intelligence.py` are orphaned from active `jvh/pipeline.py`. |
| 5 | Partially implemented features falsely marked complete | **VERIFIED** | None falsely marked `ACTIVE_VERIFIED` for broken paths; `FEAT-007` (whitespace normalizer), `FEAT-067` (fake wordcount strip), `FEAT-104` (abstention sanitizer), `FEAT-119` (`CapabilityRegistry`), `FEAT-145` (XML delimiter), `FEAT-146` (no pickle) are legitimately active. |
| 6 | Dependency ordering across phases | **VERIFIED** *(minor follow-up)* | Foundation order `P00→P01→P02→P03→P04→P05→P06→P07` is sound. Minor risk: `P18` has 0 `FEAT` IDs mapped; `IND-08` (1-line `app.py` doc-switch clear) deferred to `P07/P19` leaves a live cross-doc leak open during `P02–P06`. |
| 7 | Compile, unit & integration checks | **VERIFIED** | `ast.parse` `31 OK / 0 FAIL`; `compileall` PASS; `test_profile_memory.py` `13/13 OK` (`0.003s`, orphaned legacy code); `tests/test_jvh_pipeline.py` `18/18 OK` (`0.019s`, mocked/unit). |
| 8 | Baseline model config, eval artifacts & reproducibility | **VERIFIED** | `ollama 0.40.26`; ONLY `qwen3:1.7b` (`8f68893c685c`, `1.4 GB`, `Q4_K_M`, `go_template`, `thinking` default `true`, Apache-2.0). `eval/*.json` lack `model` key; `--mode baseline` wraps `ConversationalPipeline`; locked held-out files missing (`BLOCKED_MISSING`); `0` approved training records. |
| 9 | Additional P0/P1 gaps missed by Phase 00 | **MISSING** | Found 6 additional gaps (2 P0 companion bugs, 2 P1 runtime/UI gaps, 1 P0 consent gap, 1 P2 redundant check) — see Section 5. |
| 10 | No application source code modified during Phase 00 | **VERIFIED** | `git diff --stat` empty; only `JVH_Phase_Wise_Implementation_Prompts.md` and `implementation/` untracked; `24/24` SHA-256 manifest hashes match. |

---

## 2. Detailed Verification Evidence

### 2.1 Feature & Gap ID Traceability Audit
Command executed against [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md), [vijay_day4_improvemtn.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/vijay_day4_improvemtn.md), [skill_chat_gap.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/skill_chat_gap.md), and [skill_rag_gpa.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/skill_rag_gpa.md):
- `tracker` Section 3 rows: **`162` total, `162` unique**, missing `[]`, extra `[]`, duplicates `[]`.
- `vijay_day4_improvemtn.md` unique `FEAT-###` IDs: **`162`**, missing `[]`.
- Section 4 summary table vs computed row counts: **`0` mismatches**.
- `skill_chat_gap.md`: **`48` unique IDs (`GAP-CHAT-001..048`)** — all covered in tracker Section 1 (after range expansion).
- `skill_rag_gpa.md`: **`44` unique IDs (`GAP-RAG-001..044`)** — all covered in tracker Section 1 (after range expansion).
- **Minor follow-up (`MISSING`):** Phase `P18` (Observation Extraction & Provenance) appears in Section 1 of the tracker (`GAP-014`, `GAP-CHAT-026`) but has **`0` `FEAT-###` rows** assigned in Section 3 / omitted from Section 4 (`FEAT-040` and `FEAT-044` are assigned to `P06`).

### 2.2 Independent Bug Reproductions
Executed directly via `.venv/bin/python` against live modules (mocking only the Ollama network call inside `ConversationalPipeline`):

- **`IND-01` (`book_maybe` weak-top drop) — VERIFIED:**
  - Prompt: `'Why did Pierre feel lost?'` → `RouteDecision(should_retrieve='book_maybe')`.
  - Hits: `hit[0]` (`dense_score=0.15, score=0.025`), `hit[1]` (`dense_score=0.62, score=0.024`).
  - Result: `sources_kept=0, pages=[], retrieval_used=False`, and model output `'Stub answer [Page 99].'` returned unstripped.
- **`IND-02` (`book_explicit` sparse-only drop) — VERIFIED:**
  - Prompt: `'In the book what is XYZ-999?'` with `strict_book=True`, hit `bm25_score=8.5, dense_score=0.10`.
  - Result: `sources_kept=0, retrieval_used=True, warnings=['no_relevant_excerpts']`.
- **`IND-03` (fail-open dataset validation) — VERIFIED:**
  - Both `evaluations/datasets/chat_heldout_test.jsonl` and `rag_heldout_test.jsonl` have `exists() == False`, yet `datasets/documentation/validation_summary.json` records `heldout_test_leakage_count: 0` due to `if hf.exists():` in [validate_dataset.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/datasets/documentation/validate_dataset.py#L74).
- **`IND-04` (empty `valid_pages` bypass + unvalidated retry) — VERIFIED:**
  - `strip_invalid_citations("According to [Page 42], yes.", [])` → `('According to [Page 42], yes.', [])`.
  - Retry repro: `answer1` triggered loop retry; `answer2` returned `'I checked [Page 99] and foo bar baz qux quux foo bar baz qux quux foo bar baz qux quux'`; pipeline returned `answer2` verbatim (`extra_calls=1`, zero post-retry warnings).
- **`IND-05` (stale index schema) — VERIFIED:**
  - `b5014f14d5fd51aa` (`Attitude-is-everything.pdf`, 125 pp, 679 chunks) and `bc40e3faf76cdae9` (`war-and-peace_book.pdf`, 2,299 pp, 12,354 chunks) both have `chunk0_keys=['page', 'text']`.
- **`IND-06` (`default_year=2025` & explicit years ignored) — VERIFIED:**
  - `'How many days are between Feb 28 and Mar 1?'` → `'There are 1 days between Feb 28 and Mar 1.'`
  - `'How many days are between Feb 28, 2024 and Mar 1, 2024?'` → `None`
- **`IND-07` (quoted/instructional tool FP) — VERIFIED:**
  - `"Don't solve it, just explain what is 2+2"` → `{'tool': 'math_eval', 'answer': '4'}`.
- **`IND-08` (chat-bar PDF switch history leak) — VERIFIED (source inspection):**
  - Sidebar uploader ([app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L111)) clears `st.session_state["messages"] = []`; chat-bar `📎` uploader ([app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L257-L268)) omits clearing `messages`.
- **`IND-09` (UI consent/forget disconnect) — VERIFIED (source inspection):**
  - [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L151-L175) mutates `SessionMemory`, while [rag.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/rag.py#L441) and [rag.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/rag.py#L466) execute `_ = (state, memory)`.
- **`IND-10` (repo hygiene) — VERIFIED:**
  - `README.md` = `0` bytes; `.github/` does not exist; `requirements.txt` lists only 12 packages (missing `streamlit`, `faiss-cpu`, `pymupdf`, `sentence-transformers`, `numpy`); `.gitignore` does not ignore `data/`.
- **`GAP-005` / `NEW-006` — VERIFIED:** `route_message("ok")` sets `is_short_social=True`, which causes `jvh/pipeline.py:332` to set `trimmed_history = []`.
- **`GAP-006` — VERIFIED:** `"bas sun"`, `"bhai bas sun lo kuch bolna mat"`, `"advice nahi chahiye"` all route to `mode=casual`.
- **`NEW-003` — VERIFIED:** Turn-2 `"tell me a joke"` after bereavement: `jvh.router.is_grief_sensitive=False`, whereas orphaned `policy.is_grief_turn=True`.
- **`GAP-025` — VERIFIED:** `"ruk"`, `"wait"`, `"nahi dusra"`, `"wahi wala"`, `"rehne de"`, `"continue"` all route to `mode=casual, should_retrieve=none`.
- **`GAP-012` / `GAP-015` — VERIFIED:** `extract_correction_overrides` returns `{}` for both `"nahi bhai, KaviAI nahi KavyaAI hai"` and `"company name changed to BetaTech"`.
- **`GAP-027` — VERIFIED (with nuance):** On 7 Hinglish test phrases, 5/7 were misdetected as `english` (`interview postpone ho gaya`, `maine plan cancel kar diya`, `kal milte hain office mein`, `aaj mood off hai`, `thoda wait karo`), while 2/7 (`mujhe samajh nahi aa raha`, `ye book bahut acchi hai`) detected as `hinglish`.
- **`SessionMemory` poisoning — PARTIAL/VERIFIED:** `"Don't forget my city"` added `'city'` to `forgotten_keys`; `"Translate to Hindi: My name is Rohan and I live in Mumbai"` poisoned `{'name': 'Rohan', 'city': 'Mumbai'}`; `'He said "I live in Goa"'` poisoned `city: 'Goa'`; `filter_history_for_forgotten` kept the assistant echo. However, `"Imagine I studied at IIT Bombay"` did **not** trigger a write with that exact phrasing in our repro (phrasing-sensitive).

---

## 3. Environment, Model & Artifact Verification

| Check | Independent Result | Matches Phase 00? |
|---|---|---|
| CPU / RAM / Swap | `i7-1360P` (12c / 16t), `14Gi` RAM (`8.5Gi` avail), `4.0Gi` swap (`0B` used) | **YES** |
| Python `.venv` | Python `3.14.4`, `pytest` installed: `False` | **YES** |
| Ollama & models | `0.40.26`; ONLY `qwen3:1.7b` (`8f68893c685c`, `1.4 GB`, `Q4_K_M`, `go_template`, `thinking` default `true`, stops `<|im_start|>`, `<|im_end|>`, Apache-2.0); `ollama ps` empty | **YES** |
| `data/memory.db` | `memories` table exists, `0` rows | **YES** |
| `datasets/reviewed/approved_empty.jsonl` | `0` lines (`training_ready: False`, `20` unreviewed in each of `sft/` and `preference/`) | **YES** |
| `eval/*.json` provenance | Neither `baseline_results.json` nor `pipeline_results.json` has a `model` field; `eval_suite.py --mode baseline` calls `rag.ask_book`/`rag.chat_general` | **YES** |
| `BASELINE_MANIFEST.json` SHA-256 | `24/24` files match exactly (`0` mismatches) | **YES** |
| `git status` / `git diff --stat` | Empty diff on tracked files; only `JVH_Phase_Wise_Implementation_Prompts.md` and `implementation/` untracked | **YES** |

---

## 4. Test & Static Check Results

- `ast.parse` across all `.py` files: **`31 OK, 0 FAIL`**
- `.venv/bin/python -m compileall -q ...`: **`PASS` (exit 0)**
- `.venv/bin/python -m unittest test_profile_memory.py -v`: **`13/13 OK` (`0.003s`)** *(note: tests orphaned `memory.py`/`policy.py`, not active `jvh/`)*
- `.venv/bin/python -m unittest tests/test_jvh_pipeline.py -v`: **`18/18 OK` (`0.019s`)** *(mocked/unit)*

---

## 5. Additional P0/P1/P2 Gaps Missed by Phase 00

| Severity | Location | Finding | Recommended Target Phase |
|---|---|---|---|
| **P0** | [jvh/validators.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/validators.py#L143) | `strip_invalid_citations()` itself returns `(reply, [])` when `not valid_pages` (fails open independently of `jvh/pipeline.py:390`). Fixing only the caller will leave this bug active. | **P04** |
| **P0** | [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L381-L386) | Retry path (`answer2`) skips loop, echo, identity theft, false capability, `meaning_diff`, `reversion`, and `script_mismatch` checks — verified live (forged `[Page 99]` + repetition loop returned unflagged). | **P04** |
| **P0** | [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L109) | Active SQLite `MemoryStore` has no opt-in consent parameter; `/remember` writes directly regardless of UI consent state. | **P05 / P07** |
| **P1** | [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L194-L205) | `_call_ollama()` lacks `try/except` for unreachable Ollama, missing model, or request timeout; errors leak raw exceptions in CLI. | **P01 / P02** |
| **P1** | [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L217), [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py#L375) | Passage viewer renders raw RRF `s['score']` (`~0.025`) to users instead of `dense_score` / `rrf_score`. | **P02 / P04** |
| **P2** | [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L368-L370) | Calls `detect_script_mismatch()` twice in the same `elif`/`if` branch. | **P02 / P10** |

---

## 6. Minor Follow-Ups Before/During Phase 01

1. Update `JVH_IMPLEMENTATION_TRACKER.md` to map or explicitly annotate `P18` (currently `0` `FEAT` rows assigned).
2. Add the 6 newly found gaps from Section 5 to their target phases in the tracker.
3. Clarify phrasing sensitivity for `GAP-027` (5/7 in our independent probe) and `SessionMemory` `"Imagine ..."` repro.
4. Keep **Phase 01** strictly scoped to runtime model config verification and `qwen3:1.7b` (`8f68893c685c`) baseline on this host; record 14B/35B comparisons as **`BLOCKED_ENV`**.
5. Consider pulling the 1-line `IND-08` fix (`st.session_state["messages"] = []` on chat-bar PDF switch) forward into `P02` rather than leaving a live P0 leak open until `P07`/`P19`.

