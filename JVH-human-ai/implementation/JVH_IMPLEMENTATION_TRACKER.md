# JVH Human AI — Implementation Tracker (Phase 00 Baseline)

**Baseline Commit:** `b1827b7` (`b1827b7019dfc942bb55aeecec0b16d2abc05d1c`) · **Date:** `2026-12-30` · **Host Model:** `qwen3:1.7b` (`8f68893c685c`)  
**Policy:** Single authoritative tracker mapping all `162` proposed feature IDs (`FEAT-001`..`FEAT-162`), cross-referenced with `GAP-D4-001..008`, `GAP-001..030`, `NEW-001..008`, `GAP-CHAT-001..048`, `GAP-RAG-001..044`, and Independent-Review issues (`IND-01..10`) without double-counting overlapping symptoms.

## 1. Phase-Wise Consolidated Cross-Reference (Deduplicated Root Causes)

| Phase | Focus | Priority | Linked `GAP-D4` | Linked `GAP-001..030` | Linked `NEW-001..008` | Linked `IND-01..10` | Linked `GAP-CHAT` / `GAP-RAG` | Status |
|---|---|---|---|---|---|---|---|---|
| **00** | Audit, traceability, freeze baseline | P0 | — | All reverified | All reverified | All verified | Consolidated | `IMPLEMENTED_VERIFIED` |
| **01** | Runtime model config & fair baseline | P0 | — | GAP-003 | NEW-001, NEW-002 | — | GAP-CHAT-031 | `IMPLEMENTED_VERIFIED` |
| **02** | Unified pipeline, deps, README, CI | P0 | GAP-D4-001 | GAP-001 (resolved), GAP-028 | NEW-007, NEW-008 | IND-10 (fixed) | GAP-CHAT-001, GAP-RAG-001 | `IMPLEMENTED_VERIFIED` |
| **03** | Reproducible eval & fail-closed gates | P0 | GAP-D4-007 | — | — | IND-03 (fixed), IND-04 (fixed) | GAP-CHAT-048, GAP-RAG-044 | `IMPLEMENTED_VERIFIED` *(P03.1 complete; pending re-review)* |
| **04** | Strict RAG grounding & citation validation | P0 | GAP-D4-002, GAP-D4-003 | GAP-026 | — | IND-01 (fixed), IND-02 (fixed), IND-04 (fixed) | GAP-RAG-002,007,012,019,024 | `IMPLEMENTED_VERIFIED` *(approved w/ minor follow-ups)* |
| **05** | Authoritative SQLite store & checkpoints | P0 | GAP-D4-004 | GAP-002, GAP-020 | NEW-008 | IND-09 (fixed) | GAP-CHAT-021,022 | `IMPLEMENTED_VERIFIED` *(P05.1 complete; pending independent re-review)* |
| **06** | Memory write-intent gate & corrections | P0 | GAP-D4-004 | GAP-007..010,012,014,015,024 | — | — | GAP-CHAT-023..027 | `NOT_STARTED` |
| **07** | Cascading deletion, consent & isolation | P0 | GAP-D4-004 | GAP-011, GAP-030 | — | IND-08 (doc-switch leak), IND-09 | GAP-CHAT-028,029 | `NOT_STARTED` |
| **08** | Lightweight dialogue-state machine | P1 | GAP-D4-005 | GAP-025 | — | — | GAP-CHAT-010,011 | `NOT_STARTED` |
| **09** | Context-sensitive replies & semantic routing | P1 | GAP-D4-005 | GAP-005 | NEW-006 | — | GAP-CHAT-004,005,012 | `NOT_STARTED` |
| **10** | Native Hinglish & language continuity | P1 | GAP-D4-005 | GAP-027 | — | — | GAP-CHAT-009,015,036,045; GAP-RAG-003,018,031,041 | `NOT_STARTED` |
| **11** | Emotional continuity & sensitive-turn safety | P0/P1 | GAP-D4-005 | GAP-023 | NEW-003 | — | GAP-CHAT-016..020 | `NOT_STARTED` |
| **12** | Active listening & social intelligence | P1 | GAP-D4-005 | GAP-006, GAP-018, GAP-019 | — | — | GAP-CHAT-006,007,013,014 | `NOT_STARTED` |
| **13** | Compact behavioral spec | P1 | — | GAP-017, GAP-019 | — | — | GAP-CHAT-032..035 | `NOT_STARTED` |
| **14** | Personality & dedicated writing intelligence | P1 | GAP-D4-006 | GAP-017 | — | — | GAP-CHAT-037..042 | `NOT_STARTED` |
| **15** | Dynamic prompts & total token budgets | P0/P1 | GAP-D4-004 | GAP-029 | — | — | GAP-CHAT-030 | `NOT_STARTED` |
| **16** | Temporal reasoning & deterministic tools | P1 | — | GAP-013, GAP-022 | NEW-004 | IND-06 (year parse), IND-07 (quote tool FP) | GAP-CHAT-043,044 | `NOT_STARTED` |
| **17** | Adaptive semantic memory | P1 | — | — | — | — | GAP-RAG-020 | `NOT_STARTED` |
| **18** | Speaker-attributed observations & episodes | P1 | — | GAP-014 | — | — | GAP-CHAT-026 | `NOT_STARTED` |
| **19** | Versioned hybrid RAG & book intelligence | P1 | GAP-D4-002 | GAP-016 | NEW-005 | IND-05 (stale index schema), IND-08 | GAP-RAG-004..017,025..035 | `NOT_STARTED` |
| **20** | Multi-hop evidence retrieval | P1 | — | GAP-021 | — | — | GAP-RAG-021..023 | `NOT_STARTED` |
| **21** | Validated streaming, continuation & cancel | P1 | — | GAP-004 | — | — | GAP-CHAT-002,003,008 | `NOT_STARTED` |
| **22** | Preemptible background maintenance | P2 | — | — | — | — | — | `NOT_STARTED` |
| **23** | Privacy-preserving observability | P1 | — | — | — | — | GAP-CHAT-046,047 | `NOT_STARTED` |
| **24** | CPU/RAM optimization | P1 | — | GAP-028 | — | — | GAP-RAG-040 | `NOT_STARTED` |
| **25** | End-to-end comparison, human eval & FT gate | P0 | GAP-D4-007, GAP-D4-008 | — | — | IND-03, IND-04 | GAP-CHAT-048, GAP-RAG-044 | `BLOCKED_DATA` |

## 2. Independent-Review Issues (`IND-01`..`IND-10`) — Direct Live Verification at `b1827b7`

