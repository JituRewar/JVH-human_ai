# Phase 18 Report — Speaker-Attributed Observations & Episodic Intelligence

**Phase:** `18` (`GAP-014`, `GAP-CHAT-026`, Day 4 Prompt 16 — Observation Extraction, Event Representation & Episodic Synthesis)  
**Date:** `2026-12-31`  
**Status:** `IMPLEMENTED_VERIFIED` *(awaiting independent verification; deterministic extraction, attribution, boundary detection, lifecycle/corrections, consent separation, Phase 07 deletion cascade, concurrency epoch barriers, and context-budget tests all passed; live `qwen3:1.7b` model-assisted extraction/generation unrun because `/usr/bin/python3` lacks `ollama`)*  
**Source Fingerprint (`jvh/*.py`):** `3a0439cb3c71058b` *(matches [phase18_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase18/phase18_experiments.json))*  
**Environment:** Python `3.10.12` · SQLite `3.37.2` · `SCHEMA_VERSION = 4` *(preserved — zero migrations)*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 1. Existing Episodic Intelligence Investigation (Task 1)

| Issue Investigated | Classification | Evidence |
|---|---|---|
| `episodes` SQLite table existed in v4 schema with zero read/write APIs | **CONFIRMED** | `jvh/memory.py:487` defined `CREATE TABLE IF NOT EXISTS episodes`, referenced only by `execute_deletion()` and `enforce_retention()`. |
| Conversations represented only as isolated facts (no events/episodes/outcomes) | **CONFIRMED** | No `EventRecord`, `EpisodeRecord`, `ObservationRecord`, or `EpisodicMemoryStore` existed in `jvh/`. |
| Missing relationships, ordering & decision changes between events | **CONFIRMED** | No temporal relation links (`BEFORE`, `CORRECTS`, `SUPERSEDES`, `CANCELS`, `BELONGS_TO`) existed. |
| Missing attribution & poisoning defenses for episodic observations | **ALREADY_FIXED (P06) for facts / CONFIRMED missing for episodes** | `jvh/memory_gate.py` covered facts only; no episode/observation extractor existed. |
| Phase 07 cascading deletion over `episodes` table | **ALREADY_FIXED (P07)** | `execute_deletion()` and `_episode_matches_deletion()` already delete rows matching `source_fact_ids`, `dependent_fact_ids`, `conversation_id`, `project_id`, and high-specificity tokens. |
| Derived episodic index deletion handler | **CONFIRMED (new)** | Added `DerivedEpisodicIndex` registering with `register_derived_deletion_handler()` and monotonic per-owner deletion epochs. |
| Unnecessary raw transcript retention | **NOT_INTRODUCED** | Episodes store structured references and concise summaries only; no raw transcript duplication. |
| Live `qwen3:1.7b` model-assisted extraction/summary | **BLOCKED (env)** | `/usr/bin/python3` lacks `ollama`; bounded DI hook implemented & tested with simulated proposals, disabled by default. |

---

## 2. Research Summary & Local-First Selection (Task 2)

| Pattern / Source | Core Mechanism | JVH Application | Decision |
|---|---|---|---|
| **LoCoMo** (`arXiv:2402.17753`, CC BY-NC 4.0) | Speaker-attributed observations with `dia_id` span provenance & session summaries | `EventRecord` / `ObservationRecord` provenance (`source_message_ids`, `source_role`, `subject`); evaluation design | **Pattern adopted** (no CC BY-NC training data used) |
| **Zep / Graphiti** | Bi-temporal facts/edges separating `event_time` from `recorded_at` | Reuses Phase 16 `temporal.py` (`parse_relative_date`, `EventStatus`, `TemporalCertainty`); distinguishes inferred order | **Pattern adopted** (no Neo4j / graph DB) |
| **Mem0 / Letta / A-MEM / MemoryBank** | Structured lifecycle, supersession, selective recall | Deterministic `EventType` / `EpisodeStatus`, explicit `allow_episodes` consent separation | **Concepts adopted** (no heavy framework / autonomous bg jobs) |
| **External Graph DB (Neo4j) / Vector DB** | External graph/ANN storage | Unjustified for CPU/RAM-constrained local-first runtime | **REJECTED** (uses existing SQLite `episodes` table) |

