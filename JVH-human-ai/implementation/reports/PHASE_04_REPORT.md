# Phase 04 Report — Strict RAG Grounding, Citation Reliability & Bounded Corrective Generation

**Date:** `2026-12-30`  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(awaiting independent review)***  
**Git Commit:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`, repo root `/home/jitendra-rewar/Desktop/LLM/JVH-human_ai`)  
**Baseline Source Fingerprint (Phase 03.1):** `2c2dae5cbc8f3646`  
**After Source Fingerprint (Phase 04):** `a8cca2ef4ebaa3fa`  
**Model:** `qwen3:1.7b` (digest `8f68893c685c`, quantization `Q4_K_M`, `num_ctx=4096`, `think_default=False`)  
**Phase 05 Started:** **No.** · **Models Downloaded:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Confirmed Gaps & Live Reproduction Evidence (Task 1)

All 9 historical findings were reproduced directly against the active `ConversationalPipeline` / `router` / `validators` / `rag.py` pipeline at baseline fingerprint `2c2dae5cbc8f3646`:

| # | Historical Finding | Classification | Active Location | Reproduction Evidence |
|---|---|---|---|---|
| **1** | Empty retrieval results producing unsupported answers | **`CONFIRMED`** | `jvh/pipeline.py` `_conditional_retrieve()` | `retrieve_fn` returning `[]` returned `retrieval_used=False`, skipping strict-mode abstention; LLM ran and emitted `'According to the book [Page 42], the hero flew to Mars.'` |
| **2** | Fabricated citations when there is no evidence | **`CONFIRMED`** | `jvh/validators.py` `strip_invalid_citations()`, `validate_citations()` | `strip_invalid_citations("...[Page 42]...", [])` returned string unchanged (`removed=[]`); `validate_citations(..., [])` returned `[]` |
| **3** | Strong secondary candidates rejected because `hits[0]` is weak | **`CONFIRMED`** (`IND-01`) | `jvh/pipeline.py` `_conditional_retrieve()` | `book_maybe` with `hits[0].dense_score=0.15`, `hits[1].dense_score=0.62` returned `kept=0, used=False` |
| **4** | Sparse-only candidates discarded due to absent dense scores | **`CONFIRMED`** (`IND-02`) | `jvh/pipeline.py`, `rag.py` `retrieve_top_k()` | `book_explicit` with `bm25_score=8.5, dense_score=0.10` returned `kept=0`; `rag.py` did not emit `bm25_score` |
| **5** | RRF and dense similarity scores incorrectly compared | **`CONFIRMED`** | `jvh/pipeline.py` `_dense_score()`, `rag.py` | `_dense_score()` fell back to `score` (RRF ~0.016–0.032) when `dense_score` was absent |
| **6** | Citations that exist but do not support associated claims | **`CONFIRMED`** | `jvh/pipeline.py` vs `retrieval.py` | `retrieval.validate_citations_and_claims()` existed but was never called in `jvh/pipeline.py` |
| **7** | Corrected responses bypassing complete validation | **`CONFIRMED`** (`IND-04`) | `jvh/pipeline.py` retry path | Post-retry response `'I just browsed the live internet and Pierre flew to Mars [Page 999].'` skipped capability/safety/claim revalidation |
| **8** | Document-switching evidence leakage | **`PARTIAL`** (`IND-08`) | `jvh/pipeline.py` `_conditional_retrieve()` | `app.py` chat-bar switch cleared messages in P02, but `pipeline.py` accepted `doc_id='doc_A'` hits during `doc_B` requests (`kept=1`) |
| **9** | Unnecessary book references in ordinary conversations | **`PARTIAL`** | `jvh/router.py` `_ACK_RE` | `'Hi'`, `'Hello!'`, `'Explain Python recursion'` routed to `none`, but `'Thanks, got it'` after a book turn fell through to `book_discuss` / `book_maybe` |

**Bonus Defect Found During Trace:** `jvh/evaluation/runner.py:237` attempted to import non-existent `_rag.retrieve_chunks` and `_rag.answer_metadata_query` inside a bare `except Exception: pass` (silently falling back to `pipe._default_retrieve`). Fixed to `_rag.retrieve_top_k` and `_rag.answer_book_metadata`.

---

## 2. Research Summary (Task 2 — Lightweight CPU/1.7B Suitability)

| Technique | Core Mechanism | Applicable JVH Gap | Cost / Complexity | License / Notes | Decision for `qwen3:1.7b` (CPU) |
|---|---|---|---|---|---|
| **Corrective RAG (CRAG)** | Evaluate retrieved evidence quality before generation; trigger abstention/refinement when weak | Empty/weak retrieval (`#1, #3, #4`) | 0 extra LLM calls (deterministic gating) | Apache-2.0 pattern | **ADOPTED (deterministic gate)** |
| **Adaptive RAG** | Route query to `no-retrieval` vs `retrieval` by query need | Ordinary chat leaking book refs (`#9`) | 0 extra LLM calls | Research pattern | **ADOPTED (existing router + compound ack fix)** |
| **Reciprocal Rank Fusion (RRF)** | Fuse dense + BM25 rankings using `1/(k+rank)` | Hybrid ranking (`#4, #5`) | <1 ms CPU | Public IR formula | **ADOPTED (ranking ONLY, never thresholded as cosine)** |
| **ALCE Citation Evaluation** | Separate citation existence from claim-to-source entailment | Valid page, unsupported claim (`#6`) | <1 ms CPU lexical/numeric/quote check | MIT pattern | **ADOPTED (lexical/numeric/quote signal; honest `UNVERIFIABLE`)** |
| **Chain-of-Verification (CoVe) / Self-RAG** | Extra model calls for verification / critique tokens | Unsupported claims | +1–3 LLM calls (+5–15 s/turn on CPU) | Research pattern | **DEFERRED (too expensive on 1.7B CPU; bounded 1-retry only on failure)** |
| **FActScore / RAGAS** | Atomic claim decomposition & LLM-as-judge faithfulness | Semantic claim entailment | High (needs strong judge model or NLI weights) | Apache-2.0 / MIT | **DEFERRED (no extra model downloads allowed; tracked honestly)** |
| **Evidence-Based Abstention** | Explicit `insufficient` state before generation + safe fallback | Empty retrieval, post-retry failure (`#1, #7`) | 0 extra LLM calls (actually saves calls!) | Core reliability pattern | **ADOPTED** |