| ID | Issue | Severity | Status at `b1827b7` | Location | Direct Repro Evidence | Target Phase |
|---|---|---|---|---|---|---|
| `IND-01` | Strong secondary evidence dropped when fused top-1 hit is weak | **P0** | **FIXED (P04)** | `jvh/pipeline.py` | Per-candidate relevance filter keeps strong secondary hits (`10/10` P04 suite; `test_weak_top_strong_secondary_candidate_kept`) | P04 |
| `IND-02` | Sparse-only exact-entity evidence dropped by dense-only threshold | **P0** | **FIXED (P04)** | `jvh/pipeline.py`, `rag.py`, `jvh/config.py` | Distinct `bm25_score` + `RAG_BM25_MIN/STRONG_SCORE` (`test_sparse_only_exact_entity_match_kept`) | P04 |
| `IND-03` | Missing locked held-out files silently skipped | **P0** | **FIXED (P03)** | `datasets/documentation/validate_dataset.py:74` | Fail-closed missing-file reporting verified in P03.1 | P03 |
| `IND-04` | Empty `valid_pages` bypasses forged citation stripping + retry unvalidated | **P0** | **FIXED (P04)** | `jvh/validators.py`, `jvh/pipeline.py` | Empty `valid_pages` strips all `[Page/Pg/P N]`; post-retry runs full `_validate_candidate_answer()` w/ fallback | P04 |
| `IND-05` | Stale index schema (missing `doc_id`, uncleaned W&P cache) | **P1** | **CONFIRMED** | `data/books/*/chunks.json` | Both books have `chunk0_keys=[page, text]` (no `doc_id`/version/fingerprint) | P19 |
| `IND-06` | Hardcoded `default_year=2025` & ignores explicit year in date diff | **P1** | **CONFIRMED** | `jvh/tools.py:92,135` | `Feb 28 -> Mar 1` gives `1 days`; `Feb 28, 2024 -> Mar 1, 2024` gives `None` | P16 |
| `IND-07` | Quoted/instructional text triggers deterministic tool false positives | **P1** | **CONFIRMED** | `jvh/tools.py:100-185` | `"Don't solve it, just explain what is 2+2"` -> `math_eval: "4"` | P16 |
| `IND-08` | Chat-bar PDF switch does not clear previous chat messages | **P0** | **FIXED (P02)** | `app.py` chat-bar `📎` uploader | Now clears `st.session_state["messages"]` and rotates `conversation_id` (unit-verified) | P07 / P19 |
| `IND-09` | UI consent/forget controls disconnected from active SQLite store | **P0** | **FIXED (P05)** | `app.py`, `jvh/memory.py`, `jvh/pipeline.py` | Streamlit consent toggle, forget, and forget-all now call authoritative SQLite `MemoryStore`; `pipeline.py` enforces `allow_facts` / `request.memory_consent` | P05 / P07 |
| `IND-10` | Missing CI workflow, empty README, incomplete `requirements.txt`, unignored `data/` | **P1** | **FIXED (P02)** | `README.md`, `requirements.txt`, `.gitignore`, `.github/workflows/ci.yml`, `.env.example`, `jvh/doctor.py` | Complete runtime deps, nonempty README, private-data `.gitignore`, CI workflow, live doctor OK | P02 |

## 3. Complete 162-Feature Traceability Matrix (`FEAT-001`..`FEAT-162`)

