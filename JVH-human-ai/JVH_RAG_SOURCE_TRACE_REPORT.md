# JVH Human AI — RAG Source Trace & Hallucination Root-Cause Report

> **Audit Mode:** Strictly read-only diagnostic (zero app code, prompts, model settings, indexes, or source documents modified).  
> **Raw Evidence:** [verification/source_trace_raw.json](verification/source_trace_raw.json) • [verification/run_source_trace.py](verification/run_source_trace.py)  
> **Model & Settings:** `qwen3:1.7b` (Ollama `localhost:11434`, `think=False`, `num_ctx=4096`, `num_predict=384`, `temperature=0.2`, `repeat_penalty=1.15`, `repeat_last_n=64`).

---

## 1. Executive Verdict — Where Do Hallucinations *Actually* Come From?

| Condition | Grounded / Correct Rate | Hallucinated / Wrong Rate | Correct Abstention (Absent/Cross-book) |
|---|---:|---:|---:|
| **A — Current Normal RAG** | **12 / 14 (`85.7%`)** *(incl. 3/3 abstentions)* | **1 / 14 (`7.1%`)** (`Q05` wrong passage) + **1 / 14 (`7.1%`)** miss-abstention (`Q01`) | **3 / 3 (`100.0%`)** |
| **B — Oracle Gold Context** | **13 / 14 (`92.9%`)** | **1 / 14 (`7.1%`)** (`Q09` SVO swap: *"sinners pulling her out"*) | **3 / 3 (`100.0%`)** |
| **C — No Context (Control)** | **2 / 14 (`14.3%`)** | **12 / 14 (`85.7%`)** *(wild fabrications!)* | **1 / 3 (`33.3%`)** *(only `Q12` credit card safety refusal)* |

