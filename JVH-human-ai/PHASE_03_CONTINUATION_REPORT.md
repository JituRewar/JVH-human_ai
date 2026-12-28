# JVH Human AI — Phase 03 Continuation, Repetition & Incomplete Response Report

> **Model:** `qwen3:1.7b` (unchanged — zero fine-tuning, zero downloads)  
> **Suite:** `evaluations/runners/run_phase03_repro.py` (bounded `num_predict=100–160` — intentionally NOT solved by inflating token limits!)  
> **Raw Results:** `evaluations/results/phase03_before.json`, `evaluations/results/phase03_after.json`

---

## 1. Files Created / Modified

| File | Change | Purpose |
|---|---|---|
| **[`continuation.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/continuation.py)** *(new)* | Per-session `ContinuationState` dataclass (`original_request`, `active_doc_id`, `previous_answer`, `requested_language`, `retrieved_evidence`, `completed_numbers`, `completed_paragraphs`, `target_total`, `truncation_reason`, `continuation_count`, `MAX_CONTINUATIONS=4`). | Zero global mutable state (prevents cross-session leakage), never embeds bare `"continue"`, deduplicates repeated numbered items/paragraphs, preserves language, stops gracefully when complete or bounded. |
| **[`rag.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/rag.py)** *(modified)* | Added optional `state: ContinuationState \| None = None` to both `chat_general()` and `ask_book()`. | Reuses cached `retrieved_evidence` on bare `"continue"`, resets on topic change or doc change, applies `deduplicate_continuation()`, preserves `requested_language`. |
| **[`app.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/app.py)** *(modified)* | Created `st.session_state["cont_state"] = ContinuationState()`; passes it to `chat_general`/`ask_book`; resets on PDF upload, `Remove PDF`, and `Clear chat`. | Per-browser-session isolation in Streamlit. |
| **[`main.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/main.py)** *(modified)* | Added `read_user_input()` (`"""..."""` multiline blocks), per-session `ContinuationState`, `/clear` reset, and streaming `done_reason == "length"` truncation notice. | Fixes terminal multiline paste & incomplete streaming UX. |

---

## 2. Measured BEFORE vs. AFTER Results

| Scenario / Metric | BEFORE (Stateless) | AFTER (`continuation.py`) | Delta |
|---|---|---|---|
| **S1 — 10-item list + 3 `"continue"` (completed 1–10)** | `true` (`1..10`) | **`true` (`1..10`)** | Kept |
| **S1 — Duplicate numbered items** | **`30` duplicates!!** | **`0` duplicates** | **`-100%`** |
| **S1 — Source drift turns** | **`3 / 3` drifted** | **`0 / 3` drifted** | **`-100%`** |
| **S1 — Total latency (4 turns)** | `26.05 s` | **`4.19 s`** | **`6.2× faster`** |
| **S2 — Book analysis source drift** | `true` (`doc_temporal_bio p1 → p2`) | **`false` (`reused_evidence: true`)** | **FIXED** |
| **S3 — Hinglish continuation** | `T1: Hinglish → T2: English` (`lang_preserved: false`) | **State kept `hinglish`; model emitted garbled Devanagari on both turns** | **State fixed; 1.7B Roman-Hinglish still broken!** |
| **S4 — Topic change reset** | `true` | **`true` (`did_not_reuse_old_hits: true`)** | **PASS** |
| **S5 — Document replacement reset** | `true` *(re-ran doc B on `"continue"`)* | **`true` (clean reset: `"no unfinished response to continue"`)** | **PASS** |
| **S6 — Completed answer + `"continue"`** | **`false`** (`2.49 s` wasted + hallucination) | **`true` (`0.0 s` graceful stop)** | **FIXED** |

### Key Measured Takeaways
- **Source Drift:** `100%` eliminated on pure continuation turns (`3/3 → 0/3`, `S2 true → false`).
- **Repetition Rate (numbered items):** `30 → 0` duplicates (`-100%`).
- **Latency on Completed/List Continuation:** Dropped dramatically (`26.05 s → 4.19 s`, and `2.49 s → 0.0 s` on already-complete `"continue"`!) because unnecessary embedding + LLM calls are skipped.
- **Cross-Session Safety:** No global state anywhere in `continuation.py`; Streamlit isolates per browser tab via `st.session_state["cont_state"]`; `active_doc_id` mismatch auto-resets.

---

## 3. Honest Remaining Limitation (`S3` — Roman Hinglish Quality)
- `continuation.py` **successfully preserved** `requested_language == "hinglish"` across both turns (did NOT drop back to English on bare `"continue"`).
- **However**, `qwen3:1.7b` ignored the `"Roman script only"` directive and produced **garbled Devanagari Hindi** in both turns (`"Ananya ने Shimla से Delhi की यात्रा..."` with nonsense words like `"पूर्वजनक"` / `"खिड़कई"`).
- **Verdict:** Continuation **state & language-persistence** are **SOLVED**; `qwen3:1.7b`'s **generative Hinglish fluency** is **NOT solved** (requires native Hinglish few-shot/LoRA or a stronger multilingual base model in a future phase!).

---

## 4. Next Recommended Phase (Phase 04)
- **Hybrid Retrieval (`BM25 + FAISS + RRF + Entity Boost`) + Conditional Pronoun Query Rewrite + PDF Header/Footer Cleanup + Deterministic Math/Date Tools & Negation-Diff Guard** (plus benchmarking a stronger 3B–4B local multilingual model vs `qwen3:1.7b`!).
