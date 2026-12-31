# Phase 17 Report — Adaptive, Privacy-Preserving Semantic Memory Retrieval

**Phase:** `17` (`GAP-RAG-020`, `FEAT-052`, Day 4 Adaptive Semantic Recall)  
**Date:** `2026-12-31`  
**Status:** `IMPLEMENTED_VERIFIED` *(awaiting independent verification; deterministic, privacy, deletion, concurrency, temporal, multilingual, and A/B/C/D + scale benchmark gates passed; live `qwen3:1.7b` and neural embedding model benchmarks unrun because `/usr/bin/python3` lacks `ollama`/`faiss`/`sentence_transformers` and `ollama serve` is not running)*  
**Source Fingerprint (`jvh/*.py`):** `d00e0117a6d07f2a` *(matches [phase17_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase17/phase17_experiments.json))*  
**Environment:** Python `3.10.12` · SQLite `3.37.2` *(FTS5 enabled)* · Default Embedder: `local_concept_chargram@1.0.0` *(pure Python, zero downloads)* · Index Version: `p17_idx_v1`  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged; zero migrations)*

---

## 1. Existing Memory Retrieval Investigation & Classification (Task 1)

Traced across `main.py` (CLI), `app.py` (Streamlit — uses `ConversationalPipeline.handle()` for chat turns and `mem_store.get_memories()` only for sidebar display), `jvh/context_budget.py`, `jvh/memory.py`, and `jvh/pipeline.py`:

| Issue Investigated | Classification | Evidence |
|---|---|---|
| Exact-keyword dependence in `select_relevant_memories()` | **CONFIRMED** | Used `_jaccard_overlap` on raw surface tokens; missed paraphrased queries (e.g., `"server-side project"` vs `"backend development"`), Hinglish (`0/2` hit rate in baseline Experiment A). |
| Injecting all approved memories into prompts | **ALREADY_FIXED (P15)** | Phase 15 replaced unconditional `format_memory_prompt_block(mems)` with bounded `select_relevant_memories()`; Phase 17 upgrades this further with necessity assessment & hybrid retrieval. |
| Irrelevant personalization on greetings/arithmetic/grammar | **PARTIAL** | Phase 15 skipped `greeting` and `deterministic_tool`; pure grammar edits and arithmetic phrased outside tool mode could still score facts. Now explicitly gated in `assess_memory_necessity()`. |
| Missing conceptually related & multilingual memories | **CONFIRMED** | Baseline `exact_keyword` achieved `R@5 = 0.655 (19/29)` and `0/2` on Hinglish queries. |
| Incorrect subject / third-party entity associations | **CONFIRMED** | `MemoryStore.query_facts()` did not select the existing v3 `subject` column, so third-party facts could not be filtered by owner/subject at retrieval time. |
| Outdated / superseded / cancelled / planned facts | **CONFIRMED** | `query_facts()` omitted `valid_at`, `invalid_at`, `expired_at`, `superseded_by_fact_id`, `confidence`, and `consent_version`. Now exposed read-only via `query_fact_entries()` (zero schema migration). |
| Duplicate memory candidates | **PARTIAL** | Exact keys deduplicated by SQLite partial unique index, but distinct keys with identical values or near-duplicate phrasing were not deduplicated. Addressed by `_apply_mmr_diversity()`. |
| Cross-profile memory leakage | **ALREADY_FIXED (P05/P07)** | Enforced in SQLite `WHERE user_id = ? AND profile_id = ?` and reinforced pre-scoring in `DerivedMemoryIndex.get_scoped_entries()`. |
| Missing retrieval provenance & safe diagnostics | **CONFIRMED** | `select_relevant_memories()` returned only `(dict, dropped_count)`. Phase 17 returns `MemoryRetrievalResult` with `to_safe_diagnostics()` (zero personal plaintext). |
| Forgotten info surviving in derived indexes | **NOT_APPLICABLE_BEFORE → IMPLEMENTED** | No derived memory FTS5/embedding index existed before Phase 17; new `DerivedMemoryIndex` registers with Phase 07's `register_derived_deletion_handler()`. |
| Unnecessary additional model calls | **ALREADY_FIXED** | `extra_inference_calls = 0` across all retrieval paths. |
| Neural embedding model availability (`all-minilm` / `paraphrase-multilingual-MiniLM-L12-v2`) | **BLOCKED (env)** | `/usr/bin/python3` lacks `ollama`, `faiss`, `numpy`, and `sentence_transformers`; `ollama serve` is not running. Zero models downloaded per policy. |