---

## 3. Experimental Alternatives & Results (Tasks 3 & 4)

### Deterministic Grounding Suite (`n=10`, immutable raw artifacts)

| Experiment | Description | Artifact | Pass Rate |
|---|---|---|---:|
| **A (Baseline)** | Pre-Phase-04 verified code (`2c2dae5cbc8f3646`) | `eval/results/phase04/exp_a_baseline_deterministic.json` | **`1/10 (10.0%)`** |
| **C (Winner: B+C)** | Separate dense/BM25/RRF semantics + per-candidate gating + `doc_id` scope + empty-evidence abstention + claim/quote verification + conflict detection + XML escaping + complete post-retry revalidation | `eval/results/phase04/exp_c_after_deterministic.json` | **`10/10 (100.0%)`** |

### Controlled Live-Model Comparison (`dev_v1`, `n=64`, `qwen3:1.7b`, digest `8f68893c685c`, `Q4_K_M`, `seed=42`, `num_predict=256`, `temp=0.2`)

- Compatibility check: **`comparable=true` (`CONTROLLED_COMPARISON`, `incompatibilities=[]`)**
- Comparison artifact: `eval/results/phase04/comparison_phase03_1_vs_phase04_dev_v1.json`

| Metric | Phase 03.1 Baseline (A) | Phase 04 (C) | Delta |
|---|---:|---:|---:|
| **Objective Pass (`dev_v1`)** | `53/64 (82.8%)` | `53/64 (82.8%)` | `0.0 pp` |
| **Legacy Keyword Pass** | `57/64 (89.1%)` | `57/64 (89.1%)` | `0.0 pp` |
| **RAG-Applicable Subset** | `9/11 (81.8%)` | `9/11 (81.8%)` | `0.0 pp` |
| **Non-RAG Subset** | `44/53 (83.0%)` | `44/53 (83.0%)` | `0.0 pp` |
| **Total Inference Calls** | `60` | `60` | `0` |
| **Avg Latency (overall)** | `4999.2 ms` | `3758.4 ms` | **`-1240.8 ms (-24.8%)`** |
| **Avg Latency (RAG subset)** | `14135.6 ms` | `9331.0 ms` | **`-4804.6 ms (-34.0%)`** |
| **Avg Throughput** | `23.06 tok/s` | `26.04 tok/s` | `+2.98 tok/s` |
| **Peak RSS** | `1345.1 MB` | `1347.65 MB` | `+2.55 MB` |

**Why Experiment C won:** Zero additional model downloads, zero extra inference calls on ordinary conversation or clean grounded turns, negligible memory overhead (`+2.55 MB`), **10/10** deterministic grounding reliability (up from **1/10**), and **0 regressions** across all 7 live `dev_v1` domains.

---

## 4. Changed Files & Feature ID Mapping