---

## 3. Architecture & Changed Files

### New Files
- [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py):
  - **Contracts:** `EventType` (11 types), `EpisodeStatus` (`ACTIVE`, `COMPLETED`, `CANCELLED`, `UNRESOLVED`, `INVALIDATED`), `ObservationOrigin` (`DIRECTLY_REPORTED`, `DETERMINISTICALLY_DERIVED`, `MODEL_PROPOSED`, `USER_CONFIRMED`, `UNVERIFIED`), `ObservationType`, `TemporalRelationType` (`BEFORE`, `AFTER`, `DURING`, `CONTINUES`, `CORRECTS`, `SUPERSEDES`, `CANCELS`, `BELONGS_TO`), `TemporalRelation`, `EventRecord`, `ObservationRecord`, `EpisodeRecord`, `BoundaryDecision`, `EpisodicRetrievalResult`.
  - **Extraction & Poisoning Guards:** `extract_event_and_observation_candidates()` supports EN/HI/Hinglish (`\b`-safe Devanagari patterns); blocks assistant/non-user roles, hypotheticals, fictional narratives, quoted speech, third-party experiences, secrets/credentials, sensitive trait inferences, and trivial chatter. Optional `model_extractor` DI hook tags proposals strictly as `MODEL_PROPOSED` / `unverified` (`can_promote_to_fact == False`) and runs them through identical guards.
  - **Boundary Detection:** `detect_episode_boundary()` isolates `(user_id, profile_id, project_id, doc_id)` scopes and conflicting `project_tag`s; never merges unrelated projects with shared vocabulary.
  - **Summaries & Temporal Links:** `build_deterministic_episode_summary()` distinguishes reported completion from independent verification and plans from completed outcomes; `build_temporal_relations()` marks undated/recording-order edges `is_inferred=True`.
  - **Storage, Deletion & Concurrency:** `EpisodicMemoryStore` persists events, observations, and episodes inside the existing authoritative `MemoryStore.episodes` table (`SCHEMA_VERSION = 4`), requiring explicit `allow_episodes=True` (separate from `allow_facts`). `DerivedEpisodicIndex` registers with `MemoryStore.register_derived_deletion_handler()` and uses monotonic per-owner deletion epochs to block stale commits (P17-01 pattern).
  - **Retrieval & Budgeting:** `retrieve_episodes()` skips greetings, arithmetic, grammar edits, and external drafts; enforces `max_episodes=3`, `max_tokens=220`; emits privacy-safe `to_safe_diagnostics()` (zero plaintext); formats untrusted-data-delimited prompt block via `format_episodic_prompt_block()`.
- [tests/test_phase18_episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase18_episodic.py) (`15` tests)
- [eval/results/phase18/run_phase18_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase18/run_phase18_experiments.py)
- [eval/results/phase18/phase18_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase18/phase18_experiments.json)

### Modified Files
- [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py): Instantiates `self.episodic_index` and `self.episodic_store`, calls `retrieve_episodes(..., allow_episodes=bool(getattr(self, "_default_allow_episodes", False)))` inside `_build_prompt_bundle()` (opt-in off by default), and records privacy-safe `episodic_retrieval` diagnostics inside `metrics["context_budget"]`.
- [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md): Updated Phase 18 status.

---

## 4. Controlled Experiments A / B / C (Tasks 3, 19, 22)

Source: [phase18_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase18/phase18_experiments.json) (`35` extraction cases: `20` positive EN/HI/Hinglish + `15` negative/poisoning controls; `12` multi-turn episode turns + `1` duplicate; `5` positive + `4` negative retrieval scenarios; `ref_clock=2026-12-31T10:00:00Z`):