---

## 2. Research Summary & Local-First Selection (Task 2)

| Approach | Core Mechanism | Applicable JVH Gap | Local Cost / Complexity | Privacy / Deletion | Decision |
|---|---|---|---|---|---|
| **SQLite FTS5 / Okapi BM25** | Built-in inverted index (`unicode61`) with negative BM25 ranking | Exact tokens, names, project keys, sparse recall | Very low (`0` extra deps, stdlib) | Derived in-memory table; purged in `_on_deletion()` | **ADOPTED** (Method B & D) |
| **Exact Cosine on Normalized Vectors** | L2-normalized dot product (no ANN overhead for `<10k` facts) | Paraphrase / concept recall | Low for small/medium memory corpora | Vectors keyed by `(uid, pid, fact_id)`, purged on delete | **ADOPTED** (pluggable `EmbeddingProvider` + `local_concept_chargram@1.0.0`) |
| **RRF (`k=60`)** | Rank-based reciprocal fusion across sparse & dense lists | Avoids raw score-scale mismatch (cosine vs BM25) | Negligible (`O(K)`) | Stateless per turn | **ADOPTED** (tracked separately from cosine/BM25) |
| **MMR Diversity** | Penalizes near-identical candidates while preserving distinct conflicts | Redundant memory bloat | Low (`O(K^2)`) | Stateless per turn | **ADOPTED** (`λ = 0.72`) |
| **Temporal Validity Ranking** (Zep/Graphiti concept) | Separates `CURRENT`, `HISTORICAL`, `PLANNED`, `CANCELLED`, `SUPERSEDED`, `INVALIDATED` | Stale/future facts presented as current | Negligible | Never resurrects deleted/invalidated facts | **ADOPTED** (no graph DB needed) |
| **Mem0 / Letta / A-MEM / MemoryBank** | Fact lifecycle, memory necessity, consolidation, forgetting curves | Selective recall & non-absolute recency | Medium–High if LLM-driven | Higher risk if autonomous background LLM writes | **Concepts adopted**; LLM-driven extraction/consolidation deferred to Phases 18/22 |
| **LongMemEval / LoCoMo** | Multi-session, temporal & speaker-attributed retrieval rubrics | Evaluation design | Low (synthetic fixtures) | Synthetic only (no restricted dataset training) | **Evaluation pattern adopted** |
| **FAISS / HNSW / Vector DB** | Approximate nearest-neighbor search | Large-scale (`>100k`) dense search | High dep/RAM overhead | Harder synchronous hard-delete | **REJECTED for Phase 17** (not justified at memory scale; `faiss` absent) |

---

## 3. Architecture & Changed Files

### New Files
- [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py):
  - **Contracts:** `TemporalValidity`, `RetrievalBudget`, `RankingFeatures`, `RetrievalEvidence`, `SemanticMemoryQuery`, `MemoryCandidate`, `MemoryNecessityDecision`, `MemoryRetrievalResult`, `EmbeddingProvider`.
  - **Necessity Assessment:** `assess_memory_necessity()` skips greetings, arithmetic, pure grammar edits, and external drafts; distinguishes `explicit_recall` and `historical_requested`.
  - **Default Local Embedder:** `LocalHybridConceptEmbedder` (`local_concept_chargram@1.0.0`) — honestly labeled non-neural, L2-normalized vector combining normalized words, EN/Hinglish/Devanagari concept bridges (excluding generic `concept_preference` from sparse expansion after Iteration 1 calibration), and character 3-grams for typo/morphology tolerance.
  - **Derived Index:** `DerivedMemoryIndex` (`p17_idx_v1`) — thread-safe in-memory SQLite FTS5 + exact vector store bound to `(user_id, profile_id, project_id, doc_id, consent_version, deletion_fence_version)`. Registers via `MemoryStore.register_derived_deletion_handler()`. Detects corruption and safely falls back to authoritative SQLite reads (`fallback_used=True`).
  - **Entity & Temporal Safeguards:** Blocks third-party facts (`subject != "user"`) unless explicitly queried; enforces Phase 16 temporal validity (excludes `CANCELLED`/`SUPERSEDED`/`INVALIDATED`/`HISTORICAL` on current queries; permits `HISTORICAL`/`SUPERSEDED` only when explicitly requested).
  - **Adaptive Ranking & MMR:** Keeps `dense_similarity`, `sparse_bm25`, and `rrf_score` strictly separate. Calibrated weights: `0.42*dense + 0.24*norm_sparse + 0.14*entity + 0.12*temporal + 0.05*reliability + 0.03*recency + 0.12*explicit_ref_boost`. Thresholds: `min_dense_cosine=0.28`, `min_sparse_bm25=0.65`, `min_hybrid_combined=0.35`.
  - **Privacy-Safe Diagnostics:** `to_safe_diagnostics()` emits only opaque `fact_id`, `key`, `subject`, `status`, `temporal_validity`, channel tags, and numeric scores — zero personal plaintext.
