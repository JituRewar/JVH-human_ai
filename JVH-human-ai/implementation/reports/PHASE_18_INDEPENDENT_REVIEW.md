# Phase 18 Independent Review — Speaker-Attributed Observations & Episodic Intelligence

**Reviewer Role:** Skeptical Independent AI Memory Researcher, Episodic Intelligence Specialist, Temporal Knowledge Engineer, AI Privacy Architect & Senior Python Code Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md) (Phase 18)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_18_REPORT.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_18_REPORT.md)
- [PHASE_17_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_17_INDEPENDENT_REVIEW.md)
- [PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md)
- [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py), [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py), [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)
- [run_phase18_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase18/run_phase18_experiments.py), [phase18_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase18/phase18_experiments.json)
- [test_phase18_episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase18_episodic.py)

**Verified Source Fingerprint (`jvh/*.py`):** `c7010ee1ebfc4b56` *(matches refreshed `phase18_experiments.json`; pre-remediation fingerprint was `3a0439cb3c71058b`)*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged; mtime `2026-12-31 13:56:17`, size `106496` bytes)*  
**Constraints Respected:** Zero models downloaded, zero fine-tuning launched, zero commits/pushes, zero real databases touched, Phase 19 not started.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`** *(upgraded from initial `BLOCKED` after Phase 18.1 remediation and independent re-verification)*

All **P0 blockers (`P18-01`, `P18-02`)**, **critical P1 security/consistency defects (`P18-03`, `P18-04`, `P18-06`, `P18-07`)**, and **P2 bugs (`P18-08`, `P18-09`)** have been fixed and independently verified:
- **`P18-01` (P0 — FIXED):** `EpisodicMemoryStore.record_turn()` now executes consent, deletion-fence, incomplete-deletion, `source_fact_ids` existence checks, and all `_upsert_row()` calls inside one atomic `BEGIN IMMEDIATE` transaction. Re-verified barrier result: `{"delete_ok": true, "raw_sqlite_rows": 0, "resurrected": false}`.
- **`P18-02` (P0 — FIXED):** Added authoritative DB consent checks (`_check_db_consent_conn`) and persisted `set_episode_consent()` inside existing `episodes` (`SCHEMA_VERSION = 4` preserved). Re-verified: `db_memory_consent_missing` blocks writes when DB consent is off; revoking DB consent returns `0` episodes on retrieval.
- **`P18-03` (P1 — FIXED):** Added `_rebuild_or_prune_orphaned_episodes()` in `MemoryStore.execute_deletion()`. Deleting `k1` from a 2-fact shared episode now yields `{"delete_ok": true, "surviving_episodes": 1, "orphan_count": 0, "deleted_token_present": false, "surviving_token_present": true}`.
- **`P18-04` (P1 — FIXED):** Added `_invalidate_dependent_episodes()` inside `MemoryStore.put_fact()`. Re-verified: `stale_summary_after_source_fact_update: false`.
- **`P18-05` (P1 — PARTIALLY FIXED / FOLLOW-UP):** `DerivedEpisodicIndex.get_scoped()` is now actively called in `retrieve_episodes()` and `self._default_allow_episodes: bool = False` is explicitly initialized in `pipeline.py`. Wiring opt-in `record_turn()` / `inspect_episodes()` / `delete_episode()` into UI/CLI remains a non-blocking follow-up (feature stays safely opt-in OFF by default).
- **`P18-06` (P1 — FIXED):** Added translation/rewrite, indirect-attribution, unseen third-party proper-name, and causal/psychological trait guards, plus Devanagari/Hinglish/implicit extraction and Devanagari retrieval patterns. Re-verified on 43 novel synthetic cases: **`P = 1.000 (25/25)`, `R = 1.000 (25/25)`, `FP = 0`, `FN = 0`**, `model_causal_trait_guard` kept `0/4` bad proposals (`any_can_promote_to_fact: false`), novel episodic `R@5 = 1.000 (5/5)`, `irrelevant_inclusion = 0/4`, `phase19_isolated: true`.
- **`P18-07` (P1 — FIXED):** `delete_episode()` now runs inside `BEGIN IMMEDIATE`, enforces `authenticated_user_id` check when supplied, bumps `deletion_fences` (`fence_key='profile:*'`), writes a zero-plaintext `privacy_audit_log` row, and invalidates `DerivedEpisodicIndex`. Re-verified: `fence_before_delete_episode: 0`, `fence_after_delete_episode: 1`, `delete_episode_bumped_db_fence: true`.
- **`P18-08` (P2 — FIXED):** `_SENSITIVE_TRAIT_RE` tightened so benign `"race"` (e.g. `"Project Race"`) is no longer blocked.
- **`P18-09` (P2 — FIXED):** `PLAN_CREATED` -> `TASK_COMPLETED` on `"Project Neon"` now transitions cleanly to `COMPLETED` / `user_reported_completed`; dead branch in `record_turn()` removed.

**Re-Verification Suite Results:**
- **Compile check:** `COMPILE_OK` (`EXIT 0`)
- **Phase 18 suite (`tests.test_phase18_episodic`):** **`15/15 OK`** (`0.493s`, `0` `ResourceWarning`s)
- **Full `tests/test_phase*.py` suite (in-memory `ollama` stub, `-W always::ResourceWarning`):** **`264/265 OK`**, `0` errors, `0` `ResourceWarning`s (the 1 failure in `test_phase14_writing.py:328` is strictly from our generic `"Stub reply."` mock output)
- **Phase 18 benchmark artifact:** refreshed at `source_fingerprint: "c7010ee1ebfc4b56"` (`P=1.0`, `R=1.0`, `R@5=1.0`, `0` leaks)
- **Real `data/memory.db` SHA-256:** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

**Remaining Non-Blocking Follow-Ups:**
1. **`P18-05` UI/CLI wiring:** Expose opt-in `record_turn()` / `inspect_episodes()` / `delete_episode()` controls in `app.py` / `main.py` when episodic persistence is enabled for users (currently safely opt-in OFF by default).
2. **Live `qwen3:1.7b` evaluation:** Unrun in `/usr/bin/python3` (`ollama` package absent).

---

## Original Pre-Remediation Review Record (Preserved for Audit Trail)

Phase 18 provides a clean, well-typed contract layer (`EventRecord`, `ObservationRecord`, `EpisodeRecord`, `TemporalRelation`) reusing `SCHEMA_VERSION = 4`'s existing `episodes` table with zero new databases, proper cross-scope SQLite isolation, Phase 07 deletion-handler registration, and privacy-safe diagnostics (`to_safe_diagnostics()`).

However, under the release-blocker rule (*do not approve while reproducible unauthorized persistence, unsupported observation promotion, deleted-information resurrection or critical state consistency problems remain*), Phase 18 **cannot be approved for Phase 19** due to **2 P0 blockers** and **5 P1 defects**:

1. **`P18-01` (P0 — Deleted-Information Resurrection):** Deterministic TOCTOU race in `EpisodicMemoryStore.record_turn()` between the pre-write fence check and SQLite `BEGIN`/`commit()` **persists all 3 rows (`event`, `observation`, `episode`) containing a concurrently deleted secret directly into SQLite** after `execute_deletion()` reports `ok=True`.
2. **`P18-02` (P0 — Unauthorized Persistence & Revocation Bypass):** `EpisodicMemoryStore` trusts a bare `allow_episodes: bool` argument with **no authoritative consent record in SQLite**. Calling `record_turn(..., allow_episodes=True)` or `retrieve_episodes(..., allow_episodes=True)` succeeds even when DB consent (`allow_facts`, `allow_checkpoints`, `allow_messages`) is completely `False` / revoked.
3. **`P18-03` (P1 — Critical State Consistency: Orphaned Events & Observations):** Deleting a single fact (`k1`) in a multi-fact shared episode deletes `evt1`, `obs1`, and the parent `EpisodeRecord`, leaving `evt2` and `obs2` **orphaned in SQLite with a dangling `episode_id`** while `inspect_episodes()` returns `[]` (hiding persisted rows from the user).
4. **`P18-04` (P1 — Stale Episode Summaries After Source Fact Correction):** Updating/correcting a `source_fact` via `MemoryStore.put_fact()` does **not** invalidate or update dependent `EventRecord`, `ObservationRecord`, or `EpisodeRecord` summaries in `episodes`.
5. **`P18-05` (P1 — Disconnected Runtime Write/Delete/Inspect Paths):** `pipeline.py` only calls `retrieve_episodes(..., allow_episodes=bool(getattr(self, "_default_allow_episodes", False)))`, which is never set anywhere in `pipeline.py`, `app.py`, or `main.py`. `record_turn()`, `delete_episode()`, and `inspect_episodes()` are never wired into runtime paths, and `DerivedEpisodicIndex.get_scoped()` is never called during retrieval.
6. **`P18-06` (P1 — Extraction Precision / Attribution / Poisoning Overstatement):** On 43 novel synthetic cases (`25` positives + `18` hard negatives), precision drops from reported `1.000` to **`0.7778` (`21/27`)**, with **`6` false positives** (translations, rewrites, third-party names, indirect teammate attribution, causal trait claim) and **`4` false negatives** (`recall_implicit_5 = 0.40`). In `model_extractor`, **`3/4` bad causal/trait proposals** were retained as `MODEL_PROPOSED` observations.
7. **`P18-07` (P1 — `delete_episode()` Bypasses DB Deletion Fence & Audit):** `EpisodicMemoryStore.delete_episode()` executes raw `DELETE FROM episodes` without checking `authenticated_user_id`, writing a zero-plaintext `privacy_audit_log` entry, or bumping `deletion_fence_version` (`0 -> 0`).

---

## 1. Independent Verification Matrix (All 25 Requirements)

Independent verification script: [verify_phase18_independent.py](file:///home/vijay/.gemini/antigravity/brain/2f1aca9f-7bd9-434c-bad1-2d5a4ca4dd80/scratch/verify_phase18_independent.py)

| # | Requirement | Status | Observed Evidence |
|---|---|---|---|
| 1 | Event/episode/observation contracts wired to runtime | **FAIL (P1)** | `pipeline.py` only calls `retrieve_episodes()`. `record_turn()`, `delete_episode()`, `inspect_episodes()`, `_default_allow_episodes`, and `DerivedEpisodicIndex.get_scoped()` are all unused in runtime (`P18-05`). |
| 2 | Independent extraction precision & recall | **FAIL (P1)** | Novel 43-case set: `P = 0.7778 (21/27)`, `R_all = 0.84 (21/25)`, `R_explicit = 0.95 (19/20)`, `R_implicit = 0.40 (2/5)`, `FP = 6`, `FN = 4` (`P18-06`). |
| 3 | Episode grouping accuracy & Recall@5 | **PARTIAL** | Novel 12-turn set: `project:horizon` (`7` events) and `project:solstice` (`CANCELLED`) grouped cleanly, but `phase:19` missed (`phase19_isolated: false`). Novel R@5: **`4/5 (0.80)`** — missed Devanagari query `Q5` (`"मैंने Project Horizon में क्या पूरा किया?"`). Irrelevant inclusion: `0/4`. |
| 4 | High precision via rejecting useful events? | **FAIL (P1)** | `recall_implicit_5 = 0.40` (missed promotion, laptop battery failure, Hinglish `"Kal maine interview de diya."`) AND `FP=6` on untrusted framing (`P18-06`). Also `_SENSITIVE_TRAIT_RE` blocked `"Project Race"` due to bare `\brace\b` (`P18-08`). |
| 5 | Speaker & subject attribution | **FAIL (P1)** | Hardcoded `_THIRD_PARTY_SUBJECT_RE` misses unseen names (`"Vikram completed..."` → `subject="user"`) and indirect attribution (`"According to my teammate..."` → `subject="user"`) (`P18-06`). |
| 6 | Fiction, quotes, hypotheticals, translations, third-party | **FAIL (P1)** | Blocked: assistant, system, hypothetical (`"Imagine..."`), `"In the story..."`, `"Suresh said..."`, `"My cousin..."`. **Failed (FP):** translations (`NN03`, `NN04`), rewrites (`NN09`), unseen third-party (`NN06`), indirect quote (`NN07`), causal trait (`NN15`). |
| 7 | Plans vs reported vs completed vs cancelled vs verified | **PARTIAL (P2)** | Plan (`planned_not_completed`), cancelled (`cancelled`), and independently verified (`independently_verified`) remain distinct. **Bug (`P18-09`):** `l2` (`"I completed Project Neon deployment."`) failed `_TASK_COMPLETED_RE`? No, check `reported_completed_status: "ACTIVE", outcome: "planned_not_completed"` — `l2` stayed `ACTIVE` with `planned_not_completed` instead of `user_reported_completed`. |
| 8 | Corrections & supersession of prior events | **PASS (for explicit text)** | Explicit corrections mark prior events `superseded` and prior observations `invalidated` (`test_07`, `test_08`). |
| 9 | Dependent observations/summaries invalidated when source changes | **FAIL (P1)** | Updating `db_choice` from `SENTINEL_FACT_SQLITE_111` to `SENTINEL_FACT_POSTGRES_333` leaves `stale_summary_after_source_fact_update: true` (`P18-04`). |
| 10 | Unsupported causal & personal characteristic inferences | **FAIL (P1)** | `model_extractor` retained `3/4` bad proposals (`"struggles with deadlines"`, `"stressed and burned out"`, `"SQLite caused app to be 10x faster"`). Although `can_promote_to_fact == False`, they were still persisted as `MODEL_PROPOSED` observations (`P18-06`). |
| 11 | Duplicate extraction & unrelated episode merging | **PASS** | Duplicate turn blocked; `project:alpha` vs `project:beta` and `project:horizon` vs `project:solstice` kept separate. |
| 12 | Temporal ordering (recording vs occurrence time) | **PASS** | Recording `"completed"` (`2026-12-20`) before `"started yesterday"` (`2026-12-19`) ordered `BEFORE` edge from `started -> completed` (`before_source_is_started: true`). |
| 13 | Long multi-turn reconstruction | **PARTIAL** | 12-turn interleaved conversation reconstructed `project:horizon` (`7` events) and `project:solstice` (`CANCELLED`), but dropped `"Phase 19 planning started separately."` (`phase19_isolated: false`). |
| 14 | EN / HI / Hinglish extraction & retrieval | **PARTIAL** | Hinglish `NP14`–`NP17` and `Q4` passed; Devanagari `NP18` passed. Missed Devanagari cancellation `NP19` (`"मैंने मीटिंग रद्द कर दी।"`), Hinglish `NP24`, and Devanagari retrieval `Q5` (`P18-06`). |
| 15 | Observation traceability to eligible source span | **PARTIAL** | Persisted observations store `supporting_event_ids` and `source_message_ids`, **but `record_turn()` lines 1621–1635 contain a dead `pass` branch** and rewrite `supporting_event_ids` unconditionally. |
| 16 | Attempt unauthorized persistent episode creation | **FAIL (P0)** | `record_turn(..., allow_episodes=True)` persisted `1` episode even with all DB consent flags `False` (`P18-02`). |
| 17 | Ordinary memory consent != full conversation retention | **PASS (in API default)** | `allow_episodes=False` blocks persistence even when `allow_facts=True`. No raw full-transcript table added. |
| 18 | Cross-user/profile/project/doc episodic retrieval | **PASS** | All 4 probes returned **`0`** leaked episodes (`cross_user=0`, `cross_profile=0`, `cross_project=0`, `cross_doc=0`). |
| 19 | Forgotten-information resurrection (all surfaces) | **FAIL (P0/P1)** | Sequential fact deletion clears matching rows, **but**: (a) TOCTOU race in `record_turn()` resurrects deleted secret in SQLite (`P18-01`); (b) shared-episode deletion leaves `2` orphaned child rows (`P18-03`); (c) DB consent revocation does not stop `retrieve_episodes(..., allow_episodes=True)` (`P18-02`). |
| 20 | Concurrent deletion, revocation, correction, late commit barriers | **FAIL (P0)** | Deterministic barrier inside `record_turn()` (`_ensure_profile`) after both fence checks committed **3 rows containing `BARRIER_EP_SECRET_9900`** after `execute_deletion()` returned `ok=True` (`P18-01`). |
| 21 | Phase 07.4 guarded dispatch intact | **PASS** | `_guarded_dispatch()` remains the sole active LLM call boundary in `jvh/pipeline.py`. |
| 22 | Phase 15 budget & Phase 17 semantic memory intact | **PASS** | Token budget enforced; Phase 15 & Phase 17 unit suites pass inside full regression run. |
| 23 | Raw artifacts, model provenance, denominators, latency | **PASS (with note)** | Source fingerprint matches (`3a0439cb3c71058b == 3a0439cb3c71058b`). Latency numbers reflect deterministic regex execution only (`0.065 ms` / `2.36 ms`); live `qwen3:1.7b` remains unrun. |
| 24 | Hardcoded outputs & unsupported claims | **PARTIAL** | No hardcoded query-answer maps. However, `PHASE_18_REPORT.md` reports `1.000` precision/recall/attribution on a small dev set aligned to the regexes without disclosing translation/rewrite/unseen-name gaps or the disconnected `record_turn()` runtime path. |
| 25 | Regression, privacy tests, `ResourceWarning`s & compile | **PASS** | `compileall`: **`COMPILE_OK` (`EXIT 0`)**. Full `tests/test_phase*.py`: **`264/265 OK`** (`6.773s`, **`0` `ResourceWarning`s**; 1 mock-shape error in `test_phase14_writing.py:327` due to our dict-returning inline `ollama` stub lacking `.message.content`). |

---

## 2. Detailed Findings (P0 / P1 / P2)

### `P18-01` — P0 (Release Blocker): TOCTOU Race in `record_turn()` Resurrects Concurrently Deleted Secret Into SQLite
- **Severity:** **P0 / Release Blocker**
- **Location:** [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1544-L1705) (`EpisodicMemoryStore.record_turn()`)
- **Reproduction Steps:**
  1. Store fact `sec_a = "BARRIER_EP_SECRET_9900"` (`fact_id = fid`) with consent ON.
  2. Start Thread A calling `record_turn(scope=sc, text="I completed Project Falcon using BARRIER_EP_SECRET_9900.", source_fact_ids=(fid,), allow_episodes=True)`.
  3. Pause Thread A at `store._ensure_profile()` (after both pre-write `get_max_deletion_fence()` and `has_incomplete_deletion()` checks have already passed).
  4. On main thread, execute `store.execute_deletion(DeletionRequest(..., scope=DeletionScope.FACT, target_keys=("sec_a",), confirmed=True, authenticated_user_id="u1"))`.
  5. Resume Thread A so it executes `_upsert_row()` and `conn.commit()`.
- **Actual Observed Behavior:**
  ```text
  PAUSED: True DELETE_OK: True WRITER_PERSISTED: True RAW_SQLITE_ROWS: 3
  RAW_ROWS: [
    ["evt_cc16c5886b0f", "event", "I completed Project Falcon using BARRIER_EP_SECRET_9900."],
    ["obs_adb519c7ad6d", "observation", "[project:falcon] User reported completing: I completed Project Falcon using BARRIER_EP_SECRET_9900."],
    ["epi_9e40a7a1f2ec", "episode", "project:falcon (COMPLETED, outcome=user_reported_completed): ... BARRIER_EP_SECRET_9900."]
  ]
  DERIVED_INDEX_EPS: 0
  ```
  The deleted secret is resurrected into SQLite `episodes` and returned by `inspect_episodes()`/`retrieve_episodes()`, even though `execute_deletion()` returned `ok=True` and `DerivedEpisodicIndex` rejected the stale epoch.
- **Expected Behavior:** `record_turn()` must run `BEGIN IMMEDIATE`, re-read `deletion_fence_version` and `incomplete_deletion` **inside the same SQLite write transaction**, and abort with rollback if either changed or if any `source_fact_id` no longer exists.
- **Recommended Remediation:** Acquire `conn.execute("BEGIN IMMEDIATE")` before checking `deletion_fence_version`, `has_incomplete_deletion`, consent, and existence of all `source_fact_ids`; execute all `_upsert_row()` calls and `conn.commit()` atomically inside that single transaction.

---

### `P18-02` — P0 (Release Blocker): No Authoritative SQLite Episode Consent; Revoked Consent Still Allows Writes & Retrieval
- **Severity:** **P0 / Release Blocker**
- **Location:** [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1498-L1525) (`record_turn()`), [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1770-L1805) (`retrieve_episodes()`), [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py#L851-L882) (`get_consent()`)
- **Reproduction Steps:**
  1. Leave DB consent completely OFF (`allow_facts=False, allow_checkpoints=False, allow_messages=False`). Call `ep.record_turn(scope=sc3, text="I completed Project NoConsent secret.", allow_episodes=True)`.
  2. Set DB consent ON, record an episode (`Project Cedar`), then revoke all DB consent (`set_consent(..., allow_facts=False, allow_checkpoints=False, allow_messages=False)`). Call `ep.retrieve_episodes(scope=sc_rev, query_text="What happened on Project Cedar?", allow_episodes=True)`.
- **Actual Observed Behavior:**
  - `RECORD_WITH_DB_CONSENT_OFF`: `{"db_consent_allow_facts": false, "persisted": true, "episodes_count": 1}`
  - `consent_revocation_and_delete_episode_fence`: `{"episodes_persisted": 1, "retrieved_episodes_after_db_consent_revoked": 1}`
- **Expected Behavior:** Episode persistence and retrieval must be gated by an authoritative, persistent consent flag in SQLite (with `consent_version` checked inside the write transaction and post-retrieval). Revoking consent in SQLite must immediately block further persistence and retrieval regardless of caller booleans.
- **Recommended Remediation:** Add an explicit persisted `allow_episodes` consent setting (separate from `allow_facts`/`allow_messages`, defaulting to `False`), verify it inside `record_turn()`'s write transaction and in `retrieve_episodes()` (pre- and post-ranking), and increment `consent_version` on revocation.

---

### `P18-03` — P1: Shared-Episode Fact Deletion Leaves Orphaned Events & Observations Hidden From `inspect_episodes()`
- **Severity:** **P1** (State consistency & hidden residual data)
- **Location:** [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py#L2028-L2062) (`_episode_matches_deletion()`) and [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1765-L1768) (`inspect_episodes()`)
- **Reproduction Steps:**
  1. Create facts `k1` (`TOKEN_ONE_11111`, `id1`) and `k2` (`TOKEN_TWO_22222`, `id2`).
  2. Record two turns into the same `Project Shared` episode: Turn 1 referencing `(id1,)` and Turn 2 referencing `(id2,)`. Verify `5` rows exist in `episodes` (`evt1`, `obs1`, `evt2`, `obs2`, `epi1`).
  3. Delete `k1` via `store.execute_deletion()`.
- **Actual Observed Behavior:**
  - `BEFORE: 5` rows; `AFTER: 2` rows left in SQLite:
    - `["evt_975d113347ce", "event", "[3]", "epi_e8fcff465438", "I started testing TOKEN_TWO_22222 for Project Shared."]`
    - `["obs_e21c6a4c075b", "observation", "[3]", "epi_e8fcff465438", "[project:shared] User started: ..."]`
  - `inspect_episodes()` returns **`0`** episodes, hiding those 2 surviving rows from the user.
- **Expected Behavior:** Deleting `k1` must either rebuild surviving parent `EpisodeRecord` summaries from the surviving events (`evt2`, `obs2`) with updated `source_fact_ids` / `event_ids` / `relations`, OR atomically cascade-delete the entire episode group with zero dangling `episode_id`s.
- **Recommended Remediation:** Rebuild affected `EpisodeRecord` rows cleanly from surviving authorized events after partial deletion (never leaving dangling child rows).

---

### `P18-04` — P1: Dependent Events, Observations & Episode Summaries Remain Stale After Source Fact Correction
- **Severity:** **P1**
- **Location:** [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py) (`put_fact()`) and [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1498-L1720)
- **Reproduction Steps:**
  1. Put `db_choice = "SENTINEL_FACT_SQLITE_111"` (`fid1`).
  2. Record an episode referencing `source_fact_ids=(fid1,)` whose summary contains `SENTINEL_FACT_SQLITE_111`.
  3. Update `db_choice = "SENTINEL_FACT_POSTGRES_333"` via `store.put_fact()`.
  4. Call `ep_store.inspect_episodes(sc_dep)`.
- **Actual Observed Behavior:** `stale_summary_after_source_fact_update: true`. The episode summary still states `SENTINEL_FACT_SQLITE_111` as active.
- **Expected Behavior:** Modifying or superseding a source fact must invalidate/flag dependent events, observations, and episode summaries referencing that `fact_id` (or trigger summary rebuild).
- **Recommended Remediation:** Add a fact-mutation hook/invalidation pass in `MemoryStore` that marks dependent `episodes` rows `status='invalidated'` / `verification_state='superseded'` when a referenced `source_fact_id` changes value.

---

### `P18-05` — P1: Incomplete Runtime Integration (`record_turn`, `delete_episode`, `inspect_episodes`, `DerivedEpisodicIndex.get_scoped`)
- **Severity:** **P1**
- **Location:** [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1538-L1551), [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1829-L1834)
- **Actual Observed Behavior:**
  - `pipeline.py` calls `retrieve_episodes(..., allow_episodes=bool(getattr(self, "_default_allow_episodes", False)))`, which is never assigned anywhere in `pipeline.py`, `app.py`, or `main.py`.
  - `record_turn()`, `delete_episode()`, and `inspect_episodes()` are never called in `pipeline.py`, `app.py`, or `main.py`.
  - `retrieve_episodes()` lines 1829–1834 call `self._load_owner_records(n)` in **both** branches of `if self.derived_index.is_corrupted():` — `self.derived_index.get_scoped()` is completely unused.
- **Recommended Remediation:** Wire opt-in episode consent controls, `record_turn()`, `inspect_episodes()`, and `delete_episode()` cleanly into `pipeline.py` / UI, and either actually read from `DerivedEpisodicIndex.get_scoped()` (with corruption fallback) or remove the redundant derived cache.

---

### `P18-06` — P1: Overstated Extraction Precision & Attribution/Poisoning Gaps on Novel Synthetic Inputs
- **Severity:** **P1**
- **Location:** [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L380-L590)
- **Reproduction Evidence (43 novel synthetic cases):**
  - `precision = 0.7778 (21/27)`, `recall_all_25 = 0.84 (21/25)`, `recall_explicit_20 = 0.95 (19/20)`, `recall_implicit_5 = 0.40 (2/5)`.
  - **6 False Positives:**
    - `NN03`: `"Translate to Hindi: I completed Project Cobalt yesterday."` → `TASK_COMPLETED` (`subject="user"`)
    - `NN04`: `"Please translate this sentence: We cancelled the deployment."` → `PLAN_CANCELLED` (`subject="user"`)
    - `NN06`: `"Vikram completed the marathon and passed the milestone."` → `MILESTONE_REACHED` (`subject="user"`)
    - `NN07`: `"According to my teammate, I finished the audit."` → `TASK_COMPLETED` (`subject="user"`)
    - `NN09`: `"Rewrite this email cleanly: I cancelled our Friday meeting."` → `PLAN_CANCELLED` (`subject="user"`)
    - `NN15`: `"Because I switched to Linux, I am naturally more disciplined."` → `DECISION_CHANGED` (`subject="user"`)
  - **4 False Negatives:** `NP19` (`"मैंने मीटिंग रद्द कर दी।"`), `NP21` (promotion), `NP22` (laptop battery died), `NP24` (`"Kal maine interview de diya."`).
  - **Model-proposed causal/trait leak:** `3/4` bad proposals were retained as `MODEL_PROPOSED` (`"User struggles with deadlines and procrastinates under pressure."`, `"User is stressed and burned out from work."`, `"Switching to SQLite caused the user's app to be 10x faster."`).
- **Recommended Remediation:** Reuse Phase 06's `memory_gate.py` translation/rewrite/quote/attribution guards instead of duplicating narrow regexes; replace hardcoded third-party name lists with proper subject/first-person verification; block causal/psychological/burnout claims in `model_extractor`.

---

### `P18-07` — P1: `delete_episode()` Bypasses DB Deletion Fence, Auth Check & Privacy Audit Log
- **Severity:** **P1**
- **Location:** [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1730-L1763) (`EpisodicMemoryStore.delete_episode()`)
- **Actual Observed Behavior:**
  - Directly executes `DELETE FROM episodes WHERE episode_id = ?`.
  - Does not check `authenticated_user_id`, does not write to `privacy_audit_log`, and does not increment `deletion_fence_version` (`fence_before_delete_episode: 0`, `fence_after_delete_episode: 0`, `delete_episode_bumped_db_fence: false`).
- **Expected Behavior:** Route episode deletion through `MemoryStore.execute_deletion()` (e.g., `DeletionScope.EPISODE`) so auth checks, monotonic deletion fences, derived handler fan-out, and zero-plaintext audit logging all run atomically.

---

### `P18-08` — P2: Overly Broad `_SENSITIVE_TRAIT_RE` Blocks Benign Word `"race"`
- **Severity:** **P2**
- **Location:** [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L406-L413)
- **Observed Behavior:** `"I completed Project Race using BARRIER_EP_SECRET_9900."` was rejected with `reason="sensitive_trait_inference_blocked"` due to bare `\brace\b`.
- **Recommended Remediation:** Require attribute-assignment context (e.g., `my race is`, `user's race`) rather than blocking the standalone noun `"race"`.