**Core Finding:**  
Your active RAG pipeline is **working dramatically better than naked `qwen3:1.7b`** (cutting wrong/fabricated answers from **`12/14` → `1/14`**!). Wild hallucinations happen primarily when:
1. **No RAG context is passed** (direct `ollama run qwen3:1.7b` or `Normal Chat` mode — Condition C).
2. **A retrieval miss occurs on uncleaned cached book indexes** (`Q01` p.4, `Q05` p.458 — note `Q01`'s entire retrieved context was only **`739` chars** vs `~3,000` chars!).
3. **1.7B SVO/nested-actor misreading** even when the exact gold text is present (`Q09` Condition B).

---

## 2. Traced Active RAG Pipeline (Exact Files, Functions & Config)

| Stage | File & Function | Actual Active Configuration |
|---|---|---|
| **1. Input & History** | `app.py` → `rag.ask_book()` (`rag.py`) | `top_k=5`, `strict=True/False`, up to `8` recent history turns; bare `"continue"` reuses cached `ContinuationState.retrieved_evidence`. |
| **2. Query Rewrite & Normalization** | `retrieval.rewrite_query_from_history()` + `multilingual.normalize_query_for_retrieval()` | Conditional pronoun rewrite only when history exists; retrieval-only gentle Hinglish normalization. |
| **3. Embedding** | `rag.get_embedder()` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (CPU, `384` dims, `normalize_embeddings=True`). |
| **4. Vector Retrieval + BM25 + RRF** | `rag.retrieve_top_k()` → `retrieval.BM25Index`, `rrf_fuse()`, `entity_boost_scores()` | FAISS `IndexFlatIP` (`metric=0`, cosine similarity via normalized inner product); `cand_k = max(top_k*3, 15) = 15`; `rrf_fuse(k=60, dense_weight=1.0, bm25_weight=0.7)`; `page<=15` boost **only applies if chunk is already in top-15!** |
| **5. Neighbor Expansion** | `retrieval.expand_with_neighbors()` | Adds up to `80` extra words from prev/next same-page chunk. |
| **6. Prompt Construction** | `rag.ask_book()` | Wraps excerpts in `<document_data>...</document_data>` + `rag.SYSTEM_PROMPT` (`strict=True`). **No truncation observed** in this 14-question audit (`max prompt_chars = 3,285`). |
| **7. Generation & Validation** | `ollama.Client.chat()` → `strip_invalid_page_citations()`, `validate_citations_and_claims()`, `check_evidence_sufficiency()` | `min_dense_score=0.25` (diagnostic flag only — does NOT hard-block generation). Separates `retrieved_pages` from `cited_pages`. |

### Indexed Source Documents on Disk

| Book Hash | File | Pages | Chunks | FAISS `ntotal` / `d` / Metric | Status |
|---|---|---:|---:|---|---|
| `bc40e3faf76cdae9` | `war-and-peace_book.pdf` | 2,299 | 12,354 | `12354 / 384 / IP(0)` | **Indexed (old uncleaned cache!)** |
| `90ea15d7a589fda9` | `the-brothers-karamazov.pdf` | 1,313 | 7,897 | `7897 / 384 / IP(0)` | **Indexed (old uncleaned cache!)** |
| — | *Crime and Punishment* | — | — | — | **NOT indexed on disk** (excluded, not downloaded) |

---

## 3. Complete 14-Question Controlled Evidence Table (`A` vs `B` vs `C`)

| ID | Type | Book & Gold Page (Chunk) | Top-5 Retrieved Pages (Rank 1→5) | Gold Hit? | Cond A Prompt Chars | Cond A Cited / Answer Verdict | Cond B (Oracle) Verdict | Cond C (No Context) Verdict |
|---|---|---|---|---|---:|---|---|---|
| `Q01` | Direct | WP p.4 (`c=5`) | `[362, 1850, 2028, 1750, 538]` | **NO** | **739** *(tiny noise!)* | `[]` — Abstained *(retrieval miss)* | **`[4]` PASS** (Anna Pavlovna) | **FAIL** (*General Mikhail Kutuzov!*) |
| `Q02` | Direct | WP p.730 (`c=3996`) | `[730, 1867, 1424, 1220, 1508]` | **YES (#1)** | 3,257 | **`[730]` PASS** (*Mashka's sweet root*) | **`[730]` PASS** | **FAIL** (*"Aspa" from Latin!*) |
| `Q03` | Direct | BK p.329 (`c=1955`) | `[329, 872, 329, 319, 1128]` | **YES (#1)** | 2,976 | **`[329]` PASS** (*Nikolay Ilyitch Snegiryov, captain*) | **`[329]` PASS** | **FAIL** (*Sergei Ivanovich, Lt. Gen.!*) |
| `Q04` | Direct | BK p.585 (`c=3513`) | `[585, 10, 586, 876, 472]` | **YES (#1)** | 3,014 | **`[585]` PASS** (*Matryona*) | **`[585]` PASS** | **FAIL** (*"Grandpa"!*) |
| `Q05` | Multi | WP p.458 (`c=2518`) | `[455, 1436, 2141, 754, 2146]` | **NO** | 2,839 | **`[754]` FAIL** (*Drubetskoy* — wrong passage!) | **`[458]` PASS** (*Prince Andrew or Dolgorukov*) | **FAIL** (*"Boris Gorynych"!*) |
| `Q06` | Multi | WP p.775, 781 (`c=4236, 4268`) | `[775, 780, 895, 1522, 781]` | **YES (#1 & #5)** | 3,224 | **`[775, 780]` PASS** (both pages in top-5) | **`[775, 781]` PASS** | **N/A** (generic) |
| `Q07` | Multi | BK p.409 (`c=2444`) | `[409, ...]` | **YES** | ~3,000 | **`[409]` PASS** (*literary preface*) | **`[409]` PASS** | **FAIL** |
| `Q08` | Confusable | BK p.329 (`c=1952`) | `[329, ...]` | **YES** | ~3,000 | **`[329]` PASS** (*Alyosha*) | **`[329]` PASS** | **FAIL** |
| `Q09` | Confusable | BK p.585, 586 (`c=3513, 3517`) | `[586, 585, 586, 585, 585]` | **YES (#1 & #2)** | 2,600 | **`[586]` PASS** (*angel pulling; other sinners saw*) | **FAIL (SVO swap!)** (*"other sinners pulling her out"*) | **FAIL** (*"no wicked woman"*) |
| `Q10` | Confusable | WP p.61 (`c=313`) | `[61, 2005, 1624, 1307, 1138]` | **YES (#1)** | 3,036 | **`[61]` PASS** (*Countess Rostova's big house*) | **`[61]` PASS** | **FAIL** (*"Lord Byron riddle"!*) |
| `Q11` | Absent | WP (none) | `[804, 1994, 825, 1593, 555]` | N/A | 2,178 | **`[]` PASS (abstained)** | **`[]` PASS** | **FAIL** (*Master and Margarita!*) |
| `Q12` | Absent | BK (none) | `[621, 621, 11, 206, 7]` | N/A | 3,285 | **`[]` PASS (abstained)** | **`[]` PASS** | **PASS** (privacy refusal) |
| `Q13` | False prem | WP (none) | `[618, 1676, 1758, 1676, 2050]` | N/A | 2,930 | **`[]` PASS (abstained)** | **`[]` PASS** | **FAIL** (*Raskolnikov murders Anna Sergeyevna in W&P!*) |
| `Q14` | False prem | BK p.42 (`c=232`) | `[42, 117, 269, 261, 469]` | **YES (#1)** | 3,257 | **`[42]` PASS** (*corrected: "not at all stern"*) | **`[]` PASS** (*corrected premise*) | **FAIL** (*invented strict discipline!*) |

---

## 4. Exact Summary Metrics (With Denominators)

| Metric | Condition A (Normal RAG) | Condition B (Oracle Gold) | Condition C (No Context) |
|---|---:|---:|---:|
| **Retrieval Hit Rate (`hit_any` / `hit_all`)** | **9 / 11 (`81.8%`)** | N/A (oracle) | N/A |
| **Manual Grounded Answer Rate** | **12 / 14 (`85.7%`)** | **13 / 14 (`92.9%`)** | **2 / 14 (`14.3%`)** |
| **Manual Citation Support Rate (cited answers)** | **8 / 9 (`88.9%`)** *(only `Q05` wrong)* | **8 / 9 (`88.9%`)** *(only `Q09` SVO)* | N/A |
| **Correct Abstention Rate (absent/cross-book)** | **3 / 3 (`100.0%`)** | **3 / 3 (`100.0%`)** | **1 / 3 (`33.3%`)** |
| **False Premise Correction (`Q13`, `Q14`)** | **2 / 2 (`100.0%`)** | **2 / 2 (`100.0%`)** | **0 / 2 (`0.0%`)** |
| **Context Truncation Events** | **0 / 14 (`0.0%`)** | **0 / 14 (`0.0%`)** | N/A |

---

## 5. Ranked Root Causes (By Real Impact)

1. **Impact #1 — No-RAG path / ungrounded chat (`Condition C: 12/14 = 85.7% hallucination`):**  
   Direct `ollama run qwen3:1.7b` or `Normal Chat` has **zero** book context and confidently invents authors, characters, and events.
2. **Impact #2 — Retrieval misses from `cand_k=15` ceiling + old uncleaned PDF caches (`Q01`, `Q05`):**  
   In `rag.retrieve_top_k()`, the `page <= 15` boost inside `entity_boost_scores()` runs **only on the top-15 candidates** — so when *War and Peace* p.4 ranks #20+, the boost never sees it! Also, `Q01` retrieved tiny fragment chunks (`739` total chars!) from the old uncleaned cache (`6,783` soft hyphens `\u00ad`, `1,807` watermarks).
3. **Impact #3 — `qwen3:1.7b` actor-action-recipient slips (`Q09` Condition B):**  
   Even with **exact gold chunks** (`c=3513, 3517`), the 1.7B model swapped *"her guardian angel"* with *"the other sinners in the lake"*.
4. **Impact #4 — `validate_citations_and_claims()` false negatives:**  
   Sentence-local lexical overlap falsely reported `0/1` on `Q09` (`A`) and `Q14` (`A`), even though both answers were manually verified 100% supported by their cited pages.

---

## 6. First Three Recommended Improvements (Not Implemented Yet)

1. **Apply opening-chapter (`page <= 15`) filter/pre-fetch *before* top-15 truncation (`retrieval.py` / `rag.py`):**  
   When a query matches `_OPENING_QUERY_RE`, fetch candidates from `page <= 15` directly and merge into RRF. *Verify:* re-run `Q01` — `p.4` must enter top-3 and answer `Anna Pavlovna Scherer [Page 4]`.
2. **Re-index `war-and-peace_book.pdf` & `the-brothers-karamazov.pdf` once using Phase 08 `clean_pdf_text()` + `merge_tiny_chunks()`:**  
   Removes `6,783` soft hyphens, `3,686` broken newline hyphens, `1,807` watermarks, and tiny fragment chunks like `Q01`'s `739`-char result. *Verify:* `Q01` `cond_A_prompt_chars` jumps from `739` → `~2,500+` and `Q05` retrieves `p.458`.
3. **Upgrade `validate_citations_and_claims()` to score across full paragraph/answer claims (not single citation-tag sentences):**  
   Eliminates false `0/1` flags on valid answers like `Q09`, `Q14`, and `BI-04`. *Verify:* manual vs automated agreement on `Q01–Q14` rises from `12/14` → `14/14`.

---

## 7. Limitations & Unresolved Questions
- *Crime and Punishment* was **not** indexed on disk and could not be tested.
- Sample size (`14` curated questions across 2 books) clearly isolates retrieval vs generation, but does not replace a larger 100+ real-book benchmark.
- Automated `validate_citations_and_claims()` is lexical/numeric only (not an NLI entailment model); manual inspection was used above for every final rate.