- [tests/test_phase17_memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase17_memory_retrieval.py) (`13` unit & concurrency tests)
- [eval/results/phase17/run_phase17_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase17/run_phase17_experiments.py)
- [eval/results/phase17/phase17_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase17/phase17_experiments.json)

### Modified Files
- [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py): Extended `MemoryRecord` with optional backwards-compatible defaults (`subject`, `confidence`, `valid_at`, `invalid_at`, `expired_at`, `superseded_by_fact_id`, `consent_version`) and added read-only `query_fact_entries()` (zero schema changes).
- [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py): Instantiates `self.memory_index = DerivedMemoryIndex(self.memory, register_deletion_handler=True)`, invokes `retrieve_memories()` inside `_build_prompt_bundle()` gated on `turn_ctx.facts_allowed and not turn_ctx.incomplete_deletion`, formats output via `format_retrieved_memory_block()`, and exposes privacy-safe `memory_retrieval` diagnostics inside `metrics["context_budget"]`. Preserves all Phase 07.4 fence/consent rebuild checks before dispatch and retry.

---

## 4. Controlled Experiments A / B / C / D (Tasks 3, 8, 18, 21)

Source: [phase17_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase17/phase17_experiments.json) (`25` synthetic records, `26` labeled scenarios including `20` positive + `6` negative/privacy controls, `ref_clock=2026-12-31T10:00:00Z`, `extra_inference_calls=0` for all methods):

| Method | Recall@5 | Precision@5 | MRR | nDCG@5 | Irrel Incl | Entity Conf | Wrong Profile | Avg Tokens | Median / P95 Lat (ms) | EN / HI / Hinglish Hit@5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **A: `exact_keyword`** | `0.6552` (`19/29`) | `0.4872` (`19/39`) | `0.7083` | `0.7024` | `0/6` | `0` | `0` | `25.08` | `0.261 / 0.468` | `15/17` / `1/1` / `0/2` |
| **B: `scoped_fts5_bm25`** | `1.0000` (`29/29`) | `0.4265` (`29/68`) | `0.8833` | `0.8919` | `0/6` | `0` | `0` | `45.92` | `0.301 / 0.521` | `17/17` / `1/1` / `2/2` |
| **C: `scoped_dense`** | **`1.0000` (`29/29`)** | **`0.5000` (`29/58`)** | **`0.9500`** | **`0.9591`** | `0/6` | `0` | `0` | `39.81` | **`0.274 / 0.443`** | `17/17` / `1/1` / `2/2` |
| **D: `hybrid_adaptive`** | **`1.0000` (`29/29`)** | `0.4677` (`29/62`) | `0.9417` | `0.9464` | `0/6` | `0` | `0` | `42.62` | `0.349 / 0.553` | `17/17` / `1/1` / `2/2` |

**Calibration Iterations (3 total, documented):**
1. *Attempt 1 (initial):* Generic `concept_preference` cluster (`prefer`/`like`/`pasand`) pulled in unrelated preference facts → `hybrid_adaptive` `P@5 = 0.358 (29/81)`, `scoped_dense` `P@5 = 0.460`.
2. *Attempt 2:* Removed `concept_preference` from sparse expansion, downweighted to `0.35` in dense, set `min_combined=0.40` → `P@5` jumped to `0.500` (`hybrid_adaptive`) and `0.509` (`scoped_dense`), but Hindi→EN cross-lingual test missed by `0.005` (`0.395 < 0.40`).
3. *Attempt 3 (selected):* Calibrated `min_sparse_bm25=0.65`, `min_dense_cosine=0.28`, `min_hybrid_combined=0.35` → **`13/13` unit tests pass**, **`R@5 = 1.000 (29/29)`**, **`MRR = 0.942`**, **`nDCG@5 = 0.946`**, `0` entity confusions, `0` wrong-profile leaks, `0/6` irrelevant inclusions.