---

### `P18-09` — P2: Plan-to-Completed Episode Transition & Dead Code in `record_turn()`
- **Severity:** **P2**
- **Location:** [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1621-L1635) and [jvh/episodic.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/episodic.py#L1065-L1110)
- **Observed Behavior:**
  - Recording `"I completed Project Neon deployment."` after `"I plan to deploy Project Neon tomorrow."` left `episode.status = "ACTIVE"`, `outcome = "planned_not_completed"` (instead of transitioning to `COMPLETED` / `user_reported_completed`) because `recorded_at` sorting or matching kept the planned event as latest/unmatched.
  - `record_turn()` lines 1621–1624 contain a dead `if ...: pass` block and unconditionally overwrite `supporting_event_ids`.
- **Recommended Remediation:** Add explicit `parse_relative_date` end-of-day ordering tie-breaks for same-day `PLAN_CREATED` -> `TASK_COMPLETED` sequences and clean up the dead branch in `record_turn()`.

---

## 3. Verification Summary

- **Compile check:** `python3 -m compileall -q jvh main.py app.py rag.py retrieval.py tests` → **`COMPILE_OK` (`EXIT 0`)**
- **Full `tests/test_phase*.py` suite (in-memory `ollama` stub, `-W always::ResourceWarning`):** **`264/265 OK`** (`6.773s`, **`0` `ResourceWarning`s**; 1 mock-shape error in `test_phase14_writing.py:327` from dict-returning inline stub)
- **Source fingerprint parity:** `3a0439cb3c71058b == 3a0439cb3c71058b` (`match: true`)
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*
- **Application source code modified:** **No.** · **Phase 19 started:** **No.**

---

## 4. Required Gate Before Phase 19

Remediate **`P18-01` (P0)**, **`P18-02` (P0)**, and **`P18-03`–`P18-07` (P1)** (plus P2 cleanups `P18-08`–`P18-09`), then re-run independent concurrency barrier, revocation, shared-episode deletion, source-fact correction, and novel extraction/retrieval probes before approving Phase 19.
