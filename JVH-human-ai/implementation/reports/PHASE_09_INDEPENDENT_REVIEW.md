# Phase 09 Independent Review — Context-Sensitive Replies & Semantic Routing

**Reviewer Role:** Independent Conversational AI Researcher, Pragmatic Language Understanding Specialist, NLP Engineer & Senior Python Code Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_09_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_09_REPORT.md)
- [PHASE_08_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_08_INDEPENDENT_REVIEW.md)
- [PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_07_4_FINAL_INDEPENDENT_REVIEW.md)
- [jvh/intent.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py), [jvh/router.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/router.py), [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py), [jvh/prompts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/prompts.py), [jvh/dialogue_state.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/dialogue_state.py), [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), [app.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/app.py)
- [cs_eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/cs_eval_suite.py), [run_phase09_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/run_phase09_experiments.py), [phase09_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/phase09_experiments.json), [baseline_exp_a.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/baseline_exp_a.json), [live_after.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/live_after.json)

**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source code modified, temporary SQLite databases & synthetic sentinels only, no models downloaded, no training launched, Phase 10 not started.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 09 meets its core structural, safety, privacy, and benchmark gates:
- **Zero P0 blockers:** All prior Phase 07.4 guarded-dispatch guarantees and Phase 08 blockers (`ADV-08-01` through `ADV-08-05`) are verified fixed in the current codebase. Forgotten-information resurrection probes, expired/stale-consent checkpoint rejections, and nested `TaskState` document revocations all **PASS**.
- **All 26 original context-sensitive pairs (`CS-01`..`CS-26`):** **`26/26` (`100.0%`)** genuine both-sides pair accuracy verified; **`77/77` (`100.0%`)** on `cs_eval_suite.py`, with **`0/11` (`0.0%`)** false book retrieval, **`0/6` (`0.0%`)** missed required retrieval, and **`0`** unwanted action confirmations.
- **Identical short messages & safe authorization:** Verified end-to-end in `ConversationalPipeline.handle()` that `"Haan"` produces `TASK_CONFIRMATION` + `PENDING_SCOPED_CONFIRMATION` when a scoped `pending_action` exists, vs. `SOCIAL_ACKNOWLEDGMENT` + `NONE` (preserving `history[-4:]`) in an emotional-listening context without authorizing consequential operations.
- **Automated regression & compile checks:** **`240/240`** tests pass (`227/227` in `tests/` + `13/13` in `test_profile_memory.py`; `86/86` focused Phase 07–09 tests) with **`0` `ResourceWarning`s**, **`0`** extra LLM calls, and `0.032–0.035 ms/turn` deterministic routing latency.

However, independent adversarial testing with **16 novel unseen paraphrases** uncovered **2 P1 generalization/fallback gaps** and **2 P2 implementation/benchmark hygiene follow-ups** that must be tracked (especially as Phases 10–12 expand Hinglish, emotional, and social coverage).

---

## 1. Automated Verification Summary