| File | Summary of Scoped Change | Linked IDs |
|---|---|---|
| `jvh/config.py` | Added `RAG_BM25_MIN_SCORE=3.0`, `RAG_BM25_STRONG_SCORE=5.0`, `MAX_GROUNDING_RETRIES=1` | `IND-02`, `FEAT-105` |
| `jvh/contracts.py` | Added `retrieval_attempted`, `evidence_status`, `claim_validations`, `verification_summary` to `EvidenceProvenance` | `GAP-D4-002`, `FEAT-099` |
| `rag.py` | Exposed distinct `rrf_score`, `dense_score` (`None` if absent), `bm25_score`, `has_dense`, `has_bm25`, `dense_rank`, `bm25_rank`, `retrieval_channels`, `doc_id` | `IND-02`, `FEAT-105`, `FEAT-112` |
| `jvh/router.py` | Expanded `_ACK_RE` for compound acknowledgments (`"Thanks, got it"`, `"Ok, thanks"`) | Finding #9 |
| `jvh/prompts.py` | Added `_sanitize_untrusted_excerpt()` (`</reference_excerpts>` defense), `evidence_status="insufficient"` note, and `contradictory` reporting instruction | `FEAT-101`, `FEAT-145` |
| `jvh/validators.py` | Fixed empty-`valid_pages` citation validation/stripping (`[Page/Pg/P N]`), added `classify_claim_support()` (`SUPPORTED/PARTIALLY_SUPPORTED/UNSUPPORTED/CONTRADICTED/UNVERIFIABLE`), exact quote verification, `detect_evidence_conflicts()`, `detect_prompt_injection_in_hits()` | `IND-04`, `FEAT-096`, `FEAT-101`, `FEAT-114`, `FEAT-115` |
| `jvh/pipeline.py` | Separate channel semantics (`_dense_score`, `_bm25_score`, `_candidate_is_relevant`), per-candidate gating, `doc_id` scope filter, strict empty-evidence abstention (0 LLM calls), cohesive `_validate_candidate_answer()` run on BOTH initial and regenerated outputs with conservative fallback | `IND-01`, `IND-02`, `IND-04`, `GAP-D4-002/003`, `FEAT-099`, `FEAT-104` |
| `jvh/evaluation/runner.py` | Fixed silent `AttributeError` (`retrieve_chunks` → `retrieve_top_k`, `answer_metadata_query` → `answer_book_metadata`) | Pipeline parity |
| `tests/test_phase04_grounding.py` | 16 focused unit & integration tests covering EN/HI/Hinglish, empty evidence, sparse-only, weak-top/strong-second, doc-switch isolation, quotes, conflicts, prompt injection, and post-retry validation | All Phase 04 acceptance gates |

---

## 5. Verification Commands & Results

- `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **PASS (exit 0)**
- `.venv/bin/python -m unittest discover -s tests -v` → **`83/83 OK`** (`3.461s`)
- `.venv/bin/python -m unittest test_profile_memory.py -v` → **`13/13 OK`** (`0.007s`)
- **Total unit tests:** **`96/96 OK`**
- `.venv/bin/python -m jvh.doctor` → **OK** (`qwen3:1.7b`, `8f68893c685c`, `Q4_K_M`, `ctx_max=40960`)
- Deterministic Phase 04 suite: **`1/10 (10.0%)` → `10/10 (100.0%)`**
- Live `dev_v1` (`task-78`, exit 0, `4m03s`): **`53/64 (82.8%)` → `53/64 (82.8%)`**, avg latency **`4999.2 ms` → `3758.4 ms`**

---

## 6. Acceptance Gates & Honest Remaining Limitations

| Acceptance Gate | Status |
|---|---|
| No fabricated citations in deterministic empty-evidence tests | **PASS** (`10/10`, 0 LLM calls in strict mode) |
| Relevant secondary candidates remain eligible | **PASS** (`test_weak_top_strong_secondary_candidate_kept`) |
| Sparse-only evidence is handled correctly | **PASS** (`test_sparse_only_exact_entity_match_kept`) |
| Unsupported document claims not presented as established facts | **PASS** (flagged, bounded 1-retry, safe fallback in strict mode) |
| Corrected responses undergo complete validation | **PASS** (`test_post_retry_complete_revalidation_and_safe_fallback`) |
| Document evidence stays within authorized scope | **PASS** (`cross_document_hit_blocked` in `_conditional_retrieve`) |
| Normal conversation remains functional | **PASS** (`44/53` non-RAG, `100%` greeting/ack/tech boundary tests) |
| Evaluations use compatible baseline and after configurations | **PASS** (`CONTROLLED_COMPARISON`, exact model digest & dataset manifest) |
| Relevant regression tests pass / no major perf regression | **PASS** (`96/96 OK`; latency improved `-24.8%`) |

### Honest Remaining Limitations (Do NOT claim hallucinations are eliminated)
1. **Semantic Verification Boundary:** Without downloading an NLI cross-encoder or calling a larger judge model, claim verification relies on lexical overlap, numeric/year checks, negation checks, and exact quote matching. Paraphrased semantic contradictions in long passages are honestly classified as `UNVERIFIABLE` or `PARTIALLY_SUPPORTED`.
2. **Cross-Book Premise Detection (`DEV-BK-02`):** When a user asks about *Raskolnikov* while *War and Peace* is active, the model abstained on missing details, but still needs explicit wrong-book premise detection (deferred to Phase 19/20 book metadata/index redesign).
3. **Human Review Pending:** Subjective naturalness (`21/64` items in `dev_v1`) remains `UNGRADED` pending human review (Phase 25).
4. **Non-RAG Failure (`DEV-MEM-02`):** Pre-existing memory-injection / Hindi script-mismatch failure on a non-book prompt remains tracked for Phase 06/10.

---

## 7. Readiness for Phase 05

Phase 04 acceptance gates are met with clean, scoped changes and full provenance artifacts under `eval/results/phase04/`. Ready for independent review before beginning **Phase 05 (Authoritative SQLite store & checkpoints)**.