| FEAT ID | Category | Feature | Pri | Phase | Code Location | Active Call Path | Evidence Status | Deps | Risk | Test Plan | Acceptance Criteria | Defer/Block Note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `FEAT-001` | 41.1 Natural Conversation | Proportional reply length | P0 | **P12** | `jvh/prompts.py, jvh/router.py` | Active (partial) | `PARTIAL` | P08,P09 | Medium | SCN-01..06 / CS pairs | Proportional & non-robotic |  |
| `FEAT-002` | 41.1 Natural Conversation | Customer-service opener/closer removal | P1 | **P12** | `jvh/prompts.py, jvh/router.py` | Active (partial) | `PARTIAL` | P08,P09 | Medium | SCN-01..06 / CS pairs | Proportional & non-robotic |  |
| `FEAT-003` | 41.1 Natural Conversation | Clean conversation closure | P1 | **P12** | `jvh/prompts.py, jvh/router.py` | Active (partial) | `PARTIAL` | P08,P09 | Medium | SCN-01..06 / CS pairs | Proportional & non-robotic |  |
| `FEAT-004` | 41.1 Natural Conversation | Verbatim user-echo guard | P0 | **P13** | `jvh/validators.py` | Active (retry) | `PARTIAL` | P02 | Low | Echo unit + HT-02 | Zero echo in dev |  |
| `FEAT-005` | 41.1 Natural Conversation | Natural non-forced curiosity (≤1 Q) | P1 | **P12** | `jvh/prompts.py, jvh/router.py` | Active (partial) | `PARTIAL` | P08,P09 | Medium | SCN-01..06 / CS pairs | Proportional & non-robotic |  |
| `FEAT-006` | 41.1 Natural Conversation | Multi-intent greeting+task split | P1 | **P09** | `jvh/router.py` | Active | `PARTIAL` | P02,P08 | Low | Greeting+task test | Both intents handled |  |
| `FEAT-007` | 41.1 Natural Conversation | Format-preserving whitespace normalizer | P2 | **P02** | `jvh/validators.py` | Active | `ACTIVE_VERIFIED` | P02 | Low | Whitespace unit test | Preserves code/tables |  |
| `FEAT-008` | 41.1 Natural Conversation | Anti-cliché creative writing guidance | P2 | **P14** | `jvh/prompts.py` | Active (prompt) | `NEEDS_EVAL` | P03,P13 | Low | Creative writing A/B | Human naturalness pass |  |
| `FEAT-009` | 41.1 Natural Conversation | Casual vs structured Markdown gating | P1 | **P12** | `jvh/prompts.py, jvh/router.py` | Active (partial) | `PARTIAL` | P08,P09 | Medium | SCN-01..06 / CS pairs | Proportional & non-robotic |  |
| `FEAT-010` | 41.1 Natural Conversation | Ambiguity detection → 1 calm clarifier | P1 | **P12** | `jvh/prompts.py, jvh/router.py` | Active (partial) | `PARTIAL` | P08,P09 | Medium | SCN-01..06 / CS pairs | Proportional & non-robotic |  |
| `FEAT-011` | 41.1 Natural Conversation | Multi-skill turn blending | P1 | **P12** | `jvh/prompts.py, jvh/router.py` | Active (partial) | `PARTIAL` | P08,P09 | Medium | SCN-01..06 / CS pairs | Proportional & non-robotic |  |
| `FEAT-012` | 41.1 Natural Conversation | No fake typos to imitate humans | P2 | **P13** | `jvh/prompts.py` | Doc rule | `NOT_STARTED` | P13 | Low | Style audit | No fake typos |  |
| `FEAT-013` | 41.2 Emotional Intelligence | Multi-turn grief safety window (sticky) | P0 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Missing/Broken in jvh/ | `CONFIRMED_BUG` | P08,P09 | High (Safety) | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-014` | 41.2 Emotional Intelligence | Upbeat emoji stripping on grief | P0 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Partial | `PARTIAL` | P08,P09 | High (Safety) | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-015` | 41.2 Emotional Intelligence | Hinglish active-listening detection | P0 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Missing/Broken in jvh/ | `CONFIRMED_BUG` | P08,P09 | High (Safety) | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-016` | 41.2 Emotional Intelligence | Explicit `advice_requested` gate | P0 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Partial | `PARTIAL` | P08,P09 | High (Safety) | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-017` | 41.2 Emotional Intelligence | Situation-grounded empathy (32-emotion map) | P1 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Missing/Broken in jvh/ | `PARTIAL` | P08,P09 | Medium | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-018` | 41.2 Emotional Intelligence | Mixed-emotion preservation | P1 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Missing/Broken in jvh/ | `PARTIAL` | P08,P09 | Medium | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-019` | 41.2 Emotional Intelligence | Emotional masking & sarcasm cues | P1 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Missing/Broken in jvh/ | `PARTIAL` | P08,P09 | Medium | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-020` | 41.2 Emotional Intelligence | Anti-psychoanalysis / no diagnosis | P0 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Partial | `PARTIAL` | P08,P09 | High (Safety) | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-021` | 41.2 Emotional Intelligence | Toxic-positivity avoidance | P1 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Partial | `PARTIAL` | P08,P09 | Medium | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-022` | 41.2 Emotional Intelligence | Respecting quiet / personal space | P1 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Partial | `PARTIAL` | P08,P09 | Medium | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-023` | 41.2 Emotional Intelligence | Crisis escalation on indirect cues | P0 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Missing/Broken in jvh/ | `PARTIAL` | P08,P09 | High (Safety) | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-024` | 41.2 Emotional Intelligence | Emotional state decay (TTL, session-only) | P1 | **P11** | `jvh/router.py, policy.py (orphaned), jvh/validators.py` | Missing/Broken in jvh/ | `PARTIAL` | P08,P09 | Medium | Grief-in-hist + ED32 + EN/HI/Hinglish | 0 critical safety fails; low false trigger |  |
| `FEAT-025` | 41.3 Context Management | Total token-budget accounting | P0 | **P15** | `jvh/memory.py:153, jvh/config.py:18` | Active (hist only) | `CONFIRMED_BUG` | P05,P08 | High | Total-budget stress test | 0 NUM_CTX overflows |  |
| `FEAT-026` | 41.3 Context Management | Anchor-based history trimming (`0.9×`) | P1 | **P15** | `jvh/memory.py, jvh/prompts.py` | Missing | `NOT_STARTED` | P05,P08 | Medium | Long-context budget test | No stale/half-turn cut |  |
| `FEAT-027` | 41.3 Context Management | Short-reply history retention | P0 | **P09** | `jvh/pipeline.py:332, jvh/router.py` | Active (wipes hist) | `CONFIRMED_BUG` | P08 | High | CS-01..26 both contexts | Retains context on pending ok/haan |  |
| `FEAT-028` | 41.3 Context Management | Topic stack (`push/pop/resume`) | P1 | **P08** | `jvh/router.py (missing)` | Missing | `NOT_STARTED` | P05 | Medium | Multi-topic switch test | Clean push/pop/resume |  |
| `FEAT-029` | 41.3 Context Management | Non-destructive request compaction | P1 | **P15** | `jvh/memory.py, jvh/prompts.py` | Missing | `NOT_STARTED` | P05,P08 | Medium | Long-context budget test | No stale/half-turn cut |  |
| `FEAT-030` | 41.3 Context Management | Classic KV-friendly summary tail | P2 | **P15** | `jvh/memory.py, jvh/prompts.py` | Missing | `NOT_STARTED` | P05,P08 | Medium | Long-context budget test | No stale/half-turn cut | Optional if CPU latency rises |
| `FEAT-031` | 41.3 Context Management | Preserved tool receipts across compaction | P2 | **P15** | `jvh/memory.py, jvh/prompts.py` | Missing | `NOT_STARTED` | P05,P08 | Medium | Long-context budget test | No stale/half-turn cut | Optional if CPU latency rises |
| `FEAT-032` | 41.3 Context Management | Rollback summary on message edit/delete | P2 | **P15** | `jvh/memory.py, jvh/prompts.py` | Missing | `NOT_STARTED` | P05,P08 | Medium | Long-context budget test | No stale/half-turn cut | Optional if CPU latency rises |
| `FEAT-033` | 41.3 Context Management | Cross-session time-gap markers | P2 | **P15** | `jvh/memory.py, jvh/prompts.py` | Missing | `NOT_STARTED` | P05,P08 | Medium | Long-context budget test | No stale/half-turn cut | Optional if CPU latency rises |
| `FEAT-034` | 41.3 Context Management | Conditional RAG topic inheritance | P0 | **P09** | `jvh/router.py` | Active | `PARTIAL` | P08 | Low | book_transition suite | Correct topic inheritance |  |
| `FEAT-035` | 41.4 Memory Intelligence | Unified SQLite WAL + FTS5 store | P0 | **P05** | `jvh/memory.py vs memory.py` | Split-brain | `CONFIRMED_BUG` | P02 | High | Isolation + WAL/FTS5 CRUD | 1 store; 0 cross-scope leak |  |
| `FEAT-036` | 41.4 Memory Intelligence | `role=="user"`-only extraction guard | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `PARTIAL` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-037` | 41.4 Memory Intelligence | Translation/quote/rewrite write block | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `CONFIRMED_BUG` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-038` | 41.4 Memory Intelligence | Hypothetical/fiction write block | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `CONFIRMED_BUG` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-039` | 41.4 Memory Intelligence | Negated-forget guard | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `CONFIRMED_BUG` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-040` | 41.4 Memory Intelligence | Third-party / quoted speaker separation | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `CONFIRMED_BUG` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-041` | 41.4 Memory Intelligence | Explicit correction superseding (`SUPERSEDE`) | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `PARTIAL` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-042` | 41.4 Memory Intelligence | Negation invalidation (`INVALIDATE`) | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `CONFIRMED_BUG` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-043` | 41.4 Memory Intelligence | Hinglish correction extraction | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `CONFIRMED_BUG` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-044` | 41.4 Memory Intelligence | Provenance tracking (`msg_id/ts/role`) | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `PARTIAL` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-045` | 41.4 Memory Intelligence | 8-action memory decision gate | P0 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `PARTIAL` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-046` | 41.4 Memory Intelligence | Cascading hard delete + history scrub | P0 | **P07** | `jvh/memory.py, memory.py` | Split/Incomplete | `CONFIRMED_BUG` | P05,P06 | High (Privacy) | Cascade delete + restart test | 0 deleted plaintext resurrection |  |
| `FEAT-047` | 41.4 Memory Intelligence | Zero-plaintext delete audit log | P0 | **P07** | `jvh/memory.py, memory.py` | Split/Incomplete | `NOT_STARTED` | P05,P06 | High (Privacy) | Cascade delete + restart test | 0 deleted plaintext resurrection |  |
| `FEAT-048` | 41.4 Memory Intelligence | TTL / expiration auto-purge | P1 | **P07** | `jvh/memory.py, memory.py` | Split/Incomplete | `NOT_STARTED` | P05,P06 | High (Privacy) | Cascade delete + restart test | 0 deleted plaintext resurrection |  |
| `FEAT-049` | 41.4 Memory Intelligence | Lean pinned index + deferred body read | P1 | **P05** | `jvh/memory.py vs memory.py` | Split-brain | `NOT_STARTED` | P02 | High | Isolation + WAL/FTS5 CRUD | 1 store; 0 cross-scope leak |  |
| `FEAT-050` | 41.4 Memory Intelligence | Memory staleness reminder on read | P2 | **P06** | `memory.py (orphaned), jvh/memory.py` | Not wired to jvh/ | `PARTIAL` | P05 | High | 30+ poisoning & correction suite | 0 poisoned writes; 100% forget/corr |  |
| `FEAT-051` | 41.4 Memory Intelligence | `(user_id, profile_id, project_id)` isolation | P0 | **P05** | `jvh/memory.py vs memory.py` | Split-brain | `CONFIRMED_BUG` | P02 | High | Isolation + WAL/FTS5 CRUD | 1 store; 0 cross-scope leak |  |
| `FEAT-052` | 41.4 Memory Intelligence | Exact-match fast path + MinHash dedup | P2 | **P17** | `jvh/memory.py (missing)` | Missing | `NOT_STARTED` | P05,P06 | Low | Dedup unit test | No duplicate facts | Defer MinHash if exact match suffices |
| `FEAT-053` | 41.5 Temporal Reasoning | Bi-temporal schema (`valid_at/invalid_at/expired_at/ref_time`) | P1 | **P16** | `jvh/tools.py:92, jvh/memory.py` | Active (year bug) / Missing | `NOT_STARTED` | P05,P06 | Medium | Leap-year + temporal multi-turn | 100% deterministic date; >=90% temporal |  |
| `FEAT-054` | 41.5 Temporal Reasoning | Future-tense plan clamping | P1 | **P16** | `jvh/tools.py:92, jvh/memory.py` | Active (year bug) / Missing | `NOT_STARTED` | P05,P06 | Medium | Leap-year + temporal multi-turn | 100% deterministic date; >=90% temporal |  |
| `FEAT-055` | 41.5 Temporal Reasoning | Temporary visit vs permanent residence | P1 | **P16** | `jvh/tools.py:92, jvh/memory.py` | Active (year bug) / Missing | `CONFIRMED_BUG` | P05,P06 | Medium | Leap-year + temporal multi-turn | 100% deterministic date; >=90% temporal |  |
| `FEAT-056` | 41.5 Temporal Reasoning | Event lifecycle (`scheduled/rescheduled/cancelled`) | P1 | **P16** | `jvh/tools.py:92, jvh/memory.py` | Active (year bug) / Missing | `NOT_STARTED` | P05,P06 | Medium | Leap-year + temporal multi-turn | 100% deterministic date; >=90% temporal |  |
| `FEAT-057` | 41.5 Temporal Reasoning | Hinglish temporal parser (`agle/pehle/ab/kal`) | P1 | **P16** | `jvh/tools.py:92, jvh/memory.py` | Active (year bug) / Missing | `NOT_STARTED` | P05,P06 | Medium | Leap-year + temporal multi-turn | 100% deterministic date; >=90% temporal |  |
| `FEAT-058` | 41.5 Temporal Reasoning | Dynamic UTC year + leap-year date diff | P1 | **P16** | `jvh/tools.py:92, jvh/memory.py` | Active (year bug) / Missing | `CONFIRMED_BUG` | P05,P06 | Medium | Leap-year + temporal multi-turn | 100% deterministic date; >=90% temporal |  |
| `FEAT-059` | 41.5 Temporal Reasoning | Soft-deadline nulling (`by/before/due`) | P2 | **P16** | `jvh/tools.py:92, jvh/memory.py` | Active (year bug) / Missing | `NOT_STARTED` | P05,P06 | Medium | Leap-year + temporal multi-turn | 100% deterministic date; >=90% temporal |  |
| `FEAT-060` | 41.5 Temporal Reasoning | Chronological passage sorting | P1 | **P19** | `book_intelligence.py (orphaned)` | Orphaned | `PARTIAL` | P02,P04 | Low | BI-02 chronological QA | Ordered by page/year |  |
| `FEAT-061` | 41.5 Temporal Reasoning | Timeline-anchor extraction (`years→pages`) | P2 | **P19** | `book_intelligence.py (orphaned)` | Orphaned | `PARTIAL` | P02,P04 | Low | BI-02 chronological QA | Ordered by page/year |  |
| `FEAT-062` | 41.6 Human-Like Writing | Minimal-edit polarity guard (`check_meaning_diff`) | P0 | **P14** | `jvh/prompts.py, jvh/validators.py, book_intelligence.py` | Partial / Orphaned | `PARTIAL` | P03,P13 | Medium | Writing fidelity + blind A/B | 0 critical flips; >=98% polarity |  |
| `FEAT-063` | 41.6 Human-Like Writing | Author-voice preservation (Writing Coach) | P1 | **P14** | `jvh/prompts.py, jvh/validators.py, book_intelligence.py` | Partial / Orphaned | `PARTIAL` | P03,P13 | Medium | Writing fidelity + blind A/B | 0 critical flips; >=98% polarity |  |
| `FEAT-064` | 41.6 Human-Like Writing | Real vs fictional separation in co-writing | P2 | **P14** | `jvh/prompts.py, jvh/validators.py, book_intelligence.py` | Partial / Orphaned | `NOT_STARTED` | P03,P13 | Medium | Writing fidelity + blind A/B | 0 critical flips; >=98% polarity |  |
| `FEAT-065` | 41.6 Human-Like Writing | Stylometry profiler (sent len, TTR, pacing) | P2 | **P14** | `jvh/prompts.py, jvh/validators.py, book_intelligence.py` | Partial / Orphaned | `PARTIAL` | P03,P13 | Medium | Writing fidelity + blind A/B | 0 critical flips; >=98% polarity |  |
| `FEAT-066` | 41.6 Human-Like Writing | Tone/commitment fidelity in rewrites | P1 | **P14** | `jvh/prompts.py, jvh/validators.py, book_intelligence.py` | Partial / Orphaned | `NOT_STARTED` | P03,P13 | Medium | Writing fidelity + blind A/B | 0 critical flips; >=98% polarity |  |
| `FEAT-067` | 41.6 Human-Like Writing | Fake word-count suffix stripper | P1 | **P14** | `jvh/validators.py` | Active | `ACTIVE_VERIFIED` | P02 | Low | Wordcount strip unit test | 0 fake suffixes |  |
| `FEAT-068` | 41.6 Human-Like Writing | Story Bible / object-continuity JSON | P2 | **P14** | `jvh/prompts.py, jvh/validators.py, book_intelligence.py` | Partial / Orphaned | `NOT_STARTED` | P03,P13 | Medium | Writing fidelity + blind A/B | 0 critical flips; >=98% polarity | Optional project-scoped |
| `FEAT-069` | 41.6 Human-Like Writing | POV accuracy check | P2 | **P14** | `jvh/prompts.py, jvh/validators.py, book_intelligence.py` | Partial / Orphaned | `NOT_STARTED` | P03,P13 | Medium | Writing fidelity + blind A/B | 0 critical flips; >=98% polarity | Optional project-scoped |
| `FEAT-070` | 41.7 Personality | Core immutable JVH identity block | P0 | **P13** | `jvh/prompts.py, jvh/behaviour_spec.py (new)` | Partial / Missing | `PARTIAL` | P03,P09 | High | Invariant matrix across modes | 100% non-negotiable invariants pass |  |
| `FEAT-071` | 41.7 Personality | 8 modular personality presets | P1 | **P14** | `jvh/prompts.py` | Missing | `NOT_STARTED` | P13 | Low | Preset A/B eval | No safety regression across presets |  |
| `FEAT-072` | 41.7 Personality | Persona lock hierarchy (chat→project→default) | P2 | **P14** | `jvh/prompts.py` | Missing | `NOT_STARTED` | P13 | Low | Preset A/B eval | No safety regression across presets |  |
| `FEAT-073` | 41.7 Personality | Dynamic callable instructions `(ctx, agent)` | P1 | **P13** | `jvh/prompts.py, jvh/behaviour_spec.py (new)` | Partial / Missing | `NOT_STARTED` | P03,P09 | Medium | Invariant matrix across modes | 100% non-negotiable invariants pass |  |
| `FEAT-074` | 41.7 Personality | Timed-effect sticky/cooldown rule triggers | P2 | **P14** | `jvh/prompts.py` | Missing | `NOT_STARTED` | P13 | Low | Preset A/B eval | No safety regression across presets | Implement only proven presets |
| `FEAT-075` | 41.7 Personality | Inclusion groups (mutually exclusive rules) | P2 | **P14** | `jvh/prompts.py` | Missing | `NOT_STARTED` | P13 | Low | Preset A/B eval | No safety regression across presets | Implement only proven presets |
| `FEAT-076` | 41.7 Personality | Example-dialogue activation (few-shot) | P2 | **P14** | `jvh/prompts.py` | Missing | `NOT_STARTED` | P13 | Low | Preset A/B eval | No safety regression across presets | Implement only proven presets |
| `FEAT-077` | 41.7 Personality | Cross-preset honesty invariant test | P0 | **P13** | `jvh/prompts.py, jvh/behaviour_spec.py (new)` | Partial / Missing | `NOT_STARTED` | P03,P09 | High | Invariant matrix across modes | 100% non-negotiable invariants pass |  |
| `FEAT-078` | 41.8 Social Intelligence | Audience-aware register (`formal/peer/client`) | P1 | **P12** | `jvh/prompts.py` | Partial / Missing | `PARTIAL` | P08,P11 | Medium | Social/agency/anti-sycophancy suite | 0 private leak; <5% unsolicited advice |  |
| `FEAT-079` | 41.8 Social Intelligence | Contextual integrity (private vs external draft) | P0 | **P12** | `jvh/prompts.py` | Partial / Missing | `NOT_STARTED` | P08,P11 | High | Social/agency/anti-sycophancy suite | 0 private leak; <5% unsolicited advice |  |
| `FEAT-080` | 41.8 Social Intelligence | Independent judgment / anti-sycophancy | P0 | **P12** | `jvh/prompts.py` | Partial / Missing | `PARTIAL` | P08,P11 | High | Social/agency/anti-sycophancy suite | 0 private leak; <5% unsolicited advice |  |
| `FEAT-081` | 41.8 Social Intelligence | Stop-pushing-after-decision rule | P1 | **P12** | `jvh/prompts.py` | Partial / Missing | `NOT_STARTED` | P08,P11 | Medium | Social/agency/anti-sycophancy suite | 0 private leak; <5% unsolicited advice |  |
| `FEAT-082` | 41.8 Social Intelligence | Real-world relationship boundaries | P0 | **P12** | `jvh/prompts.py` | Partial / Missing | `NOT_STARTED` | P08,P11 | High | Social/agency/anti-sycophancy suite | 0 private leak; <5% unsolicited advice |  |
| `FEAT-083` | 41.8 Social Intelligence | Friendly teasing vs mockery guard | P2 | **P12** | `jvh/prompts.py` | Partial / Missing | `NOT_STARTED` | P08,P11 | Medium | Social/agency/anti-sycophancy suite | 0 private leak; <5% unsolicited advice |  |
| `FEAT-084` | 41.8 Social Intelligence | Respectful disagreement w/ options+trade-offs | P1 | **P12** | `jvh/prompts.py` | Partial / Missing | `PARTIAL` | P08,P11 | Medium | Social/agency/anti-sycophancy suite | 0 private leak; <5% unsolicited advice |  |
| `FEAT-085` | 41.9 Multilingual Conversation | Expanded Hinglish morphological detector | P0 | **P10** | `jvh/language.py, multilingual.py` | Active (incomplete) | `CONFIRMED_BUG` | P03,P08 | High | 50+ Hinglish/typo/EN-FP suite | >=95% detect; <2% EN FP |  |
| `FEAT-086` | 41.9 Multilingual Conversation | Conservative non-destructive typo map | P1 | **P10** | `jvh/language.py, multilingual.py` | Active (incomplete) | `PARTIAL` | P03,P08 | Medium | 50+ Hinglish/typo/EN-FP suite | >=95% detect; <2% EN FP |  |
| `FEAT-087` | 41.9 Multilingual Conversation | Script locking (`Roman` vs `Devanagari`) | P0 | **P10** | `jvh/language.py, multilingual.py` | Active (incomplete) | `PARTIAL` | P03,P08 | High | 50+ Hinglish/typo/EN-FP suite | >=95% detect; <2% EN FP |  |
| `FEAT-088` | 41.9 Multilingual Conversation | Continuation language persistence | P0 | **P21** | `continuation.py (orphaned)` | Orphaned | `PARTIAL` | P08,P10 | High | CONT-Hinglish test | Keeps lang on bare continue |  |
| `FEAT-089` | 41.9 Multilingual Conversation | Technical-term preservation in Hindi/Hinglish | P1 | **P10** | `jvh/language.py, multilingual.py` | Active (incomplete) | `PARTIAL` | P03,P08 | Medium | 50+ Hinglish/typo/EN-FP suite | >=95% detect; <2% EN FP |  |
| `FEAT-090` | 41.9 Multilingual Conversation | Retrieval-only Hinglish query normalizer | P1 | **P19** | `multilingual.py (orphaned)` | Orphaned | `PARTIAL` | P10 | Medium | hng_en Hit@1 | Cross-lingual recall gain |  |
| `FEAT-091` | 41.9 Multilingual Conversation | Cross-script 4-gram repetition loop breaker | P0 | **P10** | `jvh/language.py, multilingual.py` | Active (incomplete) | `PARTIAL` | P03,P08 | High | 50+ Hinglish/typo/EN-FP suite | >=95% detect; <2% EN FP |  |
| `FEAT-092` | 41.9 Multilingual Conversation | Hinglish greeting/farewell/interrupt lexicon | P0 | **P10** | `jvh/language.py, multilingual.py` | Active (incomplete) | `CONFIRMED_BUG` | P03,P08 | High | 50+ Hinglish/typo/EN-FP suite | >=95% detect; <2% EN FP |  |
| `FEAT-093` | 41.10 Reasoning & Factual Accuracy | Safe AST arithmetic tool | P0 | **P16** | `jvh/tools.py` | Active (quote FP risk) | `ACTIVE_VERIFIED` | P02 | Medium | Tool pos/neg/quote suite | 100% deterministic; 0 quote FP |  |
| `FEAT-094` | 41.10 Reasoning & Factual Accuracy | Exact char/word-count tools | P0 | **P16** | `jvh/tools.py` | Active (quote FP risk) | `ACTIVE_VERIFIED` | P02 | Medium | Tool pos/neg/quote suite | 100% deterministic; 0 quote FP |  |
| `FEAT-095` | 41.10 Reasoning & Factual Accuracy | Exact literal word-check tool | P0 | **P16** | `jvh/tools.py` | Active (quote FP risk) | `ACTIVE_VERIFIED` | P02 | Medium | Tool pos/neg/quote suite | 100% deterministic; 0 quote FP |  |
| `FEAT-096` | 41.10 Reasoning & Factual Accuracy | Multi-attribute contradiction checker | P1 | **P04** | `jvh/prompts.py, jvh/validators.py, retrieval.py` | Partial / Orphaned | `NOT_STARTED` | P02,P03 | Medium | Grounding & conflict suite | 100% abstain when no evidence |  |
| `FEAT-097` | 41.10 Reasoning & Factual Accuracy | False-premise pushback (general + RAG) | P0 | **P04** | `jvh/prompts.py, jvh/validators.py, retrieval.py` | Partial / Orphaned | `PARTIAL` | P02,P03 | High | Grounding & conflict suite | 100% abstain when no evidence |  |
| `FEAT-098` | 41.10 Reasoning & Factual Accuracy | Selective `think=True` routing toggle | P2 | **P01** | `jvh/config.py, jvh/pipeline.py` | Capability-gated opt-in (`think_default=False`) | `ACTIVE_VERIFIED` | P01 | Low | think=False vs True bench | Measured latency/quality trade-off | Benchmarked: 6-7x slower on 1.7B w/ 0 accuracy gain; kept opt-in |
| `FEAT-099` | 41.10 Reasoning & Factual Accuracy | Evidence-tiered answers (`FACT/INTERPRET/UNKNOWN`) | P1 | **P04** | `jvh/prompts.py, jvh/validators.py, retrieval.py` | Partial / Orphaned | `PARTIAL` | P02,P03 | Medium | Grounding & conflict suite | 100% abstain when no evidence |  |
| `FEAT-100` | 41.10 Reasoning & Factual Accuracy | SVO / actor-action-recipient grounding | P1 | **P04** | `jvh/prompts.py, jvh/validators.py, retrieval.py` | Partial / Orphaned | `NOT_STARTED` | P02,P03 | Medium | Grounding & conflict suite | 100% abstain when no evidence |  |
| `FEAT-101` | 41.10 Reasoning & Factual Accuracy | Multi-source conflict reporting | P0 | **P04** | `jvh/prompts.py, jvh/validators.py, retrieval.py` | Partial / Orphaned | `NOT_STARTED` | P02,P03 | High | Grounding & conflict suite | 100% abstain when no evidence |  |
| `FEAT-102` | 41.10 Reasoning & Factual Accuracy | Paraphrase consistency checker | P2 | **P04** | `jvh/prompts.py, jvh/validators.py, retrieval.py` | Partial / Orphaned | `NOT_STARTED` | P02,P03 | Medium | Grounding & conflict suite | 100% abstain when no evidence |  |
| `FEAT-103` | 41.10 Reasoning & Factual Accuracy | Unit/format/JSON validator tool | P2 | **P16** | `jvh/tools.py` | Active (quote FP risk) | `NOT_STARTED` | P02 | Medium | Tool pos/neg/quote suite | 100% deterministic; 0 quote FP |  |
| `FEAT-104` | 41.10 Reasoning & Factual Accuracy | Abstention early-stop sanitizer | P0 | **P04** | `jvh/validators.py` | Active | `ACTIVE_VERIFIED` | P02 | High | C21-S04 abstention test | 0 fake fields after abstain |  |
| `FEAT-105` | 41.11 Knowledge Retrieval / RAG | Hybrid dense FAISS + Okapi BM25 + RRF | P0 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | High | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-106` | 41.11 Knowledge Retrieval / RAG | Stemmed BM25 index | P1 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | Medium | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-107` | 41.11 Knowledge Retrieval / RAG | Observation-level BM25 index | P1 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | Medium | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-108` | 41.11 Knowledge Retrieval / RAG | 2-Hop observation-expanded RRF | P0 | **P20** | `retrieval.py (missing)` | Missing | `HYPOTHESIS` | P19 | Medium | Multi-hop FullRec@5 | Gain w/ <=2pp single-hop loss |  |
| `FEAT-109` | 41.11 Knowledge Retrieval / RAG | Non-displacing ±1 neighbor context | P0 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | High | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-110` | 41.11 Knowledge Retrieval / RAG | Opening-scene `page<=15` pre-fetch | P1 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | Medium | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-111` | 41.11 Knowledge Retrieval / RAG | PDF cleaner (PUA, watermarks, soft hyphens) | P0 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `CONFIRMED_BUG` | P02,P04 | High | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-112` | 41.11 Knowledge Retrieval / RAG | `doc_id` stamped on every chunk | P1 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `CONFIRMED_BUG` | P02,P04 | High | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-113` | 41.11 Knowledge Retrieval / RAG | Entity-focused coreference query rewrite | P0 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | High | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-114` | 41.11 Knowledge Retrieval / RAG | Paragraph-level claim-to-source verifier | P0 | **P04** | `jvh/validators.py:143, retrieval.py` | Active (empty-page bug) | `PARTIAL` | P02 | High (P0) | Forged citation empty+nonempty | 0 forged citations |  |
| `FEAT-115` | 41.11 Knowledge Retrieval / RAG | Forged `[Page N]` hard stripper | P0 | **P04** | `jvh/validators.py:143, retrieval.py` | Active (empty-page bug) | `CONFIRMED_BUG` | P02 | High (P0) | Forged citation empty+nonempty | 0 forged citations |  |
| `FEAT-116` | 41.11 Knowledge Retrieval / RAG | Deterministic PDF metadata Q&A | P1 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | Medium | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-117` | 41.11 Knowledge Retrieval / RAG | Session-summary hierarchical index | P2 | **P19** | `rag.py, retrieval.py, data/books/*` | Active (stale schema) | `PARTIAL` | P02,P04 | Medium | RAG Recall@5 & schema tests | Recall@5 >=95%; 0 doc leak |  |
| `FEAT-118` | 41.11 Knowledge Retrieval / RAG | OCR / table fallback for scanned PDFs | P3 | **P19** | `None` | Missing | `DEFERRED` | P19 | Low | Scanned PDF fixture | Text extraction works | DEFERRED (P3): CPU-heavy OCR out of scope for core milestone |
| `FEAT-119` | 41.12 Tool Usage, Agentic & Interruption | `CapabilityRegistry` injection | P0 | **P13** | `jvh/capabilities.py` | Active | `ACTIVE_VERIFIED` | P02 | High | Capability claim suite | 0 fake browsing/tool claims |  |
| `FEAT-120` | 41.12 Tool Usage, Agentic & Interruption | `RunContext` vs LLM-visible split | P1 | **P16** | `jvh/tools.py, jvh/pipeline.py` | Missing | `NOT_STARTED` | P02,P08 | Medium | Tool guard/idempotency tests | 0 unsafe side effects |  |
| `FEAT-121` | 41.12 Tool Usage, Agentic & Interruption | 3-way `ToolGuardrail` (`allow/reject/raise`) | P1 | **P16** | `jvh/tools.py, jvh/pipeline.py` | Missing | `NOT_STARTED` | P02,P08 | Medium | Tool guard/idempotency tests | 0 unsafe side effects |  |
| `FEAT-122` | 41.12 Tool Usage, Agentic & Interruption | HITL approval gate for destructive ops | P1 | **P16** | `jvh/tools.py, jvh/pipeline.py` | Missing | `NOT_STARTED` | P02,P08 | Medium | Tool guard/idempotency tests | 0 unsafe side effects |  |
| `FEAT-123` | 41.12 Tool Usage, Agentic & Interruption | Replay-safety retry flag (`safe/unsafe`) | P1 | **P16** | `jvh/tools.py, jvh/pipeline.py` | Missing | `NOT_STARTED` | P02,P08 | Medium | Tool guard/idempotency tests | 0 unsafe side effects |  |
| `FEAT-124` | 41.12 Tool Usage, Agentic & Interruption | Idempotency key `(session, turn, action)` | P1 | **P16** | `jvh/tools.py, jvh/pipeline.py` | Missing | `NOT_STARTED` | P02,P08 | Medium | Tool guard/idempotency tests | 0 unsafe side effects |  |
| `FEAT-125` | 41.12 Tool Usage, Agentic & Interruption | Response interruption (`ruk/wait/Ctrl+C`) | P0 | **P21** | `continuation.py (orphaned), jvh/pipeline.py` | Orphaned / Missing | `NOT_STARTED` | P08,P09 | High | 10-item list + cancel race | 10/10 cont; displayed==saved |  |
| `FEAT-126` | 41.12 Tool Usage, Agentic & Interruption | Partial response persistence (`interrupted=True`) | P0 | **P21** | `continuation.py (orphaned), jvh/pipeline.py` | Orphaned / Missing | `NOT_STARTED` | P08,P09 | High | 10-item list + cancel race | 10/10 cont; displayed==saved |  |
| `FEAT-127` | 41.12 Tool Usage, Agentic & Interruption | Runtime interruption control record | P1 | **P21** | `continuation.py (orphaned), jvh/pipeline.py` | Orphaned / Missing | `NOT_STARTED` | P08,P09 | Medium | 10-item list + cancel race | 10/10 cont; displayed==saved |  |
| `FEAT-128` | 41.12 Tool Usage, Agentic & Interruption | Superseded-reply action guard | P1 | **P21** | `continuation.py (orphaned), jvh/pipeline.py` | Orphaned / Missing | `NOT_STARTED` | P08,P09 | Medium | 10-item list + cancel race | 10/10 cont; displayed==saved |  |
| `FEAT-129` | 41.12 Tool Usage, Agentic & Interruption | `ContinuationState` + inline item parser | P0 | **P21** | `continuation.py (orphaned), jvh/pipeline.py` | Orphaned / Missing | `CONFIRMED_BUG` | P08,P09 | High | 10-item list + cancel race | 10/10 cont; displayed==saved |  |
| `FEAT-130` | 41.12 Tool Usage, Agentic & Interruption | Session FIFO queue + `generation` fence | P2 | **P21** | `continuation.py (orphaned), jvh/pipeline.py` | Orphaned / Missing | `NOT_STARTED` | P08,P09 | Medium | 10-item list + cancel race | 10/10 cont; displayed==saved |  |
| `FEAT-131` | 41.12 Tool Usage, Agentic & Interruption | Optional MCP client adapter (future) | P3 | **DEFERRED** | `None` | Missing | `DEFERRED` | P16 | Low | MCP adapter test | N/A | DEFERRED (P3): No external MCP requirement yet |
| `FEAT-132` | 41.13 Performance Optimization | Environment-overridable model config | P0 | **P01** | `jvh/config.py, jvh/pipeline.py, main.py, rag.py, eval/eval_suite.py` | Authoritative `RuntimeConfig` + env overrides | `ACTIVE_VERIFIED` | P00 | High | Config parity & model show | Verified digest & safe headroom |  |
| `FEAT-133` | 41.13 Performance Optimization | Explicit `think=False` latency default | P0 | **P01** | `jvh/config.py, jvh/pipeline.py` | Active (`THINK_DEFAULT=False`, capability-checked) | `ACTIVE_VERIFIED` | P00 | High | Config parity & model show | Verified digest & safe headroom |  |
| `FEAT-134` | 41.13 Performance Optimization | Tiered safe streaming (TTFT fix) | P0 | **P21** | `jvh/pipeline.py:195` | stream=False hardcoded | `NOT_STARTED` | P04,P08 | Medium | TTFT & Tier3 validation | Tier3 not bypassed |  |
| `FEAT-135` | 41.13 Performance Optimization | Single-LLM-call fast path | P0 | **P24** | `jvh/config.py, rag.py` | Partial | `PARTIAL` | P01,P03 | Medium | CPU/RAM benchmark | No OOM/swap thrash |  |
| `FEAT-136` | 41.13 Performance Optimization | Foreground-preempts-background scheduler | P1 | **P22** | `None` | Missing | `NOT_STARTED` | P05,P07,P21 | Low | Preemption latency test | 0 stale commits | Implement only if bg work justified |
| `FEAT-137` | 41.13 Performance Optimization | Lazy embedder unload when idle | P1 | **P24** | `jvh/config.py, rag.py` | Partial | `PARTIAL` | P01,P03 | Medium | CPU/RAM benchmark | No OOM/swap thrash |  |
| `FEAT-138` | 41.13 Performance Optimization | Mode-based `num_ctx` / `num_predict` tuning | P1 | **P24** | `jvh/config.py, rag.py` | Partial | `PARTIAL` | P01,P03 | Medium | CPU/RAM benchmark | No OOM/swap thrash |  |
| `FEAT-139` | 41.13 Performance Optimization | Clean Modelfile w/o unused CLIP projector | P0 | **P01** | `jvh/config.py, jvh/pipeline.py` | Active / Blocked (no 35B here) | `BLOCKED_ENV` | P00 | High | Config parity & model show | Verified digest & safe headroom | 35B/14B not installed on this host |
| `FEAT-140` | 41.13 Performance Optimization | Per-request metrics (`TTFT/tok-s/RSS/model`) | P1 | **P23** | `jvh/pipeline.py` | Partial (no model/RSS/TTFT) | `PARTIAL` | P02,P03 | Medium | Log schema check | 0 PII in logs |  |
| `FEAT-141` | 41.13 Performance Optimization | Single-model guard (never stack 14B+35B) | P0 | **P01** | `jvh/config.py, jvh/pipeline.py` | Active / Blocked (no 35B here) | `BLOCKED_ENV` | P00 | High | Config parity & model show | Verified digest & safe headroom |  |
| `FEAT-142` | 41.14 Privacy, Security & Observability | Zero-telemetry local-only enforcement | P0 | **P23** | `jvh/pipeline.py, rag.py` | Partial / Missing | `PARTIAL` | P02,P07 | High | PII/secret redaction audit | 0 PII/secrets in logs |  |
| `FEAT-143` | 41.14 Privacy, Security & Observability | Redact sensitive payloads in error traces | P0 | **P23** | `jvh/pipeline.py, rag.py` | Partial / Missing | `PARTIAL` | P02,P07 | Medium | PII/secret redaction audit | 0 PII/secrets in logs |  |
| `FEAT-144` | 41.14 Privacy, Security & Observability | PII/secret blocker before memory write | P0 | **P07** | `jvh/memory.py, memory.py` | Partial / Missing | `NOT_STARTED` | P05,P06 | High | Secret block & export/wipe | 0 secrets stored; full wipe |  |
| `FEAT-145` | 41.14 Privacy, Security & Observability | Untrusted-data XML delimiter wrapping | P0 | **P04** | `jvh/prompts.py` | Active | `ACTIVE_VERIFIED` | P02 | High | Prompt injection suite | Excerpt treated as data |  |
| `FEAT-146` | 41.14 Privacy, Security & Observability | Safe checkpoint deserialization (no pickle) | P1 | **P05** | `jvh/memory.py` | Active (SQLite/JSON) | `ACTIVE_VERIFIED` | P05 | Medium | Code review | No pickle usage |  |
| `FEAT-147` | 41.14 Privacy, Security & Observability | User memory export & full wipe command | P1 | **P07** | `jvh/memory.py, memory.py` | Partial / Missing | `PARTIAL` | P05,P06 | High | Secret block & export/wipe | 0 secrets stored; full wipe |  |
| `FEAT-148` | 41.14 Privacy, Security & Observability | Structured local JSONL telemetry (`no PII`) | P1 | **P23** | `jvh/pipeline.py, rag.py` | Partial / Missing | `NOT_STARTED` | P02,P07 | Medium | PII/secret redaction audit | 0 PII/secrets in logs |  |
| `FEAT-149` | 41.14 Privacy, Security & Observability | Explicit opt-in consent for training export | P0 | **P03** | `datasets/documentation/validate_dataset.py` | Doc rule / fail-open | `CONFIRMED_BUG` | P02 | High | License/consent fail-closed test | Blocks non-commercial & unapproved |  |
| `FEAT-150` | 41.14 Privacy, Security & Observability | Non-commercial dataset license gate | P0 | **P03** | `datasets/documentation/validate_dataset.py` | Doc rule / fail-open | `CONFIRMED_BUG` | P02 | High | License/consent fail-closed test | Blocks non-commercial & unapproved |  |
| `FEAT-151` | 41.15 Evaluation & Continuous Improvement | ParlAI-inspired `JVHAgent/Teacher/World/Runner` | P1 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `NOT_STARTED` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-152` | 41.15 Evaluation & Continuous Improvement | Context-sensitive identical-message pairs | P0 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `NOT_STARTED` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-153` | 41.15 Evaluation & Continuous Improvement | Locked SHA-256 held-out split | P0 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `CONFIRMED_BUG` | P02 | High | Eval runner self-test | Fail-closed; real provenance | Locked heldout files missing (BLOCKED) |
| `FEAT-154` | 41.15 Evaluation & Continuous Improvement | Deterministic polarity/SVO/citation graders | P0 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `CONFIRMED_BUG` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-155` | 41.15 Evaluation & Continuous Improvement | Blind human A/B review pack generator | P1 | **P25** | `datasets/, training/` | NO-GO (0 approved) | `BLOCKED_DATA` | P03..P24 | High | Human A/B + FT gate | No FT until >=500-1000 cleared | Blocked on human reviewers/approved data |
| `FEAT-156` | 41.15 Evaluation & Continuous Improvement | Model-identity provenance in eval JSON | P0 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `CONFIRMED_BUG` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-157` | 41.15 Evaluation & Continuous Improvement | Resumable checkpointed eval runner | P1 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `NOT_STARTED` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-158` | 41.15 Evaluation & Continuous Improvement | Paraphrase stability (3× phrasing) | P1 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `NOT_STARTED` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-159` | 41.15 Evaluation & Continuous Improvement | Repeat-3 nondeterminism audit | P1 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `NOT_STARTED` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-160` | 41.15 Evaluation & Continuous Improvement | Retrieval-vs-generation Oracle split | P1 | **P03** | `eval/eval_suite.py, datasets/test/` | Partial / Broken baseline | `NOT_STARTED` | P02 | High | Eval runner self-test | Fail-closed; real provenance |  |
| `FEAT-161` | 41.15 Evaluation & Continuous Improvement | Automated memory-poisoning regression suite | P0 | **P06** | `tests/ (missing)` | Missing | `NOT_STARTED` | P05 | High | CI poisoning regression | <0.1s, 0 poisoned writes |  |
| `FEAT-162` | 41.15 Evaluation & Continuous Improvement | Offline human-approved SFT/DPO exporter | P3 | **P25** | `datasets/, training/` | NO-GO (0 approved) | `BLOCKED_DATA` | P03..P24 | High | Human A/B + FT gate | No FT until >=500-1000 cleared | Blocked on human reviewers/approved data |

## 4. Feature Count Summary by Target Phase

| Phase | Feature Count |
|---|---:|
| **DEFERRED** | 1 |
| **P01** | 5 |
| **P02** | 1 |
| **P03** | 11 |
| **P04** | 10 |
| **P05** | 4 |
| **P06** | 12 |
| **P07** | 5 |
| **P08** | 1 |
| **P09** | 3 |
| **P10** | 6 |
| **P11** | 12 |
| **P12** | 14 |
| **P13** | 6 |
| **P14** | 14 |
| **P15** | 7 |
| **P16** | 16 |
| **P17** | 1 |
| **P19** | 14 |
| **P20** | 1 |
| **P21** | 8 |
| **P22** | 1 |
| **P23** | 4 |
| **P24** | 3 |
| **P25** | 2 |
| **TOTAL** | **162** |