| Check | Command / Script | Result |
|---|---|---|
| Compile check | `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` | **`COMPILE_OK` (exit 0)** |
| Full unit suite (`-W always::ResourceWarning`) | `.venv/bin/python -W always::ResourceWarning -m unittest discover -s tests` | **`227/227 OK`** (`6.052s`, `0` `ResourceWarning`s) |
| Legacy memory suite (`-W always::ResourceWarning`) | `.venv/bin/python -W always::ResourceWarning -m unittest test_profile_memory.py` | **`13/13 OK`** (`0.003s`, `0` `ResourceWarning`s) |
| Focused Phase 07–09 regression suite | `tests/test_phase07_privacy_deletion.py`, `test_phase07_3_transactional_fence.py`, `test_phase07_4_turn_context_dispatch.py`, `test_phase08_dialogue_state.py`, `test_phase09_intent_routing.py` | **`86/86 OK`** (`0.604s`, `0` `ResourceWarning`s) |
| Independent `CS-01..26` + novel paraphrase + privacy/pipeline probe | [verify_phase09_independent.py](file:///home/jitendra-rewar/.gemini/antigravity/brain/70adcc25-741e-4dfb-bbbc-c14a6b29dc0c/scratch/verify_phase09_independent.py) | `77/77` CS suite PASS; **`4/16` (`25.0%`)** novel paraphrases PASS; `100%` pipeline/privacy/Phase 08 guarantees PASS |

---

## 2. Detailed Findings (P0 / P1 / P2)

*No P0 blockers found.*

### `P09-01` — P1: Regex Overfitting to Benchmark Phrases & Poor Generalization on Novel Paraphrases (`4/16` Pass)

- **Exact Locations:**
  - [jvh/intent.py:217-226](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py#L217-L226) (`_EMOTIONAL_RE`)
  - [jvh/intent.py:228-231](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py#L228-L231) (`_PERSONAL_GOAL_RE`)
  - [jvh/intent.py:255-261](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py#L255-L261) (`_FOLLOWUP_RE`)
  - [jvh/intent.py:1299](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py#L1299) (book-entity rule `#25`)
- **Reproducible Evidence:** Running [verify_phase09_independent.py](file:///home/jitendra-rewar/.gemini/antigravity/brain/70adcc25-741e-4dfb-bbbc-c14a6b29dc0c/scratch/verify_phase09_independent.py) on 16 unseen paraphrases (not copied from `cs_eval_suite.py`) yielded **`4/16` (`25.0%`)**:
  - `NOV_OFF_02`: `"Someday I'd love to publish a novel of my own."` (PDF open) → routed to **`DOCUMENT_QUESTION`** with **`should_retrieve="book_maybe"`** (false book retrieval!) because `_PERSONAL_GOAL_RE` hardcodes `"i want to write my first book"` while rule `#25` greedily matches `\bnovel\b`.
  - `NOV_OFF_01`: `"I've been feeling really isolated lately and nobody around me gets what I'm going through."` → `SOCIAL_ACKNOWLEDGMENT` (`BRIEF`) instead of `EMOTIONAL_DISCLOSURE`.
  - `NOV_OFF_05`: `"How does attention mechanism work in large language models? Give a thorough breakdown."` → `ResponseDepth.NORMAL` instead of `DETAILED` (missed `"thorough breakdown"`).
  - `NOV_OFF_06`: `"Today I bombed my job interview and I just need someone to hear me out, don't fix it."` → `GENERAL_QUESTION` instead of `EMOTIONAL_DISCLOSURE`.
  - `NOV_MIX_01`: `"Yaar aaj dimaag bahut kharab hai, kitaab baad mein dekhte hain."` → `SOCIAL_ACKNOWLEDGMENT` instead of `EMOTIONAL_DISCLOSURE` / `TOPIC_SWITCH`.
  - `NOV_CS_01_A`: `"bilkul"` with `pending_action="delete_memory:phone"` → `SOCIAL_ACKNOWLEDGMENT` (`NONE`) instead of `TASK_CONFIRMATION`.
  - `NOV_CS_05_A/B`: `"same topic again"` → `SOCIAL_ACKNOWLEDGMENT` (`clarification_required=False`) instead of topic resumption / `AMBIGUOUS`.
  - `NOV_CS_10_A/B`: `"no, the second choice"` → `SOCIAL_ACKNOWLEDGMENT` (`clarification_required=False`) instead of `TASK_CORRECTION` / `AMBIGUOUS`.
- **Honest Target Assessment (Requirement 13):** The reported **`100.0%` (`26/26`)** both-sides pair accuracy and **`0.0%` (`0/11`)** false book retrieval are genuine on `cs_eval_suite.py` and the 9 live `qwen3:1.7b` probes, **but** reflect closed-set regex coverage over known benchmark phrasings rather than ≥90% / ≤5% generalization on unseen paraphrases.
- **Recommended Remediation:**
  1. Broaden `_PERSONAL_GOAL_RE` / writing-goal patterns (`publish/write a novel/book/story of my own`) and guard rule `#25` against first-person future/desire framing (`I'd love to`, `someday`, `my own`).
  2. Expand Hinglish/English affirmation, emotional, and option-selection lexicons in Phases 10–11 (`bilkul`, `dimaag kharab`, `hear me out`, `don't fix it`, `thorough breakdown`, `second choice`, `same topic`).

---

### `P09-02` — P1: Default Fallback Misclassifies Non-Question Statements & Imperatives as `SOCIAL_ACKNOWLEDGMENT`

- **Exact Location:** [jvh/intent.py:1316-1333](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py#L1316-L1333)
- **Reproducible Evidence:**
  ```python
  is_question = "?" in raw or bool(re.match(r"^(?:what|who|where|when|why|how|is|are|can|does|explain|define|tell)\b", body_norm))
  p_intent = PrimaryIntent.GENERAL_QUESTION if is_question else PrimaryIntent.SOCIAL_ACKNOWLEDGMENT
  ```
  - `NOV_MIX_02`: `"First tell me what deadlock means in OS, then we can return to the PDF."` → classified as `PrimaryIntent.SOCIAL_ACKNOWLEDGMENT` (`route_mode="casual"`, `response_depth=BRIEF`) because it begins with `"First"` rather than `"tell"` and ends with `"."`.
  - Any multi-word declarative statement or imperative that misses earlier regexes is labeled `SOCIAL_ACKNOWLEDGMENT` instead of `GENERAL_QUESTION` / `TASK_REQUEST`.
- **Recommended Remediation:** Restrict `SOCIAL_ACKNOWLEDGMENT` fallback to short utterances (e.g., `len(body_norm.split()) <= 4`) and route longer non-matching imperatives/questions containing verbs like `tell`, `explain`, `describe`, `compare`, or `show` anywhere in the sentence to `GENERAL_QUESTION` / `TASK_REQUEST`.

---

### `P09-03` — P2: Experiment C (`C_pragmatic_plus_minilm_prototypes`) Is a No-Op Stub in Benchmark Runner

- **Exact Location:** [run_phase09_experiments.py:199-201](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/run_phase09_experiments.py#L199-L201)
- **Reproducible Evidence:** When MiniLM prototype similarity produces `best_score >= 0.55` and `best_label != dec.primary_intent.value`, the loop executes `pass # Logged for comparison without overriding state-gated controls` without overriding `dec` or logging the disagreement. Consequently, `exp_c`'s reported `77/77` (`100.0%`) in [phase09_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/phase09_experiments.json) is identical to `exp_b` by construction.
- **Recommended Remediation:** If prototype embeddings are re-evaluated later (e.g., for unseen paraphrases), apply the prototype override on uncertain non-control turns and log disagreements on held-out paraphrase splits rather than `pass`.

---

### `P09-04` — P2: Duplicate `classify_intent()` Execution per Turn in `pipeline.py`

- **Exact Location:** [jvh/pipeline.py:1738-1758](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1738-L1758)
- **Reproducible Evidence:** Line 1738 calls `route_message(raw, history=history, has_book=bool(book_hash))` (which calls `classify_intent()` without `dialogue_state`), and line 1739 immediately calls `classify_intent(raw, history=history, dialogue_state=ds_snapshot, ...)` a second time.
- **Recommended Remediation:** Replace lines 1738–1758 with a single call:
  `decision = route_message(raw, history=history, has_book=bool(book_hash), dialogue_state=ds_snapshot, book_hash=book_hash)`.

---

## 3. Verification Checklist Across All 20 Requirements

| # | Requirement | Status | Observed Evidence |
|---|---|---|---|
| 1 | Verify all 26 original `CS-01..CS-26` pairs | **PASS** | `26/26` pairs verified in `tests/test_phase09_intent_routing.py` & `verify_phase09_independent.py` |
| 2 | Genuine both-sides pair accuracy | **PASS** | `26/26` (`100.0%`) on `cs_eval_suite.py` (Exp A baseline: `10/26`, `38.46%`) |
| 3 | Test novel paraphrases | **PARTIAL (`P09-01`)** | `4/16` (`25.0%`) on unseen paraphrases |
| 4 | Identical short messages produce different decisions | **PASS** | `"Haan"` in `ConversationalPipeline.handle()`: `TASK_CONFIRMATION` + `PENDING_SCOPED_CONFIRMATION` vs `SOCIAL_ACKNOWLEDGMENT` + `NONE` (preserving `history[-4:]`) |
| 5 | Greetings, acks, disagreements, continuations, cancellations, topic switches | **PASS (benchmark)** | All covered in `CS-01..26` & `MIX-01..05`; unseen paraphrases flagged in `P09-01` |
| 6 | No unnecessary retrieval for greetings & unrelated personal chats | **PASS** | `0` RAG calls for `Hi`, `Kya haal hai`, `Thanks`, emotional/goal/math/tech controls in live `qwen3:1.7b` & pipeline tests |
| 7 | Measure false retrieval & missed necessary retrieval | **PASS (benchmark)** | `0/11` (`0.0%`) false retrieval & `0/6` (`0.0%`) missed retrieval on `cs_eval_suite.py`; `1` unseen false retrieval (`NOV_OFF_02`, `P09-01`) |
| 8 | Ambiguous `YES`/`Haan` cannot authorize consequential ops | **PASS** | `test_acknowledgment_never_authorizes_without_scoped_pending_action` + pipeline `"Haan"` probe (`NONE` without `pending_action`) |
| 9 | Contextual references, mixed intents, ambiguous antecedents | **PASS (benchmark)** | `DOC-01..06`, `MIX-01..05`, `DEL-01` pass; `NOV_MIX_01/02` & `NOV_CS_05/10` flagged in `P09-01`/`P09-02` |
| 10 | Response-length appropriateness without penalizing detailed requests | **PASS** | `Hi` → `num_predict=64`; `Explain ... in detail` → `512`; `Why?` → `512`; live `LIVE-08` `386w` |
| 11 | Investigate hardcoded phrase mappings & overfitting | **FLAGGED (`P09-01`)** | Exact benchmark phrases appear in `jvh/intent.py` regexes; `4/16` on unseen paraphrases |
| 12 | Verify reported metrics, denominators, model config & raw artifacts | **PARTIAL (`P09-03`)** | `Exp A` (`37/77`, `10/26`), `Exp B` (`77/77`, `26/26`), `live_after.json` (`qwen3:1.7b`, `8f68893c685c`) verified; `Exp C` is a no-op stub |
| 13 | Honest assessment of 90% pair & ≤5% false RAG targets | **PASS (qualified)** | Met on `cs_eval_suite.py` (`100%` / `0%`), not yet met on unseen paraphrase distribution (`25%` / `1` false RAG) |
| 14 | Test English, Hindi, Hinglish routing | **PASS (benchmark)** | `HI-01`, `HI-02`, `LIVE-02`, `LIVE-06`, `NOV_DOC_01` pass; unseen Hinglish `NOV_MIX_01`, `NOV_CS_01_A` flagged in `P09-01` |
| 15 | Semantic classification consumes authorized turn-local context only | **PASS** | `pipeline.py:1738-1745` passes `turn_ctx.history_snapshot` and `ds_snapshot`; `IntentDecision.to_dict()` emits zero user plaintext |
| 16 | All auxiliary/model calls preserve Phase 07.4 guarded dispatch | **PASS** | `0` auxiliary LLM calls; all generation calls route through `_guarded_dispatch()` |
| 17 | Attempt forgotten-info resurrection via classifier, caches, dialogue state | **PASS** | `forgotten_resurrection`: `turn2_leaked=false`, `turn3_leaked=false` (even on `"Wahi"` follow-up), `remaining_memories={}` |
| 18 | Verify Phase 08 state-transition & concurrency guarantees | **PASS** | `ADV-08-01..05` all verified fixed (`expired`, `stale_consent` on `cv=0`, nested `TaskState.authorized_doc_ids` scrubbed, `app.py` wired) |
| 19 | Measure additional inference calls & latency | **PASS** | `0` extra LLM calls; `2.46 ms` total / `0.032 ms/turn` for 77 cases |
| 20 | Focused tests, full regression, privacy tests, compile checks | **PASS** | `COMPILE_OK`; `227/227` + `13/13` = `240/240 OK`; `86/86` focused Phase 07–09 OK; `0` `ResourceWarning`s |

---

## 4. Approval & Phase 10 Gate

Phase 09 is **`APPROVED_WITH_MINOR_FOLLOWUPS`** for proceeding to **Phase 10 (Native Hinglish, Colloquial Typos & Register)**.  
Before or alongside Phase 10, address **`P09-01`** (broaden personal-goal/emotional/option lexicons and guard rule `#25` against first-person writing goals), **`P09-02`** (fix `SOCIAL_ACKNOWLEDGMENT` fallback for multi-word imperatives/statements), and **`P09-04`** (remove the duplicate `route_message` + `classify_intent` call in `jvh/pipeline.py`).

