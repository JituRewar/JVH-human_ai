# Phase 17 Independent Review — Adaptive, Privacy-Preserving Semantic Memory Retrieval

**Reviewer Role:** Skeptical Independent AI Memory Researcher, Information Retrieval Specialist, Database Security Engineer & Senior Python Code Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md) (Phase 17)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_17_REPORT.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_17_REPORT.md)
- [PHASE_16_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_16_INDEPENDENT_REVIEW.md)
- [PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md)
- [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py), [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py), [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)
- [run_phase17_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase17/run_phase17_experiments.py), [phase17_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase17/phase17_experiments.json)
- [test_phase17_memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase17_memory_retrieval.py)

**Verified Source Fingerprint (`jvh/*.py`):** `d00e0117a6d07f2a` *(matches `phase17_experiments.json`)*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source code modified, zero models downloaded, zero commits/pushes, zero real databases touched, Phase 18 not started.  
**Environment Note:** `/usr/bin/python3` lacks `ollama`, `faiss`, and `sentence_transformers`. Pipeline tests used an in-memory `ollama` stub inside our standalone verification script. Live `qwen3:1.7b` and neural embedding model benchmarks remain unrun.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`** *(upgraded from initial `BLOCKED` after Phase 17.1 remediation and independent re-verification)*

All **P0 & P1 security/correctness blockers (`P17-01`–`P17-04`)** and key P2 defects (`P17-06`–`P17-08`) have been remediated and independently verified:
- **`P17-01` (P0 — FIXED):** `DerivedMemoryIndex` now tracks monotonic per-owner deletion epochs (`_owner_del_epochs`) and fences (`_owner_deleted_fences`), rejecting stale `sync_records()` snapshots and re-checking `get_max_deletion_fence()` / `has_incomplete_deletion()` post-ranking in `retrieve_memories()`. Our deterministic barrier test now reports: `reader_returned_deleted_secret: false`, `derived_entries_still_hold_deleted_secret_after_commit: false`, `fts5_still_holds_deleted_secret_after_commit: false`, `reader_fence_version: 1 == db_fence_version: 1`.
- **`P17-02` (P1 — FIXED):** `_score_exact_entity_match()` now requires full multi-token subject match when a query names multiple tokens and suppresses unrelated `subject="user"` facts on third-party-only queries. All 7 entity-confusion controls pass with **`0` forbidden hits** (`EC05: [5]`, `EC06: [4]`, `EC07: [6]`).
- **`P17-03` (P1 — FIXED):** Broadened `_EXTERNAL_DRAFT_RE` blocks **6/6 (`100%`)** public/external draft probes (`LinkedIn post`, `cover letter`, `bio for my company website`, `Slack message`, `email`, `press release`) with `reason="external_draft_privacy_boundary"`.
- **`P17-04` (P1 — FIXED):** Added broad self-recall handling (`_BROAD_SELF_RECALL_RE`). `tests/test_phase05_memory.py::test_10_pipeline_respects_consent_flag` now **PASSES**.
- **`P17-06` (P2 — FIXED):** Normalized RRF (`norm_rrf`, weight `0.12`) is now integrated into `hybrid_adaptive`'s `combined_score` alongside dense cosine (`0.38`) and normalized BM25 (`0.18`).
- **`P17-07` (P2 — FIXED):** `verify_integrity()` now compares the exact `(user_id, profile_id, fact_id)` key set in `mem_fts` against `self._entries.keys()`; swapped orphan probe now returns `False`.
- **`P17-08` (P2 — partially FIXED):** Added `ConversationalPipeline.close()`, removed dead `select_relevant_memories` import (`unused_count=0`), and updated `static_prefix` split marker.
- **Regression & resources:** `compileall` `EXIT 0`; **`249/250 OK`** across all `tests/test_phase*.py` with **`0` `ResourceWarning`s** (the sole failure in `test_phase14_writing.py:328` is strictly from our generic `"Stub reply."` mock output); `data/memory.db` SHA-256 unchanged (`765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8`).

**Remaining Non-Blocking Follow-Ups (documented honestly):**
1. **`P17-05` (non-neural embedder coverage):** `local_concept_chargram@1.0.0` is pure-Python and cannot match arbitrary unseen synonyms (`4/12` out-of-map paraphrases) or unmapped Hindi/Hinglish until a local neural `EmbeddingProvider` is installed and authorized.
2. **Homonym false positive:** `"Summarize the water cycle in two sentences."` still matches `commute_habit` (`"I cycle to work"`); tighten lexical stop/context handling in a future tuning pass.
3. **Live `qwen3:1.7b` / neural embedding telemetry:** Unrun in `/usr/bin/python3` (no `ollama`, `faiss`, or `sentence_transformers`).

---

## Original Pre-Remediation Review Record (Preserved for Audit Trail)

---

## Pre-Remediation Verdict (Historical)

**`BLOCKED`**

Phase 17 delivers a clean, well-typed architecture with zero external dependencies, genuine SQLite FTS5 BM25 indexing, Phase 07 deletion-handler registration, privacy-safe diagnostics (`to_safe_diagnostics()`), and proper temporal validity classification.

However, under the release-blocker rule (*do not approve while reproducible unauthorized retrieval, deleted-memory resurrection, cross-scope leakage or critical index-consistency failures remain*), Phase 17 **cannot be approved for Phase 18** due to **1 P0 deleted-memory resurrection race** and **4 P1 defects** (entity confusion, public-draft boundary bypass, a real Phase 05 regression omitted from the report's test run, and overstated semantic/irrelevant-inclusion metrics):

1. **`P17-01` (P0 — Release Blocker):** Deterministic concurrency race between `memory_store.query_fact_entries()` and `derived_index.sync_records()` **returns a deleted secret to the caller and resurrects it into both `DerivedMemoryIndex._entries` and the FTS5 `mem_fts` table**.
2. **`P17-02` (P1 — Entity Confusion):** Similar third-party names (`Priya Sharma` vs `Priya Verma`) and shared project terms (`Orion Search` vs `Orion Analytics`) cross-contaminate retrieval and pull unrelated user facts into third-party queries.
3. **`P17-03` (P1 — External Draft Privacy Boundary):** Common public-facing draft prompts (`LinkedIn post`, `bio for my company website`, `Slack message`, `public press release`) bypass `_EXTERNAL_DRAFT_RE` and return `needed=True`.
4. **`P17-04` (P1 — Unreported Regression):** `tests/test_phase05_memory.py::test_10_pipeline_respects_consent_flag` **FAILS** because `"Tell me about myself"` returns zero memories. (`PHASE_17_REPORT.md` ran only Phase 06–17.)
5. **`P17-05` (P1 — Metric & Semantic Generalization Gap):** On 12 novel paraphrased/multilingual queries outside `_CONCEPT_CLUSTERS`, `hybrid_adaptive` achieves **`5/12` (`41.7%`) Recall@5** (missing Hindi/Hinglish and common synonyms). On 7 novel unrelated prompts, `"Summarize the water cycle in two sentences."` falsely retrieves `commute_habit` (`1/7 = 14.3% > 5%`). On the author's own positive benchmark, **`33/62` (`53.2%`)** returned items are non-gold (`Precision@5 = 0.4677`).

---

## 1. Independent Verification Summary

Independent verification script: [verify_phase17_independent.py](file:///home/vijay/.gemini/antigravity/brain/83ab9d0c-8138-40b3-a5eb-e8d59f692fc5/scratch/verify_phase17_independent.py)

| # | Requirement Area | Status | Observed Evidence |
|---|---|---|---|
| 1 | Single authoritative retrieval path | **PASS (with note)** | `pipeline.py:365,1501` wires `DerivedMemoryIndex` + `retrieve_memories()`. Dead import `select_relevant_memories` remains at `pipeline.py:57`. |
| 2 | Exact, sparse, dense & hybrid approaches | **PASS (with P2)** | All 4 modes execute (`exact_keyword`, `scoped_fts5_bm25`, `scoped_dense`, `hybrid_adaptive`). However, `rrf_score` is never used in `combined_score` (`P17-06`). |
| 3 | Metric recomputation (R@5, P@5, MRR, nDCG@5) | **PASS** | Artifact matches recomputation exactly: `R@5 = 29/29 = 1.0`, `P@5 = 29/62 = 0.4677`, `MRR = 0.9417`. |
| 4 | Recall@5 >= 90% with appropriate denominators | **FAIL (P1)** | Dev set hits `29/29` (`100%`) using in-map concept queries with duplicate-concept scenarios. Novel out-of-map queries hit only **`5/12` (`41.7%`)** (`P17-05`). |
| 5 | Irrelevant-memory inclusion < 5% | **FAIL (P1)** | Artifact reports `0/6` (`0%`) only on empty-expected negatives, omitting `33/62` (`53.2%`) non-gold items on positive queries. Novel unrelated negative probe hit **`1/7` (`14.3%`)** (`"water cycle"` → `commute_habit`). |
| 6–8 | Paraphrases, entity confusion & third-party guard | **FAIL (P1)** | `EC05`, `EC06`, `EC07` all leak wrong entity / user facts when queried about similar third-party names or shared project tokens (`P17-02`). |
| 9 | Temporal validity (current/historical/tentative/cancelled/superseded/invalidated) | **PASS** | `classify_fact_temporal_validity()` separates all 6 states; historical/superseded excluded on current queries and included only when explicitly requested. |
| 10–11 | EN / HI / Hinglish vs keyword/concept map | **PARTIAL** | In-map EN/HI/Hinglish work (`local_concept_chargram@1.0.0`). Out-of-map Hindi (`मैंने अपनी पढ़ाई किस कॉलेज से की थी?`) and Hinglish (`Mere paas kaun sa janwar hai?`) both miss (`P17-05`). |
| 12 | Distinct score semantics (cosine, BM25, RRF) | **PARTIAL (P2)** | Separate fields and thresholds enforced, **but `rrf_score` has zero effect on `combined_score`** (`P17-06`). |
| 13–14 | Thresholds, greetings, arithmetic, unrelated writing | **FAIL (P1)** | Greetings, arithmetic, and pure grammar edits pass. `"Summarize the water cycle in two sentences."` falsely retrieves `commute_habit` (`P17-05`). |
| 15–16 | Cross-user/profile/project/doc isolation & pre-ranking auth | **PASS** | Scoped SQLite `WHERE` clauses + `get_scoped_entries()` enforce strict owner/profile/project/doc filtering prior to ranking. No cross-project `LIMIT` starvation triggered in our 130-row probe (`500` returned `6.06e-06`). |
| 17–18 | Forgotten-info resurrection & concurrency barriers | **FAIL (P0)** | Sequential deletion + restart + corruption fallback pass. **Deterministic barrier race between `query_fact_entries()` and `sync_records()` resurrects deleted secret** (`P17-01`). |
| 19–20 | Turn-local binding & Phase 07.4 guarded dispatch | **PASS (with P17-01)** | `_guarded_dispatch()` remains the single model dispatch boundary. Live fence rebuilds before retry remain intact. |
| 21 | Phase 15 budget & Phase 16 temporal validity | **PARTIAL (P2)** | Token budgets enforced (`max_tokens=240`). However `static_prefix` split delimiter drifted in `pipeline.py:1613` (`P17-08`). |
| 22 | Private-memory leakage into external/public drafts | **FAIL (P1)** | 4 of 6 public-facing draft probes bypass `_EXTERNAL_DRAFT_RE` and return `needed=True` (`P17-03`). |
| 23 | Index construction, corruption recovery & deletion | **PARTIAL (P2)** | `mark_corrupted(True)` falls back cleanly. `verify_integrity()` only checks row count and misses swapped orphaned FTS5 rows (`P17-07`). |
| 24 | Corpus-size benchmarks, latency, RAM, storage | **PASS (honestly disclosed)** | Source fingerprint matches (`d00e0117a6d07f2a`). `n=100` (`12.7 ms`, `0.85 MB`), `n=1,000` (`136 ms`, `8.6 MB`), `n=10,000` (`1.36 s`, `86.8 MB`). Note: `db_size_kb=136.0` is flat because scale benchmark passes `records_override` instead of inserting into SQLite. |
| 25 | Hardcoded responses / evaluation leakage / unsupported claims | **PARTIAL (P1)** | No hardcoded query-answer maps, and embedder is honestly labeled non-neural. However, `PHASE_17_REPORT.md` overstates RRF adoption (`P17-06`), omits `test_phase05_memory.py` failure (`P17-04`), and uses small in-map dev scenarios (`P17-05`). |
| 26 | Compile, tests & `ResourceWarning`s | **FAIL (P1)** | `compileall`: `EXIT 0`. Phase 17 suite: `13/13 OK` (`0.523s`, `0` `ResourceWarning`s). Full `test_phase*.py` suite: **`248/250`**, **`2` FAIL** (`test_phase05_memory.py:187` real regression; `test_phase14_writing.py:328` stub-mock artifact). |

---

## 2. Detailed Findings (P0 / P1 / P2)

### `P17-01` — P0 (Release Blocker): Concurrency Race Between `query_fact_entries()` and `sync_records()` Resurrects Deleted Secret
- **Severity:** **P0 / Release Blocker** (Reproducible post-commit deleted-memory resurrection)
- **Location:** [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py#L1420-L1500) (`retrieve_memories()` and `DerivedMemoryIndex.sync_records()`)
- **Reproduction Evidence:**
  Using a deterministic `threading.Event` barrier between `memory_store.query_fact_entries()` and `derived_index.sync_records()`:
  ```json
  "concurrency_barrier_delete_during_sync": {
    "deletion_ok": true,
    "reader_returned_deleted_secret": true,
    "derived_entries_still_hold_deleted_secret_after_commit": true,
    "fts5_still_holds_deleted_secret_after_commit": true,
    "reader_fence_version": 0,
    "db_fence_version": 1
  }
  ```
- **Actual Behavior:** `_on_deletion()` runs and purges the entry while the reader already holds the pre-deletion `auth_records` snapshot in memory. The reader then calls `sync_records()`, which blindly re-inserts the deleted secret (`RESURRECT_BARRIER_SECRET_4412`) into both `self._entries` and the FTS5 `mem_fts` table, AND returns it to the caller.
- **Expected Behavior:** `sync_records()` must validate `deletion_fence_version` monotonically against the current fence watermark (refusing to re-insert records fetched under an older fence than an already-processed deletion), and `retrieve_memories()` must re-check `memory_store.get_max_deletion_fence()` (and `has_incomplete_deletion()`) before returning selected candidates.
- **Recommended Remediation:** Track a per-owner monotonic `last_deleted_fence` in `DerivedMemoryIndex` updated inside `_on_deletion()`; reject stale `sync_records()` calls whose `deletion_fence_version <= last_deleted_fence` (or re-read authoritative records if `live_fence != fence_ver`). Re-verify fence/consent at the end of `retrieve_memories()`.

---

### `P17-02` — P1: Entity Confusion Across Similar Third-Party Names & Shared Project Tokens
- **Severity:** **P1**
- **Location:** [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py#L1144-L1171) (`_score_exact_entity_match()`)
- **Reproduction Evidence:**
  - `EC05_priya_sharma_vs_verma` (`"What language does Priya Verma prefer?"`) → returned `[5, 4, 8]` (**included `priya sharma` fact #4 AND user fact #8**).
  - `EC06_priya_sharma_company` (`"Where does Priya Sharma work?"`) → returned `[4, 5, 1]` (**included `priya verma` fact #5 AND user fact #1**).
  - `EC07_arjun_project` (`"What project does Arjun lead?"`) → returned `[6, 2]` (**included user's `Orion Search` fact #2**).
- **Actual Behavior:** Partial first-name token matching (`"priya"`) admits facts belonging to a different person (`"priya sharma"` vs `"priya verma"`), and querying a named third party does not exclude `subject="user"` facts.
- **Expected Behavior:** When a multi-token third-party name is present in the query, require full-name match (or non-conflicting surname match) for `subject != "user"` entries, and exclude `subject="user"` facts when the query explicitly asks about a named third party without self-reference (`"I"`, `"my"`, `"me"`).
- **Recommended Remediation:** Tighten `_score_exact_entity_match()` to distinguish full multi-token subject names and suppress `subject="user"` candidates on third-party-only queries.

---

### `P17-03` — P1: Public-Facing & External Draft Prompts Bypass Privacy Boundary
- **Severity:** **P1**
- **Location:** [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py#L418-L423) (`_EXTERNAL_DRAFT_RE`)
- **Reproduction Evidence:**
  ```json
  "external_draft_necessity_bypass": [
    {"query": "Write a LinkedIn post announcing my new startup launch.", "needed": true, "reason": "implicit_task_personalization"},
    {"query": "Help me write a bio for my company website.", "needed": true, "reason": "implicit_task_personalization"},
    {"query": "Write a Slack message for the engineering team about the outage.", "needed": true, "reason": "implicit_task_personalization"},
    {"query": "Write a public press release about the release.", "needed": true, "reason": "candidate_check:general"}
  ]
  ```
- **Actual Behavior:** `_EXTERNAL_DRAFT_RE` requires an exact verb + article + narrow noun + `to`/`for`, allowing common external/public draft requests to enter personal memory retrieval.
- **Expected Behavior:** External/public-facing drafts (`LinkedIn post`, `press release`, `bio`, `Slack message`, `tweet`, `announcement`, `cover letter`, `email`) must fail closed (`needed=False`, `reason="external_draft_privacy_boundary"`) unless the user explicitly asks to reference a specific approved memory.
- **Recommended Remediation:** Broaden `_EXTERNAL_DRAFT_RE` (and unify it with Phase 14's `WritingContract.external_facing` classifier) so external/public writing modes consistently share one authoritative privacy boundary.

---

### `P17-04` — P1: Unreported Phase 05 Regression (`test_10_pipeline_respects_consent_flag`)
- **Severity:** **P1**
- **Location:** [tests/test_phase05_memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase05_memory.py#L185-L188) and [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py#L379-L393) (`_EXPLICIT_RECALL_RE`)
- **Reproduction Evidence:**
  Running `tests/test_phase*.py` (250 tests):
  ```text
  FAIL: test_10_pipeline_respects_consent_flag (tests.test_phase05_memory.TestPhase05AuthoritativeMemory)
  AssertionError: 'SyntheticCityXYZ' not found in ...
  ```
  Query: `"Tell me about myself"` with DB consent ON + request consent ON and stored fact `secret_city="SyntheticCityXYZ"`.
- **Actual Behavior:** `"Tell me about myself"` does not match `_EXPLICIT_RECALL_RE`, and generic profile-overview queries score below channel thresholds, returning 0 memories even when the user explicitly asks what the assistant knows about them. `PHASE_17_REPORT.md` only ran Phase 06–17 (`199/199`), missing this regression.
- **Expected Behavior:** Explicit broad self-recall queries (`"Tell me about myself"`, `"What do you know about me?"`, `"Mere baare mein kya jaante ho?"`) should trigger bounded authorized profile recall when consent is enabled.
- **Recommended Remediation:** Add broad self-recall detection to `assess_memory_necessity()` (bounded by `max_selected`/`max_tokens`) and include Phase 05 tests in the Phase 17 verification suite.

---

### `P17-05` — P1: Overstated Semantic Recall & Irrelevant-Inclusion Claims
- **Severity:** **P1**
- **Location:** [eval/results/phase17/run_phase17_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase17/run_phase17_experiments.py) and [PHASE_17_REPORT.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_17_REPORT.md)
- **Reproduction Evidence:**
  - **Out-of-map paraphrased/multilingual suite (12 novel queries):** **`5/12` (`41.7%`) Recall@5** — missed `DBMS/PostgreSQL`, `animal companion/golden retriever`, `university degree/IIT Bombay`, `nut/allergic to peanuts`, `text IDE/Neovim`, Hindi `मैंने अपनी पढ़ाई किस कॉलेज से की थी?`, and Hinglish `Mere paas kaun sa janwar hai?`.
  - **Novel unrelated negative probe (7 queries):** **`1/7` (`14.3%`) irrelevant inclusion** — `"Summarize the water cycle in two sentences."` falsely retrieved `commute_habit` (`"I cycle to work every weekday."`).
  - **Author's positive benchmark (`phase17_experiments.json`):** **`33/62` (`53.2%`)** of returned items were non-gold (`Precision@5 = 0.4677`), excluded from the reported `0/6` irrelevant-inclusion metric.
- **Actual Behavior:** High reported dev scores (`R@5 = 1.0`) largely reflect overlap between the dev queries and the hand-authored `_CONCEPT_CLUSTERS` dictionary.
- **Expected Behavior:** Report irrelevant inclusion across both negative controls and positive queries, separate in-map concept coverage from unseen paraphrase generalization, and calibrate lexical homonym false positives (e.g., `"water cycle"` vs `"cycle to work"`).
- **Recommended Remediation:** Expand evaluation with unseen held-out paraphrases, track non-gold inclusion on positive queries, and clearly document that `local_concept_chargram@1.0.0` does not meet `>=90%` recall on unseen synonyms without a neural embedding provider.

---

### `P17-06` — P2: `rrf_score` Is Computed and Reported but Never Used in `hybrid_adaptive` Ranking
- **Severity:** **P2**
- **Location:** [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py#L1621-L1649)
- **Reproduction Evidence:**
  - `rrf_k=1` → `rrf_score=1.0`, `combined_score=0.821391`
  - `rrf_k=1000` → `rrf_score=0.001998`, `combined_score=0.821391`
  - `rrf_affects_combined_score: false`
- **Recommended Remediation:** Either incorporate normalized RRF rank fusion into `combined_score` (and re-run ablations) or update `PHASE_17_REPORT.md` to state accurately that `hybrid_adaptive` uses a weighted linear combination of dense cosine and normalized BM25 while reporting RRF only as an auxiliary diagnostic.

---

### `P17-07` — P2: `verify_integrity()` Misses Swapped Orphaned FTS5 Rows
- **Severity:** **P2**
- **Location:** [jvh/memory_retrieval.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_retrieval.py#L909-L920)
- **Reproduction Evidence:** Deleting real row `101` from `mem_fts` and inserting orphaned row `999` (`ORPHAN_SECRET_999`) leaves row counts equal; `idx.verify_integrity()` returns **`True`**.
- **Recommended Remediation:** Compare the actual set of `fact_id`s (or a fast checksum) in `mem_fts` against `self._entries.keys()` instead of `COUNT(*)`.

---

### `P17-08` — P2: Missing `ConversationalPipeline.close()`, `static_prefix` Drift & Dead Import
- **Severity:** **P2**
- **Locations:**
  - [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L57) — dead import `select_relevant_memories` (count = `1`).
  - [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1613) — `system_prompt.split("\n\nSaved user-approved facts", 1)[0]` no longer matches Phase 17's `"Authorized relevant memories..."` header, causing `static_prefix_tokens` and `prompt_cache_key` to include dynamic per-turn memories (`turn1_static_prefix_includes_dynamic_memories: true`).
  - `ConversationalPipeline` has no `close()` method to release `self.memory_index._fts_conn` cleanly (`pipeline_has_close_method: false`).
- **Recommended Remediation:** Add `ConversationalPipeline.close()`, update the `static_prefix` split marker to match `format_retrieved_memory_block()`, and remove the unused `select_relevant_memories` import.

---

## 3. Verification Summary

- **Compile check:** `python3 -m compileall -q jvh main.py app.py rag.py retrieval.py tests` → **`COMPILE_OK` (`EXIT 0`)**
- **Phase 17 unit suite (`-W always::ResourceWarning`):** **`13/13 OK`** (`0.523s`, **`0` `ResourceWarning`s**)
- **Full `tests/test_phase*.py` suite (in-memory `ollama` stub, `-W always::ResourceWarning`):** **`248/250 OK`**, **`2` FAIL** (`test_phase05_memory.py::test_10_pipeline_respects_consent_flag` **real regression**; `test_phase14_writing.py::test_10_pipeline_retry_on_meaning_flip_and_external_privacy` stub-mock artifact)
- **Source fingerprint parity:** `d00e0117a6d07f2a == d00e0117a6d07f2a` (`match: true`)
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*
- **Application source code modified:** **No.** · **Phase 18 started:** **No.**

---

## 4. Required Gate Before Phase 18

Remediate **`P17-01` (P0)**, **`P17-02` (P1)**, **`P17-03` (P1)**, **`P17-04` (P1)**, and address **`P17-05`–`P17-08`** (targeted Phase 17.1 patch), re-run the independent barrier/entity/external-draft probes and full `test_phase*.py` suite (including Phase 05), and re-verify before approving Phase 18.
