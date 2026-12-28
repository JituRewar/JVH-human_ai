# PHASE 08 — Book Retrieval, Grounding & Citations Report

> **Project:** JVH Human AI  
> **Stack:** `qwen3:1.7b` (Ollama CPU) + `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dims) + FAISS `IndexFlatIP` + pure-Python Okapi BM25 + RRF  
> **Zero New Model Downloads / Zero External Infrastructure**  
> **Raw Evidence:** [phase08_summary.json](evaluations/reports/phase08_summary.json), [phase08_generation_results.jsonl](evaluations/results/phase08_generation_results.jsonl)  
> **Runner:** [run_phase08_ablation.py](evaluations/runners/run_phase08_ablation.py)

---

## 1. Files Created & Modified

| File | Change |
|---|---|
| `retrieval.py` *(new)* | Zero-dependency module: PDF cleaning (`clean_pdf_text`, `detect_repeated_lines`, soft/newline hyphen rejoin, PUA glyph removal, chapter detection, tiny-chunk merging, dialogue-continuation check), pure-Python `BM25Index`, `rrf_fuse`, `entity_boost_scores`, conditional `rewrite_query_from_history`, `expand_with_neighbors`, `check_evidence_sufficiency`, and `validate_citations_and_claims` (separates `retrieved_pages` vs `cited_pages`). |
| `rag.py` | Wired proven improvements from `retrieval.py`: PDF cleaning & chapter/tiny-chunk merge in `process_and_index_pdf()`; cached `BM25Index` + balanced `rrf_fuse(bm25_weight=0.7)` + `entity_boost_scores` in `retrieve_top_k()`; conditional query rewriting + neighbor expansion + grounding/citation validation in `ask_book()`. Existing upload & Q&A workflow preserved. |
| `evaluations/runners/run_phase08_ablation.py` *(new)* | Controlled A → B → C → D → E + Oracle ablation runner covering both `rag_dev.jsonl` and real cached books. |

---

## 2. Experiment B — Real-Book PDF Cleaning & Structure-Aware Chunking

Tested across **all 20,251 cached chunks** of both real books on disk (text-only pass: `1.36 s` total, zero re-embedding):

| Book | Metric | Exp A (Before) | Exp B (After) | Change |
|---|---|---:|---:|---|
| *The Brothers Karamazov* (1,313 pp) | Total chunks | 7,897 | 7,769 | −128 merged |
| | Planet eBook watermarks | 657 | **0** | **−100%** |
| | Running book/page headers | 652 | **0** | **−100%** |
| | Broken newline hyphens | 3,686 | **0** | **−100%** |
| | Private-use glyphs (`\uf645`/`\uf646`) | 8 | **0** | **−100%** |
| | Tiny chunks (`< 12` words) | 119 | **0** | **−100%** |
| | Chapter-tagged chunks | 108 | **7,769** | **100% coverage** |
| *War and Peace* (2,299 pp) | Total chunks | 12,354 | 12,116 | −238 merged |
| | Planet eBook watermarks | 1,150 | **1** | **−99.9%** |
| | Running book/page headers | 1,148 | **0** | **−100%** |
| | Invisible soft hyphens (`\u00ad`) | **6,783** | **0** | **−100%** |
| | Broken newline hyphens | 73 | **0** | **−100%** |
| | Tiny chunks (`< 12` words) | 210 | **0** | **−100%** |
| | Chapter-tagged chunks | 345 | **12,115** | **99.99% coverage** |

**Key discovery:** Over half of *War and Peace* (`6,783/12,354` chunks) contained invisible Unicode soft hyphens (`\u00ad`, e.g. `din\xad ners`), and nearly half of *The Brothers Karamazov* (`3,686/7,897` chunks) contained broken newline hyphens (`des-\ntitute`). Both are now fixed cleanly for newly indexed PDFs.

---

## 3. Controlled Retrieval Ablation (`rag_dev.jsonl`, 50 Cases)

| Experiment | Scored | Hit@1 | Hit@3 | Hit@5 | MRR | Entity/Coref Rank-1 (n=12) | Queries Rewritten | Avg Latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Exp A** — Baseline Dense | 48 | 91.67% | 100.0% | 100.0% | 0.9583 | 75.00% | 0 | 18.91 ms |
| **Exp B** — + Clean PDF & merge | 48 | 91.67% | 100.0% | 100.0% | 0.9583 | 75.00% | 0 | 18.46 ms |
| **Exp C** — + BM25 + RRF + Entity Boost | 48 | 93.75% | 100.0% | 100.0% | 0.9688 | 83.33% | 0 | 21.27 ms |
| **Exp D** — + Cond. Rewrite + Neighbors | 48 | **97.92%** | 100.0% | 100.0% | **0.9896** | **100.00%** | 5 | 21.42 ms |

Peak RSS after full retrieval ablation (including both real books): **1,030.2 MB** (~1.0 GiB).

---

## 4. Real-Book Retrieval Comparison (10 Verified Queries)

Tested on the existing cached indexes of *War and Peace* (12,354 chunks) and *The Brothers Karamazov* (7,897 chunks):

| Experiment | Hit@1 | Hit@3 | Hit@5 | MRR | Avg Latency |
|---|---:|---:|---:|---:|---:|
| **Exp A** — Dense FAISS | 80.0% | 90.0% | 90.0% | **0.8500** | 14.52 ms |
| **Exp C** — Hybrid (`bm25_weight=1.2`) | 80.0% | 80.0% | 90.0% | 0.8200 | 15.33 ms |

### Honest Error Analysis
- **Clear win (`WP-01`, Anna Pavlovna Scherer opening gathering):** Dense Exp A returned **page `379`** at Rank #1 (gold page `4` was Rank #2). Hybrid BM25+RRF rescued **page `4` to Rank #1**.
- **Regression with aggressive weight (`WP-03`, Napoleon cold / 26 Aug / Borodino):** Dense Exp A had gold page `1473` at Rank #1, while `bm25_weight=1.2` dropped it to Rank #5 because generic words (`cold`, `August`) overweighted noisy uncleaned chunks.
- **Decision:** In `rag.py`, adopted a **conservative `bm25_weight=0.7`** (keeping dense semantic ranking primary on long literary prose while still rescuing exact proper names). Existing cached indexes were NOT forced to re-embed.

---

## 5. Experiment E — Grounded Generation, Citation Validation & Oracle Isolation (20-Case Subset)

Strictly separates `retrieved_pages` from `cited_pages` and validates **claim-to-source support** (lexical overlap ≥ 0.25 + numeric match against *only* the page cited in that sentence):

| Mode | Fact Pass | False Refusal | Citation ID Validity | Claims Supported | Claim Support Rate | Unsupported Answer Rate | Avg Latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Exp A** — Baseline | **95.0%** | **0.0%** | 100.0% | 5 / 13 | 38.5% | 40.0% | 2.33 s |
| **Exp E** — Combined (A+B+C+D+E) | 90.0% | 5.0% | 100.0% | **13 / 19** | **68.4%** (+29.9 pp) | **25.0%** (−15.0 pp) | 2.66 s |
| **Oracle Gold** *(gold page only)* | **100.0%** | 5.0% | 100.0% | **16 / 20** | **80.0%** | **20.0%** | 1.96 s |

Peak RSS during generation eval: **970.3 MB**.

### Retrieval vs Generation Isolation
1. **Valid Citation IDs ≠ Grounded Claims:** All three modes had **`100.0%` citation ID validity**, yet Baseline Exp A only supported **`38.5%`** of its cited claims.
2. **Cross-entity leak isolated (`R-DEV-03`, `GAP-RAG-001`):**
   - `Exp_A = FAIL`, `Exp_E = FAIL`, **`Oracle_Gold = PASS`**.
   - When both *AetherLeaf* and *AetherLight* appear in the top-K context, `qwen3:1.7b` copies *AetherLeaf*'s `"2 days per week"` onto *AetherLight Studios*.
   - **Our new verifier caught it automatically (`0/1` claims supported)!**
3. **Remaining trade-off (`R-DEV-20`, `GAP-RAG-043`):** `Exp_E` omitted `[Page X]` citations (`cited_pages=[]`) while still stating both conflicting ports correctly, lowering `fact_pass` on this 20-case slice from `95% → 90%`.

---

## 6. Retained vs Pending

### Retained in `rag.py`
- Exp B PDF cleaning (`clean_pdf_text`, `detect_repeated_lines`, soft/newline hyphen rejoin, chapter tagging, tiny-chunk merging) — massive real-book noise reduction (`−99.9%` to `−100%`).
- Exp C hybrid BM25 + RRF + entity boost with conservative `bm25_weight=0.7` (`+8.33 pp` Entity Rank-1 on `rag_dev`).
- Exp D conditional query rewrite + neighbor expansion (`100.0%` Entity/Coref Rank-1, `0.9896` MRR on `rag_dev`).
- Exp E grounding & citation verifier returning `retrieved_pages`, `cited_pages`, and `grounding` metadata separately (`+29.9 pp` claim-to-source support, `−15.0 pp` unsupported answer rate).

### Known Open Limitations
- Existing cached PDFs (`war-and-peace_book.pdf`, `the-brothers-karamazov.pdf`) were **not re-embedded** to save CPU/RAM — they will get Exp B cleaning automatically only if re-indexed.
- `R-DEV-03` cross-entity generation leakage persists whenever two similarly named companies appear together in top-K context; solving this reliably requires strict entity filtering/exclusion or a stronger/fine-tuned generator.
- Whole-book global queries (2,299 pages) still require hierarchical chapter summaries (future phase).
- `claim_to_source_support` uses lightweight lexical/numeric overlap (zero extra model cost), not an NLI entailment model — human review is still recommended for subtle paraphrases.