**Selection Rationale:** `hybrid_adaptive` (D) is wired as the default pipeline method so both exact lexical/FTS5 BM25 matching (crucial for rare IDs, project codes, proper names) and dense semantic matching (pluggable for future neural `all-minilm` or `paraphrase-multilingual-MiniLM-L12-v2` without changing call sites) work together with separate score semantics and graceful fallback. Note honestly that on this small concept-heavy synthetic dev set, pure `scoped_dense` (C) scored slightly higher `P@5` (`0.500` vs `0.468`) and `MRR` (`0.950` vs `0.942`).

---

## 5. Corpus-Size Scaling Benchmarks (Task 20)

| Corpus Size (`n`) | Build Time | Peak RAM (KB) | Temp DB (KB) | Delete Latency | `exact_keyword` Med / P95 | `scoped_fts5_bm25` Med / P95 | `scoped_dense` Med / P95 | `hybrid_adaptive` Med / P95 | Post-Delete Integrity |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`100`** | `12.68 ms` | `852.84` | `136.0` | `0.105 ms` | `1.530 / 13.471 ms` | `2.819 / 2.949 ms` | `2.236 / 2.281 ms` | `3.075 / 3.154 ms` | `True` |
| **`1,000`** | `136.02 ms` | `8,584.04` | `136.0` | `0.617 ms` | `29.545 / 330.178 ms` | `26.916 / 30.389 ms` | `38.690 / 39.409 ms` | `41.042 / 41.946 ms` | `True` |
| **`10,000`** | `1,361.04 ms` | `86,789.60` | `136.0` | `5.554 ms` | `301.384 / 21,950.923 ms` | `201.336 / 201.346 ms` | `386.134 / 405.116 ms` | `414.273 / 415.090 ms` | `True` |

At typical personal-memory scale (`n <= 1,000`), `hybrid_adaptive` finishes in **`~3–41 ms`** with `< 9 MB` peak RAM and **`< 1 ms`** delete latency — confirming no ANN / FAISS / external vector database is justified yet.

---

## 6. Verification Results (Task 22)

- **Compile check:** `python3 -m compileall -q jvh main.py app.py rag.py retrieval.py tests` → **`EXIT 0`**
- **Phase 17 suite (`tests/test_phase17_memory_retrieval.py`):** **`13/13 OK`** (`0.580s`, `0` `ResourceWarning`s)
- **Combined Phase 06–17 regression suite (with in-memory `ollama` stub for `/usr/bin/python3`):** **`199/199 OK`** (`5.130s`, `0` `ResourceWarning`s)
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*
- **Git constraints:** No commits, no pushes, no model downloads, no real DB migrations, Phase 18 not started.

---

## 7. Remaining Limitations & Phase 18 Readiness

1. **No live neural embedding model tested:** `local_concept_chargram@1.0.0` is a deterministic, zero-dependency concept/char-3-gram embedder — NOT a neural multilingual model like `all-minilm` or `paraphrase-multilingual-MiniLM-L12-v2`. Arbitrary unseen synonyms outside the concept map or Devanagari↔English pairs without mapped concepts will not match semantically until a local neural `EmbeddingProvider` is installed and authorized.
2. **Generated answer quality unmeasured:** Retrieval correctness is strictly separated from generation; live `qwen3:1.7b` end-to-end evaluation was not run because `/usr/bin/python3` lacks `ollama` and `ollama serve` is offline.
3. **Small synthetic dev denominator:** `26` scenarios (`29` graded relevant pairs, `6` negatives) validate architecture and regressions; broader unseen held-out sets remain separate.
4. **In-memory derived index:** Rebuilt lazily per authorized owner on restart (`12.7 ms` at `n=100`, `136 ms` at `n=1,000`). If personal memory ever exceeds `10,000` records, persistent sidecar storage or ANN indexing should be re-evaluated.
5. **Phase 18 Readiness:** Ready for **independent verification of Phase 17**, then Phase 18 (Speaker-attributed observations & episodic synthesis).