| Metric | Exp A (Baseline P17) | Exp B (Deterministic Episodic — **Selected**) | Exp C (B + Model Hook) |
|---|---:|---:|---:|
| Event Extraction Precision | `0.000` | **`1.000` (`20/20`)** | same + unverified hook |
| Event Extraction Recall | `0.000` | **`1.000` (`20/20`)** | same |
| Speaker Attribution Accuracy | `0.000` | **`1.000` (`35/35`)** | same |
| Event Type Accuracy (on TP) | `0.000` | **`0.950` (`19/20`)** | same |
| Episode Grouping Accuracy | `0.000` | **`1.000` (`5/5`)** | same |
| Duplicate Event Blocked | n/a | **`True`** | `True` |
| Episodic Recall@5 | `0.000` | **`1.000` (`5/5`)** | same |
| Irrelevant Episode Inclusion | `0/4` | **`0/4`** | `0/4` |
| Cross-Profile Leaks | `0` | **`0`** | `0` |
| Deletion Leaks | `0` | **`0`** | `0` |
| Model Proposals Auto-Promoted | n/a | n/a | **`0`** (`2/2` bad rejected) |
| Avg Prompt Tokens | `0.0` | **`45.67`** | — |
| Extraction / Retrieval Median Lat | n/a | **`0.065 ms` / `2.363 ms`** (`P95=2.521 ms`) | — |
| Extra Inference Calls | `0` | **`0`** | `1` (if enabled) |

**Iteration Log (3 attempts, max 3):**
1. *Attempt 1:* `TP=19/20`, `grouping=3/5`, `R@5=4/5`, `deletion_leaks=1` (caused by Devanagari `\b` regex boundary, narrow subject patterns in decision/completion/plan regexes, and missing `authenticated_user_id` in benchmark delete call).
2. *Attempt 2:* Fixed Devanagari `\b` boundaries, broadened subject-agnostic decision/completion/plan verbs, added `authenticated_user_id` → `TP=20/20`, `FP=0`, `grouping=5/5`, `deletion_leaks=0`, `R@5=4/5`.
3. *Attempt 3 (final):* Added general `what (failed|broke|happened)` trigger to `_EPISODIC_QUERY_RE` → **`R@5=5/5 (1.000)`**, `0` leaks, `0` extra inference calls.

---

## 5. Verification Results (Task 23)

- **Compile check:** `python3 -m compileall -q jvh main.py app.py rag.py retrieval.py tests` → **`EXIT 0`**
- **Phase 18 suite (`tests/test_phase18_episodic.py`):** **`15/15 OK`** (`0.333s`, `0` `ResourceWarning`s)
- **Phase 05–18 regression suite (in-memory `ollama` stub):** **`168/168 OK`** (`6.163s`, `0` `ResourceWarning`s)
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*
- **Constraints:** Zero model downloads, zero commits/pushes, zero real DB edits, Phase 19 not started.

---

## 6. Limitations & Phase 19 Readiness

1. **Deterministic extractor scope:** Pattern-based extraction handles explicit reported events, decisions, cancellations, corrections, and milestones in EN/HI/Hinglish with zero LLM calls, but implicit/subtle narrative events may be missed until an authorized local model-assisted extractor is evaluated live.
2. **Live `qwen3:1.7b` unrun:** `/usr/bin/python3` lacks `ollama`; end-to-end generation using episodic context blocks remains to be tested in an Ollama-enabled environment.
3. **Small synthetic dev denominator:** `35` extraction cases and `9` retrieval cases verify architecture and regressions; broader unseen multi-session sets should be evaluated in independent verification.
4. **No autonomous background consolidation:** Intentionally deferred to Phase 22 per phase boundaries.
5. **Phase 19 Readiness:** Ready for **independent verification of Phase 18**, then Phase 19 (Versioned hybrid RAG, PDF ingestion & book intelligence).